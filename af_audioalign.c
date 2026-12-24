// Copyright (c) 2026 Christi Kennedy
// SPDX-License-Identifier: LGPL-2.1-or-later
#include <inttypes.h>
#include <string.h>
#include "libavutil/common.h"
#include "libavutil/mem.h"
#include "audio.h"
#include "audioalign.h"
#include "formats.h"

#define RATE 48000
#define MAX_SAMPLES (12 * RATE)
extern int framealign_audio_v1(const float *, size_t, const float *, size_t, AudioHit *);
extern int64_t framealign_delay_us(int32_t, int64_t, int64_t);

int ff_align_audio_props(AVFilterLink *out)
{
    out->time_base = (AVRational){1, RATE};
    return 0;
}

// The last two pads on both sides are the audio pair. Downmix and resample
// before collection, never use the video analysis clock for audio timing.
int ff_align_formats(const AVFilterContext *ctx, AVFilterFormatsConfig **in, AVFilterFormatsConfig **out)
{
    static const AVChannelLayout mono[] = { AV_CHANNEL_LAYOUT_MONO, { 0 } };
    int ret;
    for (int k = 0; k < ctx->nb_inputs; k++) {
        for (int d = 0; d < 2; d++) {
            AVFilterFormatsConfig *c = d ? out[k] : in[k];
            int audio = k >= ctx->nb_inputs - 2;
            int fmt = audio ? (int)AV_SAMPLE_FMT_FLT : (int)AV_PIX_FMT_YUV420P;
            if ((ret = ff_formats_ref(ff_make_formats_list_singleton(fmt), &c->formats)) < 0)
                return ret;
            if (audio) {
                if ((ret = ff_formats_ref(ff_make_formats_list_singleton(RATE), &c->samplerates)) < 0 ||
                    (ret = ff_channel_layouts_ref(ff_make_channel_layout_list(mono), &c->channel_layouts)) < 0)
                    return ret;
            }
        }
    }
    return 0;
}

typedef struct AudioAnchor {
    uint32_t reference, candidate;
} AudioAnchor;

extern int framealign_anchors_v1(const float *, size_t, const float *, size_t, AudioAnchor *, size_t);

static void log_anchors(AVFilterContext *ctx, const AudioState *s)
{
    AudioAnchor positions[MAX_SAMPLES / 480];
    int n = framealign_anchors_v1(s->pcm[0], s->n[0], s->pcm[1], s->n[1],
                                  positions, FF_ARRAY_ELEMS(positions));
    for (int k = 0; k < n; k++) {
        int64_t left = av_sat_add64(s->start[0], positions[k].reference);
        int64_t right = av_sat_add64(s->start[1], positions[k].candidate);
        av_log(ctx, AV_LOG_VERBOSE, "audio_anchor=%d reference_us=%"PRId64
               " candidate_us=%"PRId64" scored=0\n", k,
               av_rescale_q(left, (AVRational){1,RATE}, AV_TIME_BASE_Q),
               av_rescale_q(right, (AVRational){1,RATE}, AV_TIME_BASE_Q));
    }
}

static int append(AVFilterContext *ctx, AudioState *s, AVFilterLink *in, int k, AVFrame *f)
{
    int64_t pts = av_rescale_q(f->pts, in->time_base, (AVRational){1, RATE});
    if (f->nb_samples <= 0 || f->nb_samples > MAX_SAMPLES - s->n[k]) {
        av_log(ctx, AV_LOG_ERROR, "Expected at most 12 seconds per audio input\n");
        return AVERROR(EINVAL);
    }
    if (!s->pcm[k]) {
        s->pcm[k] = av_malloc_array(MAX_SAMPLES, sizeof(float));
        if (!s->pcm[k])
            return AVERROR(ENOMEM);
        s->start[k] = pts;
    }
    if (f->pts == AV_NOPTS_VALUE || pts == AV_NOPTS_VALUE ||
        av_sat_sub64(pts, s->start[k]) < s->n[k] - 96 ||
        av_sat_sub64(pts, s->start[k]) > s->n[k] + 96) {
        av_log(ctx, AV_LOG_ERROR, "Missing or discontinuous audio timestamp\n");
        return AVERROR_INVALIDDATA;
    }
    memcpy(s->pcm[k] + s->n[k], f->data[0], f->nb_samples * sizeof(float));
    s->n[k] += f->nb_samples;
    return 0;
}

// Consume at most one block per input per activation. Return 1 when ready.
int ff_align_audio_input(AVFilterContext *ctx, AudioState *s)
{
    if (s->prepared)
        return 1;
    for (int k = 0; k < 2; k++) {
        AVFilterLink *in = ctx->inputs[ctx->nb_inputs - 2 + k];
        AVFrame *f;
        int ret, status;
        int64_t pts;
        if (s->eof[k])
            continue;
        ret = ff_inlink_consume_frame(in, &f);
        if (ret < 0)
            return ret;
        if (ret) {
            ret = append(ctx, s, in, k, f);
            av_frame_free(&f);
            if (ret < 0)
                return ret;
            ff_filter_set_ready(ctx, 100);
        } else if (ff_inlink_acknowledge_status(in, &status, &pts)) {
            if (status != AVERROR_EOF)
                return status;
            s->eof[k] = 1;
        } else {
            ff_inlink_request_frame(in);
        }
    }
    if (!s->eof[0] || !s->eof[1])
        return 0;
    if (av_log_get_level() >= AV_LOG_VERBOSE && s->n[0] && s->n[1])
        log_anchors(ctx, s);
    if (!framealign_audio_v1(s->pcm[0], s->n[0], s->pcm[1], s->n[1], &s->hit)) {
        if (s->allow_unlocked) {
            /* No reliable constant lag. Never emit falsely synchronized PCM. */
            for (int k = 0; k < 2; k++)
                s->start[k] = av_rescale_q(s->start[k], (AVRational){1, RATE}, AV_TIME_BASE_Q);
            s->prepared = 1;
            s->hit = (AudioHit){ 0 };
            s->delay = AV_NOPTS_VALUE;
            av_log(ctx, AV_LOG_WARNING, "No reliable constant audio offset. Omitting PCM output, checking pictures independently.\n");
            return 1;
        }
        av_log(ctx, AV_LOG_ERROR, "No reliable constant audio offset\n");
        return AVERROR_INVALIDDATA;
    }
    for (int k = 0; k < 2; k++)
        s->start[k] = av_rescale_q(s->start[k], (AVRational){1,RATE}, AV_TIME_BASE_Q);
    s->delay = framealign_delay_us(s->hit.lag, s->start[0], s->start[1]);
    if (s->delay == AV_NOPTS_VALUE)
        return AVERROR_INVALIDDATA;
    av_log(ctx, AV_LOG_INFO, "lag_samples=%d overlap_samples=%u start_us=%"PRId64",%"PRId64
           " audio_delay_us=%"PRId64" correlation=%.8f gain_db=%.6f rms_difference=%.8f\n",
           s->hit.lag, s->hit.overlap, s->start[0], s->start[1], s->delay,
           s->hit.correlation, s->hit.gain_db, s->hit.rms_difference);
    s->prepared = 1;
    return 1;
}

int ff_align_audio_output(AVFilterContext *ctx, AudioState *s)
{
    int count = FFMIN(1024, (int)s->hit.overlap - s->next);
    for (int k = 0; k < 2; k++) {
        AVFilterLink *out = ctx->outputs[ctx->nb_outputs - 2 + k];
        int pos = s->next + FFMAX(0, k ? s->hit.lag : -s->hit.lag);
        AVFrame *f;
        int ret;
        if (ff_outlink_get_status(out))
            continue;
        if (count <= 0) {
            ff_outlink_set_status(out, AVERROR_EOF, s->next);
            continue;
        }
        if (pos > s->n[k] - count)
            return AVERROR_INVALIDDATA;
        f = ff_get_audio_buffer(out, count);
        if (!f)
            return AVERROR(ENOMEM);
        memcpy(f->data[0], s->pcm[k] + pos, count * sizeof(float));
        f->pts = s->next;
        f->duration = count;
        f->time_base = out->time_base;
        if ((ret = ff_filter_frame(out, f)) < 0)
            return ret;
    }
    s->next += count;
    if (count)
        ff_filter_set_ready(ctx, 100);
    return 0;
}

void ff_align_audio_free(AudioState *s)
{
    for (int k = 0; k < 2; k++)
        av_freep(&s->pcm[k]);
}

static void uninit(AVFilterContext *ctx)
{
    ff_align_audio_free(ctx->priv);
}

static int activate(AVFilterContext *ctx)
{
    AudioState *s = ctx->priv;
    int ret;
    if (ff_outlink_get_status(ctx->outputs[0]) && ff_outlink_get_status(ctx->outputs[1])) {
        for (int k = 0; k < 2; k++)
            ff_inlink_set_status(ctx->inputs[k], AVERROR_EOF);
        return 0;
    }
    if (!ff_outlink_frame_wanted(ctx->outputs[0]) && !ff_outlink_frame_wanted(ctx->outputs[1]))
        return FFERROR_NOT_READY;
    ret = ff_align_audio_input(ctx, s);
    return ret <= 0 ? ret : ff_align_audio_output(ctx, s);
}

static const AVFilterPad pads[] = {
    { .name = "reference", .type = AVMEDIA_TYPE_AUDIO },
    { .name = "candidate", .type = AVMEDIA_TYPE_AUDIO },
};

static const AVFilterPad outputs[] = {
    { .name = "reference", .type = AVMEDIA_TYPE_AUDIO, .config_props = ff_align_audio_props },
    { .name = "candidate", .type = AVMEDIA_TYPE_AUDIO, .config_props = ff_align_audio_props },
};

const FFFilter ff_af_audioalign = {
    .p.name = "audioalign",
    .p.description = NULL_IF_CONFIG_SMALL("Align the common interval of two bounded audio inputs."),
    .priv_size = sizeof(AudioState),
    .uninit = uninit,
    FILTER_INPUTS(pads),
    FILTER_OUTPUTS(outputs),
    FILTER_QUERY_FUNC2(ff_align_formats),
    .activate = activate,
};
