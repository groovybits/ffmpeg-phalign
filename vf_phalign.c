/*
 * Copyright (c) 2026 Christi Kennedy
 * SPDX-License-Identifier: LGPL-2.1-or-later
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

#include <inttypes.h>
#include <math.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "libavutil/attributes.h"
#include "libavutil/common.h"
#include "libavutil/dict.h"
#include "libavutil/intreadwrite.h"
#include "libavutil/mathematics.h"
#include "libavutil/opt.h"
#include "libavutil/pixdesc.h"
#include "libavutil/timestamp.h"
#include "avfilter.h"
#include "filters.h"
#include "video.h"

#define SIDE 32
#define BANDS 8
/** Source coverage of one thumbnail cell along one axis. */
typedef struct Span {
    int first, last;           ///< Inclusive source sample indices.
    float left, middle, right; ///< Weights of the first, interior and last samples.
} Span;

typedef struct Sampler {
    Span cols[SIDE], rows[SIDE];
    double basis[BANDS][SIDE];
    int rgb, step, offset[3], shift, wide;
} Sampler;

typedef struct Sample {
    uint64_t hash;
    uint8_t pixels[SIDE][SIDE];
    uint16_t grid[SIDE*SIDE/4];
    int usable;
} Sample;

typedef struct Picture {
    AVFrame *frame;
    int64_t number;
    Sample sample;
} Picture;

#define MAX_QUEUE 35
typedef struct Lane {
    Sampler sampler;
    Picture queue[MAX_QUEUE];
    Sample previous[MAX_QUEUE];
    int count, past, next_past, eof;
    int64_t index;
} Lane;

typedef struct PHAlignContext {
    const AVClass *class;
    int window, distance, log, streak;
    int64_t pairs;
    Lane lane[2];
} PHAlignContext;

static const enum AVPixelFormat pix_fmts[] = {
    AV_PIX_FMT_GRAY8, AV_PIX_FMT_GRAY10, AV_PIX_FMT_GRAY12, AV_PIX_FMT_GRAY16,
    AV_PIX_FMT_YUV420P, AV_PIX_FMT_YUV422P, AV_PIX_FMT_YUV444P,
    AV_PIX_FMT_YUV410P, AV_PIX_FMT_YUV411P, AV_PIX_FMT_YUV440P,
    AV_PIX_FMT_YUVJ420P, AV_PIX_FMT_YUVJ422P, AV_PIX_FMT_YUVJ444P, AV_PIX_FMT_YUVJ440P,
    AV_PIX_FMT_YUVA420P, AV_PIX_FMT_YUVA422P, AV_PIX_FMT_YUVA444P,
    AV_PIX_FMT_YUV420P9, AV_PIX_FMT_YUV422P9, AV_PIX_FMT_YUV444P9,
    AV_PIX_FMT_YUV420P10, AV_PIX_FMT_YUV422P10, AV_PIX_FMT_YUV444P10,
    AV_PIX_FMT_YUV420P12, AV_PIX_FMT_YUV422P12, AV_PIX_FMT_YUV444P12,
    AV_PIX_FMT_YUV420P14, AV_PIX_FMT_YUV422P14, AV_PIX_FMT_YUV444P14,
    AV_PIX_FMT_YUV420P16, AV_PIX_FMT_YUV422P16, AV_PIX_FMT_YUV444P16,
    AV_PIX_FMT_NV12, AV_PIX_FMT_NV21, AV_PIX_FMT_NV16,
    AV_PIX_FMT_P010, AV_PIX_FMT_P016, AV_PIX_FMT_P210, AV_PIX_FMT_P216,
    AV_PIX_FMT_YUYV422, AV_PIX_FMT_UYVY422,
    AV_PIX_FMT_RGB24, AV_PIX_FMT_BGR24, AV_PIX_FMT_BGRA, AV_PIX_FMT_RGBA,
    AV_PIX_FMT_ARGB, AV_PIX_FMT_ABGR, AV_PIX_FMT_RGB0, AV_PIX_FMT_BGR0,
    AV_PIX_FMT_0RGB, AV_PIX_FMT_0BGR,
    AV_PIX_FMT_NONE
};

/** Map each cell to its source span using units of one pixel divided by 32. */
static void make_spans(Span dst[SIDE], int extent)
{
    for (int i = 0; i < SIDE; i++) {
        const int64_t a = (int64_t)i * extent, b = a + extent;
        Span *s = &dst[i];

        s->first  = a / SIDE;
        s->last   = (b - 1) / SIDE;
        s->left   = s->first == s->last ? 1.f : (float)(SIDE - a % SIDE) / extent;
        s->right  = (float)(1 + (b - 1) % SIDE) / extent;
        s->middle = (float)SIDE / extent;
    }
}

/** Precompute the sample layout, area weights and DCT basis for this input. */
static int config_input(AVFilterLink *inlink)
{
    PHAlignContext *ctx = inlink->dst->priv;
    Sampler *s = &ctx->lane[inlink != inlink->dst->inputs[0]].sampler;
    const AVPixFmtDescriptor *desc = av_pix_fmt_desc_get(inlink->format);

    s->rgb   = !!(desc->flags & AV_PIX_FMT_FLAG_RGB);
    s->step  = desc->comp[0].step;
    s->wide  = desc->comp[0].depth > 8;
    s->shift = desc->comp[0].depth - 8 + desc->comp[0].shift;
    for (int i = 0; i < (s->rgb ? 3 : 1); i++)
        s->offset[i] = desc->comp[i].offset;
    make_spans(s->cols, inlink->w);
    make_spans(s->rows, inlink->h);
    for (int k = 0; k < BANDS; k++) {
        const double norm = sqrt((k ? 2.0 : 1.0) / SIDE);
        for (int i = 0; i < SIDE; i++)
            s->basis[k][i] = norm * cos(M_PI * (i + 0.5) * k / SIDE);
    }
    return 0;
}

/** Read the top eight significant bits or convert packed RGB to full-range gray. */
static av_always_inline unsigned sample_y(const Sampler *s,
                                          const uint8_t *row, int x)
{
    const uint8_t *p = row + (ptrdiff_t)x * s->step;

    if (s->rgb)
        return (9798U * p[s->offset[0]] + 19235U * p[s->offset[1]] +
                3735U * p[s->offset[2]] + 16384U) >> 15;
    if (s->wide)
        return (AV_RN16(p) >> s->shift) & 0xff;
    return p[s->offset[0]];
}

/** Use the full cell weight for a span contained in a single pixel. */
static av_always_inline float span_weight(const Span *s, int pos)
{
    return pos == s->first ? s->left : pos == s->last ? s->right : s->middle;
}

/**
 * Integer shrink factors use one sum and one rounding step per cell.
 * For a 2x2 cell, add two before dividing the sum by four.
 */
static void whole_cells(const Sampler *s, const AVFrame *pic,
                        uint8_t dst[SIDE][SIDE])
{
    const int dx = pic->width / SIDE, dy = pic->height / SIDE;
    const float scale = 1.f / ((int64_t)dx * dy);

    for (int y = 0; y < SIDE; y++) {
        uint64_t sums[SIDE] = { 0 };

        for (int j = y * dy; j < (y + 1) * dy; j++) {
            const uint8_t *line = pic->data[0] + (ptrdiff_t)j * pic->linesize[0];
            for (int x = 0; x < SIDE; x++) {
                uint64_t sum = 0;
                if (s->step == 1) {
                    for (int i = x * dx; i < (x + 1) * dx; i++)
                        sum += line[i];
                } else {
                    for (int i = x * dx; i < (x + 1) * dx; i++)
                        sum += sample_y(s, line, i);
                }
                sums[x] += sum;
            }
        }
        for (int x = 0; x < SIDE; x++)
            dst[y][x] = dx == 2 && dy == 2 ? (sums[x] + 2) >> 2
                                           : av_clip_uint8(lrintf(sums[x] * scale));
    }
}

/**
 * Round each pass of the area resize separately. Contracting a multiply
 * and add can change a rounded byte.
 */
static void thumbnail(const Sampler *s, const AVFrame *pic,
                      uint8_t dst[SIDE][SIDE])
{
#ifdef __clang__
#pragma clang fp contract(off)
#endif
    if (!(pic->width % SIDE) && !(pic->height % SIDE)) {
        whole_cells(s, pic, dst);
        return;
    }
    for (int y = 0; y < SIDE; y++) {
        const Span *v = &s->rows[y];
        float sum[SIDE] = { 0 };

        for (int j = v->first; j <= v->last; j++) {
            const uint8_t *row = pic->data[0] + (ptrdiff_t)j * pic->linesize[0];
            const float weight = span_weight(v, j);

            for (int x = 0; x < SIDE; x++) {
                const Span *h = &s->cols[x];
                float acc = 0.f;

                if (s->step == 1) {
                    for (int i = h->first; i <= h->last; i++)
                        acc += span_weight(h, i) * row[i];
                } else {
                    for (int i = h->first; i <= h->last; i++)
                        acc += span_weight(h, i) * sample_y(s, row, i);
                }
                sum[x] += weight * acc;
            }
        }
        for (int x = 0; x < SIDE; x++)
            dst[y][x] = av_clip_uint8(lrintf(sum[x]));
    }
}

/**
 * Orthonormal DCT-II, restricted to the low 8x8 band. Removing a
 * constant from AC inputs keeps a perfectly flat picture exactly flat.
 */
static uint64_t fingerprint(const Sampler *s, const AVFrame *pic, uint8_t block[SIDE][SIDE])
{
    double tmp[SIDE][BANDS], mean = 0.;
    float dct[BANDS][BANDS];
    uint64_t hash = 0;

    thumbnail(s, pic, block);
    for (int y = 0; y < SIDE; y++) {
        for (int u = 0; u < BANDS; u++) {
            const double base = u ? block[y][0] : 0.;
            double val = 0.;
            for (int x = 0; x < SIDE; x++)
                val += (block[y][x] - base) * s->basis[u][x];
            tmp[y][u] = val;
        }
    }
    for (int v = 0; v < BANDS; v++) {
        for (int u = 0; u < BANDS; u++) {
            const double base = v ? tmp[0][u] : 0.;
            double val = 0.;
            for (int y = 0; y < SIDE; y++)
                val += (tmp[y][u] - base) * s->basis[v][y];
            dct[v][u] = (u || v) ? (float)val : 0.f;
            mean += dct[v][u];
        }
    }
    mean /= BANDS * BANDS;
    for (int v = 0; v < BANDS; v++) {
        unsigned byte = 0;
        for (int u = 0; u < BANDS; u++)
            byte |= (dct[v][u] > (float)mean) << u;
        hash = (hash << 8) | byte;
    }
    return hash;
}


static int describe(AVFilterLink *in, Picture *p, Lane *lane)
{
    char hex[17];
    int low = 255, high = 0;
    Sample *s = &p->sample;
    AVFrame *f = p->frame;

    if (f->width != in->w || f->height != in->h || f->format != in->format)
        return AVERROR(EINVAL);
    p->number = lane->index++;
    s->hash = fingerprint(&lane->sampler, f, s->pixels);
    for (int i = 0; i < SIDE; i++)
        for (int j = 0; j < SIDE; j++) {
            low = FFMIN(low, s->pixels[i][j]);
            high = FFMAX(high, s->pixels[i][j]);
        }
    for (int y = 0; y < SIDE; y += 2)
        for (int x = 0; x < SIDE; x += 2)
            s->grid[(y * SIDE / 2 + x) / 2] = s->pixels[y][x] + s->pixels[y][x+1] +
                s->pixels[y+1][x] + s->pixels[y+1][x+1];
    s->usable = high - low >= 8;
    snprintf(hex, sizeof(hex), "%016"PRIx64, s->hash);
    return av_dict_set(&f->metadata, "lavfi.phash.hash", hex, 0);
}

static int hash_frame(AVFilterLink *in, AVFrame *f)
{
    PHAlignContext *s = in->dst->priv;
    Picture p = { .frame = f };
    int ret = describe(in, &p, &s->lane[0]);

    if (ret < 0) {
        av_frame_free(&f);
        return ret;
    }
    return ff_filter_frame(in->dst->outputs[0], f);
}

static const AVFilterPad hash_inputs[] = {
    { .name = "default", .type = AVMEDIA_TYPE_VIDEO,
      .config_props = config_input, .filter_frame = hash_frame },
};

const FFFilter ff_vf_phash = {
    .p.name = "phash",
    .p.description = NULL_IF_CONFIG_SMALL("Attach a 64-bit perceptual hash to each video frame."),
    .p.flags = AVFILTER_FLAG_METADATA_ONLY,
    .priv_size = sizeof(PHAlignContext),
    FILTER_INPUTS(hash_inputs),
    FILTER_OUTPUTS(ff_video_default_filterpad),
    FILTER_PIXFMTS_ARRAY(pix_fmts),
};

#define OFFSET(x) offsetof(PHAlignContext, x)
#define FLAGS (AV_OPT_FLAG_VIDEO_PARAM | AV_OPT_FLAG_FILTERING_PARAM)
static const AVOption phalign_options[] = {
    { "window", "future frames per input", OFFSET(window), AV_OPT_TYPE_INT, {.i64=8}, 1, MAX_QUEUE-3, FLAGS },
    { "distance", "maximum different hash bits", OFFSET(distance), AV_OPT_TYPE_INT, {.i64=10}, 0, 64, FLAGS },
    { "log", "log each pair and skipped frame", OFFSET(log), AV_OPT_TYPE_BOOL, {.i64=1}, 0, 1, FLAGS },
    { NULL }
};
AVFILTER_DEFINE_CLASS(phalign);

static int output_props(AVFilterLink *out)
{
    AVFilterContext *ctx = out->src;
    AVFilterLink *in = ctx->inputs[out != ctx->outputs[0]];
    AVRational rate = ff_filter_link(ctx->inputs[0])->frame_rate;

    if (rate.num <= 0 || rate.den <= 0)
        rate = (AVRational){25, 1};
    ff_filter_link(out)->frame_rate = rate;
    out->time_base = av_inv_q(rate);
    out->w = in->w;
    out->h = in->h;
    out->sample_aspect_ratio = in->sample_aspect_ratio;
    return 0;
}

static unsigned difference(const Sample *a, const Sample *b)
{
    unsigned sum = 0;
    for (int i = 0; i < SIDE*SIDE/4; i++)
        sum += FFABS((int)a->grid[i] - b->grid[i]);
    return sum;
}

// Previous pictures still compete so the last copy of a freeze cannot
// become unique just because earlier copies left the queue.
static int closest(const Sample *a, const Lane *b, int limit)
{
    unsigned best = UINT_MAX, second = UINT_MAX;
    int winner = -1;
    if (!a->usable)
        return -1;
    for (int i = 0; i < b->count + b->past; i++) {
        const Sample *x = i < b->count ? &b->queue[i].sample : &b->previous[i-b->count];
        unsigned d = difference(a, x);
        if (d < best) {
            second = best;
            best = d;
            winner = i;
        } else {
            second = FFMIN(second, d);
        }
    }
    if (winner < 0 || winner >= b->count || best > 6 * SIDE * SIDE ||
        second - best < FFMAX(320U, best / 2) ||
        av_popcount64(a->hash ^ b->queue[winner].sample.hash) > limit)
        return -1;
    return winner;
}

// A weak spatial match needs a consecutive run on the same diagonal.
// Do not extend a run across an edit or a missing picture.
static int supported(const Lane *a, const Lane *b, int i, int j, int limit)
{
    if (difference(&a->queue[i].sample, &b->queue[j].sample) == 0)
        return 1;
    for (int k = 1; k <= 2; k++) {
        if (i+k >= a->count || j+k >= b->count ||
            closest(&a->queue[i+k].sample, b, limit) != j+k ||
            closest(&b->queue[j+k].sample, a, limit) != i+k)
            return 0;
    }
    return 1;
}

static AVFrame *pop(Lane *l, int window)
{
    AVFrame *f = l->queue[0].frame;
    l->previous[l->next_past] = l->queue[0].sample;
    l->next_past = (l->next_past + 1) % window;
    l->past = FFMIN(l->past + 1, window);
    l->count--;
    memmove(l->queue, l->queue + 1, l->count * sizeof(Picture));
    return f;
}

static void skip(AVFilterContext *ctx, int k)
{
    PHAlignContext *s = ctx->priv;
    Lane *l = &s->lane[k];
    AVFrame *frame;
    s->streak = 0;
    if (s->log)
        av_log(ctx, AV_LOG_INFO, "gap side=%s index=%"PRId64" pts=%"PRId64"\n",
               k ? "candidate" : "reference", l->queue[0].number, l->queue[0].frame->pts);
    frame = pop(l, s->window);
    av_frame_free(&frame);
}

static int send_pair(AVFilterContext *ctx)
{
    PHAlignContext *s = ctx->priv;
    Picture *a = s->lane[0].queue, *b = s->lane[1].queue;
    int bits = av_popcount64(a->sample.hash ^ b->sample.hash);
    int ret;
    for (int k = 0; k < 2; k++) {
        AVDictionary **m = &s->lane[k].queue[0].frame->metadata;
#define PUT(key, val) do { ret = av_dict_set_int(m, "lavfi.phalign." key, val, 0); if (ret < 0) return ret; } while (0)
        PUT("pair", s->pairs);
        PUT("reference", a->number);
        PUT("candidate", b->number);
        PUT("reference_pts", a->frame->pts);
        PUT("candidate_pts", b->frame->pts);
        PUT("distance", bits);
#undef PUT
    }
    if (s->log)
        av_log(ctx, AV_LOG_INFO, "pair=%"PRId64" reference=%"PRId64" candidate=%"PRId64" distance=%d reference_pts=%"PRId64" candidate_pts=%"PRId64"\n",
               s->pairs, a->number, b->number, bits, a->frame->pts, b->frame->pts);
    for (int k = 0; k < 2; k++) {
        AVFrame *frame = pop(&s->lane[k], s->window);
        frame->pts = s->pairs;
        frame->duration = 1;
        frame->time_base = ctx->outputs[k]->time_base;
        ret = ff_filter_frame(ctx->outputs[k], frame);
        if (ret < 0)
            return ret;
    }
    if (s->streak < 2)
        s->streak++;
    s->pairs++;
    return 0;
}

static int activate(AVFilterContext *ctx)
{
    PHAlignContext *s = ctx->priv;
    Lane *a = &s->lane[0], *b = &s->lane[1];
    int waiting = 0, ai = -1, bj = -1;
    for (int k = 0; k < 2; k++) {
        int status = ff_outlink_get_status(ctx->outputs[k]);
        if (status) {
            ff_inlink_set_status(ctx->inputs[0], status);
            ff_inlink_set_status(ctx->inputs[1], status);
            if (!ff_outlink_get_status(ctx->outputs[1-k]))
                ff_outlink_set_status(ctx->outputs[1-k], status, s->pairs);
            return 0;
        }
    }
    if (!ff_outlink_frame_wanted(ctx->outputs[0]) && !ff_outlink_frame_wanted(ctx->outputs[1]))
        return FFERROR_NOT_READY;
    for (int k = 0; k < 2; k++) {
        AVFilterLink *in = ctx->inputs[k];
        Lane *lane = &s->lane[k];
        while (!lane->eof && lane->count < s->window + 3) {
            AVFrame *frame;
            int status, ret = ff_inlink_consume_frame(in, &frame);
            int64_t pts;
            if (ret < 0)
                return ret;
            if (!ret) {
                if (ff_inlink_acknowledge_status(in, &status, &pts)) {
                    if (status != AVERROR_EOF)
                        return status;
                    lane->eof = 1;
                } else {
                    ff_inlink_request_frame(in);
                    waiting = 1;
                }
                break;
            }
            lane->queue[lane->count].frame = frame;
            ret = describe(in, &lane->queue[lane->count++], lane);
            if (ret < 0)
                return ret;
        }
    }
    if (waiting)
        return 0;
    if (!a->count || !b->count) {
        for (int k = 0; k < 2; k++) {
            while (s->lane[k].count)
                skip(ctx, k);
            if (!s->lane[k].eof)
                ff_inlink_set_status(ctx->inputs[k], AVERROR_EOF);
            ff_outlink_set_status(ctx->outputs[k], AVERROR_EOF, s->pairs);
        }
        return 0;
    }
    // Select the earliest reciprocal pair. Ties prefer the smaller total skip.
    for (int i = 0; i < a->count && (ai < 0 || i < ai + bj); i++) {
        int j = closest(&a->queue[i].sample, b, s->distance);
        if (j >= 0 && FFMAX(i,j) <= s->window && (ai < 0 || i+j < ai+bj) &&
            closest(&b->queue[j].sample, a, s->distance) == i &&
            ((!i && !j && s->streak >= 2) || supported(a, b, i, j, s->distance))) {
            ai = i;
            bj = j;
        }
    }
    ff_filter_set_ready(ctx, 100);
    if (ai < 0) {
        skip(ctx, 0);
        skip(ctx, 1);
        return 0;
    }
    for (int i = 0; i < ai; i++)
        skip(ctx, 0);
    for (int j = 0; j < bj; j++)
        skip(ctx, 1);
    return send_pair(ctx);
}

static av_cold void uninit(AVFilterContext *ctx)
{
    PHAlignContext *s = ctx->priv;
    for (int k = 0; k < 2; k++)
        for (int i = 0; i < s->lane[k].count; i++)
            av_frame_free(&s->lane[k].queue[i].frame);
}

static const AVFilterPad inputs[] = {
    { .name = "reference", .type = AVMEDIA_TYPE_VIDEO, .config_props = config_input },
    { .name = "candidate", .type = AVMEDIA_TYPE_VIDEO, .config_props = config_input },
};
static const AVFilterPad outputs[] = {
    { .name = "reference", .type = AVMEDIA_TYPE_VIDEO, .config_props = output_props },
    { .name = "candidate", .type = AVMEDIA_TYPE_VIDEO, .config_props = output_props },
};

const FFFilter ff_vf_phalign = {
    .p.name = "phalign",
    .p.description = NULL_IF_CONFIG_SMALL("Pair corresponding pictures on a shared analysis timeline."),
    .p.priv_class = &phalign_class,
    .priv_size = sizeof(PHAlignContext),
    .uninit = uninit,
    FILTER_INPUTS(inputs),
    FILTER_OUTPUTS(outputs),
    FILTER_PIXFMTS_ARRAY(pix_fmts),
    .activate = activate,
};
