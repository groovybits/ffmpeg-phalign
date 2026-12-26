/*
 * Copyright (c) 2026 Christi Kennedy
 *
 * This file is part of FFmpeg.
 *
 * FFmpeg is free software; you can redistribute it and/or
 * modify it under the terms of the GNU Lesser General Public
 * License as published by the Free Software Foundation; either
 * version 2.1 of the License, or (at your option) any later version.
 *
 * FFmpeg is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the GNU
 * Lesser General Public License for more details.
 *
 * You should have received a copy of the GNU Lesser General Public
 * License along with FFmpeg; if not, write to the Free Software
 * Foundation, Inc., 51 Franklin Street, Fifth Floor, Boston, MA 02110-1301 USA
 */

#include <stdio.h>
#include <string.h>
#include <framealign/framealign.h>

#include "libavutil/attributes.h"
#include "libavutil/dict.h"
#include "libavutil/mathematics.h"
#include "libavutil/mem.h"
#include "libswscale/swscale.h"
#include "avfilter.h"
#include "filters.h"

#define PIXEL_BUDGET (256LL * 1024 * 1024)
#define KEY "lavfi.framealign."

typedef struct Input {
    AVFrame *frames[FRAMEALIGN_MAX_FRAMES];
    int64_t us[FRAMEALIGN_MAX_FRAMES];
    uint8_t *features;
    SwsContext *gray, *color;
    AVFrame *thumbnail;
    int count, eof, next;
} Input;

typedef struct FrameAlignContext {
    Input in[2];
    FrameAlignPair pairs[FRAMEALIGN_MAX_FRAMES];
    int64_t pixels;
    int prepared, count;
} FrameAlignContext;

static av_cold int init(AVFilterContext *ctx)
{
    if ((framealign_abi_version() >> 16) != 1) {
        av_log(ctx, AV_LOG_ERROR, "Expected libframealign ABI 1.\n");
        return AVERROR_EXTERNAL;
    }
    return 0;
}

static int config_output(AVFilterLink *out)
{
    AVFilterContext *ctx = out->src;
    AVFilterLink *in = ctx->inputs[out == ctx->outputs[1]];
    AVRational rate = ff_filter_link(ctx->inputs[0])->frame_rate;

    if (rate.num <= 0 || rate.den <= 0)
        rate = (AVRational){ 25, 1 };
    ff_filter_link(out)->frame_rate = rate;
    out->time_base = av_inv_q(rate);
    out->w = in->w;
    out->h = in->h;
    out->sample_aspect_ratio = in->sample_aspect_ratio;
    return 0;
}

static av_cold int init_scalers(Input *in, const AVFrame *frame)
{
    in->features = av_calloc(FRAMEALIGN_MAX_FRAMES, FRAMEALIGN_FRAME_BYTES);
    in->gray = sws_alloc_context();
    in->thumbnail = av_frame_alloc();
    in->color = sws_getContext(frame->width, frame->height, frame->format, 32, 32,
                               AV_PIX_FMT_YUV444P, SWS_AREA, NULL, NULL, NULL);
    if (!in->features || !in->gray || !in->color || !in->thumbnail)
        return AVERROR(ENOMEM);

    in->gray->flags = SWS_AREA;
    in->thumbnail->format = AV_PIX_FMT_GRAY8;
    in->thumbnail->width = in->thumbnail->height = 32;
    in->thumbnail->color_range = AVCOL_RANGE_JPEG;
    return av_frame_get_buffer(in->thumbnail, 32);
}

static int collect(AVFilterContext *ctx, int side, AVFrame *frame)
{
    FrameAlignContext *s = ctx->priv;
    Input *in = &s->in[side];
    AVFilterLink *link = ctx->inputs[side];
    int64_t pixels = (int64_t)frame->width * frame->height;
    AVFrame *src, *gray;
    uint8_t *dst, *planes[4] = { NULL };
    int strides[4] = { 32, 32, 32, 0 };
    int ret;

    if (frame->width != link->w || frame->height != link->h ||
        frame->format != AV_PIX_FMT_YUV420P || frame->color_range == AVCOL_RANGE_JPEG) {
        av_log(ctx, AV_LOG_ERROR, "Expected fixed-size limited-range yuv420p.\n");
        return AVERROR(EINVAL);
    }
    if (in->count >= FRAMEALIGN_MAX_FRAMES || pixels > PIXEL_BUDGET - s->pixels) {
        av_log(ctx, AV_LOG_ERROR, "Batch limit exceeded at %s frame %d. "
               "Trim inputs to %d frames each and %lld total pixels.\n",
               link->dstpad->name, in->count, FRAMEALIGN_MAX_FRAMES, PIXEL_BUDGET);
        return AVERROR(E2BIG);
    }
    if (!in->count && (ret = init_scalers(in, frame)) < 0)
        return ret;

    dst = in->features + in->count * FRAMEALIGN_FRAME_BYTES;
    for (int i = 0; i < 3; i++)
        planes[i] = dst + i * 32 * 32;
    ret = sws_scale(in->color, (const uint8_t *const *)frame->data, frame->linesize,
                    0, frame->height, planes, strides);
    if (ret != 32)
        return ret < 0 ? ret : AVERROR_EXTERNAL;

    /* Match the library client's progressive area sampling and full-range gray.
     * Change only the temporary reference, never the retained source picture. */
    src = av_frame_clone(frame);
    if (!src)
        return AVERROR(ENOMEM);
    src->flags &= ~AV_FRAME_FLAG_INTERLACED;
    src->chroma_location = AVCHROMA_LOC_UNSPECIFIED;
    gray = in->thumbnail;
    gray->color_primaries = src->color_primaries;
    gray->color_trc = src->color_trc;
    ret = sws_scale_frame(in->gray, gray, src);
    av_frame_free(&src);
    if (ret < 0)
        return ret;
    for (int y = 0; y < 32; y++)
        memcpy(dst + y * 32, gray->data[0] + y * gray->linesize[0], 32);

    s->pixels += pixels;
    in->us[in->count] = frame->pts == AV_NOPTS_VALUE ? FRAMEALIGN_UNKNOWN_TIME :
                        av_rescale_q(frame->pts, link->time_base, AV_TIME_BASE_Q);
    in->frames[in->count++] = frame;
    return 0;
}

static int tag_pair(AVFilterContext *ctx, int row)
{
    FrameAlignContext *s = ctx->priv;
    const FrameAlignPair *p = &s->pairs[row];
    AVFrame *a = s->in[0].frames[p->reference];
    AVFrame *b = s->in[1].frames[p->candidate];
    AVRational ta = ctx->inputs[0]->time_base, tb = ctx->inputs[1]->time_base;
    char atime[32], btime[32];
    int ret;

    snprintf(atime, sizeof(atime), "%d/%d", ta.num, ta.den);
    snprintf(btime, sizeof(btime), "%d/%d", tb.num, tb.den);
    for (int side = 0; side < 2; side++) {
        AVDictionary **md = side ? &b->metadata : &a->metadata;
        const AVDictionaryEntry *old;

        while ((old = av_dict_get(*md, KEY, NULL, AV_DICT_IGNORE_SUFFIX))) {
            ret = av_dict_set(md, old->key, NULL, 0);
            if (ret < 0)
                return ret;
        }
        if ((ret = av_dict_set_int(md, KEY "pair", row, 0)) < 0 ||
            (ret = av_dict_set_int(md, KEY "pairs", s->count, 0)) < 0 ||
            (ret = av_dict_set_int(md, KEY "reference", p->reference, 0)) < 0 ||
            (ret = av_dict_set_int(md, KEY "candidate", p->candidate, 0)) < 0 ||
            (ret = av_dict_set_int(md, KEY "distance", p->distance, 0)) < 0 ||
            (ret = av_dict_set_int(md, KEY "reference_count", s->in[0].count, 0)) < 0 ||
            (ret = av_dict_set_int(md, KEY "candidate_count", s->in[1].count, 0)) < 0 ||
            (ret = av_dict_set_int(md, KEY "reference_pts", a->pts, 0)) < 0 ||
            (ret = av_dict_set_int(md, KEY "candidate_pts", b->pts, 0)) < 0 ||
            (ret = av_dict_set_int(md, KEY "reference_duration", a->duration, 0)) < 0 ||
            (ret = av_dict_set_int(md, KEY "candidate_duration", b->duration, 0)) < 0 ||
            (ret = av_dict_set_int(md, KEY "reference_us", s->in[0].us[p->reference], 0)) < 0 ||
            (ret = av_dict_set_int(md, KEY "candidate_us", s->in[1].us[p->candidate], 0)) < 0 ||
            (ret = av_dict_set(md, KEY "reference_time_base", atime, 0)) < 0 ||
            (ret = av_dict_set(md, KEY "candidate_time_base", btime, 0)) < 0)
            return ret;
    }
    return 0;
}

static int prepare(AVFilterContext *ctx)
{
    FrameAlignContext *s = ctx->priv;
    Input *a = &s->in[0], *b = &s->in[1];
    int capacity = FFMIN(a->count, b->count);
    int n = 0;

    if (capacity)
        n = framealign_batch_v1(a->features, a->count, b->features, b->count,
                                a->us, b->us, 0, s->pairs, capacity);
    if (n < 0 || n > capacity) {
        av_log(ctx, AV_LOG_ERROR, "libframealign returned %d for capacity %d.\n", n, capacity);
        return n == FRAMEALIGN_INVALID ? AVERROR(EINVAL) : AVERROR_EXTERNAL;
    }
    s->count = n;
    for (int i = 0; i < n; i++) {
        const FrameAlignPair *p = &s->pairs[i];
        int ret;

        if (p->reference >= a->count || p->candidate >= b->count ||
            (i && (p->reference <= p[-1].reference || p->candidate <= p[-1].candidate)))
            return AVERROR_INVALIDDATA;
        if ((ret = tag_pair(ctx, i)) < 0)
            return ret;
    }

    /* Compact the monotone map in place and release unmatched frames. */
    for (int side = 0; side < 2; side++) {
        Input *in = &s->in[side];
        int next = 0;

        av_freep(&in->features);
        for (int i = 0; i < n; i++) {
            int index = side ? s->pairs[i].candidate : s->pairs[i].reference;
            while (next < index)
                av_frame_free(&in->frames[next++]);
            in->frames[i] = in->frames[next++];
        }
        while (next < in->count)
            av_frame_free(&in->frames[next++]);
        in->count = n;
    }
    av_log(ctx, AV_LOG_VERBOSE, "Matched %d pairs.\n", n);
    s->prepared = 1;
    return 0;
}

static int activate(AVFilterContext *ctx)
{
    FrameAlignContext *s = ctx->priv;
    int ret;

    if (ff_outlinks_forward_status_back(ctx->outputs, 2, ctx->inputs[0])) {
        ff_outlinks_forward_status_back(ctx->outputs, 2, ctx->inputs[1]);
        return 0;
    }
    if (!ff_outlink_frame_wanted(ctx->outputs[0]) && !ff_outlink_frame_wanted(ctx->outputs[1]))
        return FFERROR_NOT_READY;

    if (!s->prepared) {
        for (int side = 0; side < 2; side++) {
            Input *in = &s->in[side];
            AVFilterLink *link = ctx->inputs[side];
            AVFrame *frame;
            int status;
            int64_t pts;

            if (in->eof)
                continue;
            ret = ff_inlink_consume_frame(link, &frame);
            if (ret < 0)
                return ret;
            if (ret > 0) {
                ret = collect(ctx, side, frame);
                if (ret < 0) {
                    av_frame_free(&frame);
                    return ret;
                }
                ff_filter_set_ready(ctx, 100);
            } else if (ff_inlink_acknowledge_status(link, &status, &pts)) {
                if (status != AVERROR_EOF)
                    return status;
                in->eof = 1;
            } else {
                ff_inlink_request_frame(link);
            }
        }
        if (!s->in[0].eof || !s->in[1].eof)
            return 0;
        if ((ret = prepare(ctx)) < 0)
            return ret;
    }

    /* Each consumer can request or stop independently. */
    for (int side = 0; side < 2; side++) {
        Input *in = &s->in[side];
        AVFilterLink *out = ctx->outputs[side];
        AVFrame *frame;

        if (ff_outlink_get_status(out)) {
            while (in->next < in->count)
                av_frame_free(&in->frames[in->next++]);
            continue;
        }
        if (in->next == in->count) {
            ff_outlink_set_status(out, AVERROR_EOF, in->next);
            continue;
        }
        if (!ff_outlink_frame_wanted(out))
            continue;
        frame = in->frames[in->next];
        in->frames[in->next] = NULL;
        frame->pts = in->next++;
        frame->duration = 1;
        frame->time_base = out->time_base;
        if ((ret = ff_filter_frame(out, frame)) < 0)
            return ret;
    }
    return 0;
}

static av_cold void uninit(AVFilterContext *ctx)
{
    FrameAlignContext *s = ctx->priv;

    for (int side = 0; side < 2; side++) {
        Input *in = &s->in[side];

        for (int i = 0; i < in->count; i++)
            av_frame_free(&in->frames[i]);
        av_freep(&in->features);
        av_frame_free(&in->thumbnail);
        sws_freeContext(in->gray);
        sws_freeContext(in->color);
    }
}

static const AVFilterPad inputs[] = {
    { .name = "reference", .type = AVMEDIA_TYPE_VIDEO },
    { .name = "candidate", .type = AVMEDIA_TYPE_VIDEO },
};

static const AVFilterPad outputs[] = {
    { .name = "reference", .type = AVMEDIA_TYPE_VIDEO, .config_props = config_output },
    { .name = "candidate", .type = AVMEDIA_TYPE_VIDEO, .config_props = config_output },
};

const FFFilter ff_vf_framealign = {
    .p.name        = "framealign",
    .p.description = NULL_IF_CONFIG_SMALL("Match two bounded video sequences by picture content."),
    .priv_size     = sizeof(FrameAlignContext),
    .init          = init,
    .uninit        = uninit,
    .activate      = activate,
    FILTER_INPUTS(inputs),
    FILTER_OUTPUTS(outputs),
    FILTER_PIXFMTS(AV_PIX_FMT_YUV420P),
};
