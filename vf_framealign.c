/*
 * Copyright (c) 2026 Christi Kennedy
 * SPDX-License-Identifier: LGPL-2.1-or-later
 *
 * The bounded Rust matcher emits after both inputs end. Explicit index mode
 * streams corresponding positions without invoking the matcher.
 */
#include <inttypes.h>
#include <stdint.h>
#include <string.h>

#include "libavutil/attributes.h"
#include "libavutil/dict.h"
#include "libavutil/mathematics.h"
#include "libavutil/opt.h"
#include "libavutil/mem.h"
#include "libswscale/swscale.h"
#include "avfilter.h"
#include "filters.h"
#include "video.h"
#include "config_components.h"
#ifdef CONFIG_AVALIGN_FILTER
#if CONFIG_AVALIGN_FILTER
#define HAVE_AVALIGN 1
#include "audioalign.h"
#endif
#endif

#define LIMIT 2048
#define PLANE (32 * 32)
#define STRIDE (3 * PLANE)
#define MIB (1024LL * 1024)
/* Separate limit in the Rust regional API, in pixels per deck. */
#define REGIONAL_PIXELS (128LL * MIB)

typedef struct Match {
    uint32_t reference, candidate, distance;
    uint32_t left_step, right_step, run;
} Match;

typedef struct SceneMark {
    uint32_t id, start, end;
    int32_t repeat_of, peer;
    uint32_t recurring;
} SceneMark;

#ifdef FRAMEALIGN_LEGACY_ABI
extern int32_t framealign_batch_v1(const uint8_t *a, size_t na, const uint8_t *b,
                                  size_t nb, const int64_t *apos, const int64_t *bpos,
                                  uint32_t flags, Match *out, size_t capacity);
#else
extern int32_t framealign_batch_v2(const uint8_t *a, size_t na, const uint8_t *b,
                                  size_t nb, const int64_t *apos, const int64_t *bpos,
                                  uint32_t flags, Match *out, size_t capacity,
                                  SceneMark *left_marks, SceneMark *right_marks);
#endif

#ifdef FRAMEALIGN_TRACE
typedef struct GapHint {
    uint32_t reference, candidate, distance, tier, scene_peer, scope;
    uint32_t left_step, right_step, run, phase_milli, center_sad, ring_sad;
} GapHint;
extern int32_t framealign_batch_v3(const uint8_t *a, size_t na, const uint8_t *b,
                                  size_t nb, const int64_t *apos, const int64_t *bpos,
                                  uint32_t flags, Match *out, size_t capacity,
                                  SceneMark *left_marks, SceneMark *right_marks, GapHint *hints);
#endif

typedef struct Input {
    AVFrame *frames[LIMIT];
    int64_t pts_us[LIMIT];
    uint8_t *features;
    SwsContext *gray, *color;
    AVFrame *thumbnail;
    SceneMark *marks;
    int count, eof;
} Input;

typedef struct FrameAlignContext {
    const AVClass *class;
    int relock, file_recovery, texture, blend_guard, context, scenes, guard_replays, guard_chroma;
#ifdef FRAMEALIGN_TRACE
    int trace_gaps, regional, cadence, cli_defaults;
#endif
    Input in[2];
    Match matches[LIMIT];
    int prepared, count, next;
    int max_pairs, emit_count, gap_spans, timeline_events, cadence_report;
    int buffer_mib;
    int64_t picture_bytes;
    int alignment, rate_map;
    AVFrame *pending[2];
    int64_t positions[2], dispatched;
#ifdef HAVE_AVALIGN
    AudioState audio;
    int reported;
#endif
} FrameAlignContext;

static const AVOption framealign_options[] = {
#ifndef FRAMEALIGN_LEGACY_ABI
#ifndef FRAMEALIGN_NO_CHROMA
#ifdef FRAMEALIGN_TRACE
#ifdef FRAMEALIGN_REGIONAL
    { "regional_recovery", "Regional matches: 1 picture (audio with avalign), 2 shared clock",
      offsetof(FrameAlignContext, regional), AV_OPT_TYPE_INT, {.i64=0}, 0, 2,
      AV_OPT_FLAG_VIDEO_PARAM | AV_OPT_FLAG_FILTERING_PARAM },
#ifndef FRAMEALIGN_NO_CADENCE
    { "cadence_recovery", "Verify ambiguous 4:5 repeat gaps after enhanced matching",
      offsetof(FrameAlignContext, cadence), AV_OPT_TYPE_BOOL, {.i64=0}, 0, 1,
      AV_OPT_FLAG_VIDEO_PARAM | AV_OPT_FLAG_FILTERING_PARAM },
#endif
#endif
#ifdef FRAMEALIGN_CLI_DEFAULTS
    { "cli_defaults", "Use standalone FrameAlign median63 scoring without optional recovery or scene analysis",
      offsetof(FrameAlignContext, cli_defaults), AV_OPT_TYPE_BOOL, {.i64=0}, 0, 1,
      AV_OPT_FLAG_VIDEO_PARAM | AV_OPT_FLAG_FILTERING_PARAM },
#endif
    { "trace_gaps", "Log unscored timing candidates for review without changing either output",
      offsetof(FrameAlignContext, trace_gaps), AV_OPT_TYPE_BOOL, {.i64=0}, 0, 1,
      AV_OPT_FLAG_VIDEO_PARAM | AV_OPT_FLAG_FILTERING_PARAM },
#endif
    { "guard_chroma", "Withhold persistent color timing conflicts",
      offsetof(FrameAlignContext, guard_chroma), AV_OPT_TYPE_BOOL, {.i64=0}, 0, 1,
      AV_OPT_FLAG_VIDEO_PARAM | AV_OPT_FLAG_FILTERING_PARAM },
#endif
    { "guard_replays", "Withhold pairs with a competing run in either input",
      offsetof(FrameAlignContext, guard_replays), AV_OPT_TYPE_BOOL, {.i64=0}, 0, 1,
      AV_OPT_FLAG_VIDEO_PARAM | AV_OPT_FLAG_FILTERING_PARAM },
    { "scenes", "Report hard cuts and repeated shots on both inputs",
      offsetof(FrameAlignContext, scenes), AV_OPT_TYPE_BOOL, {.i64=0}, 0, 1,
      AV_OPT_FLAG_VIDEO_PARAM | AV_OPT_FLAG_FILTERING_PARAM },
#endif
    { "file_recovery", "Declare two completed files and retry gaps using Rust (excludes relock)",
      offsetof(FrameAlignContext, file_recovery), AV_OPT_TYPE_BOOL, {.i64=0}, 0, 1,
      AV_OPT_FLAG_VIDEO_PARAM | AV_OPT_FLAG_FILTERING_PARAM },
    { "relock", "Use the Rust sequence index to recover distant offsets",
      offsetof(FrameAlignContext, relock), AV_OPT_TYPE_BOOL, {.i64=0}, 0, 1,
      AV_OPT_FLAG_VIDEO_PARAM | AV_OPT_FLAG_FILTERING_PARAM },
    { "texture", "Recover fine detail using reciprocal thumbnail sequences beyond the hash cutoff",
      offsetof(FrameAlignContext, texture), AV_OPT_TYPE_BOOL, {.i64=0}, 0, 1,
      AV_OPT_FLAG_VIDEO_PARAM | AV_OPT_FLAG_FILTERING_PARAM },
    { "context", "Use two-sided motion evidence to review ambiguous pairs and weak blends",
      offsetof(FrameAlignContext, context), AV_OPT_TYPE_BOOL, {.i64=0}, 0, 1,
      AV_OPT_FLAG_VIDEO_PARAM | AV_OPT_FLAG_FILTERING_PARAM },
    { "blend_guard", "Withhold additional possible blends using regional motion evidence",
      offsetof(FrameAlignContext, blend_guard), AV_OPT_TYPE_BOOL, {.i64=0}, 0, 1,
      AV_OPT_FLAG_VIDEO_PARAM | AV_OPT_FLAG_FILTERING_PARAM },
    { "max_pairs", "Emit at most N aligned pairs after analysis (0 means all)",
      offsetof(FrameAlignContext, max_pairs), AV_OPT_TYPE_INT, {.i64=0}, 0, 100000,
      AV_OPT_FLAG_VIDEO_PARAM | AV_OPT_FLAG_FILTERING_PARAM },
#ifdef FRAMEALIGN_CLOCK_RUNS
    { "cadence_report", "Log scan flags, clock intervals and non-unit pair steps",
      offsetof(FrameAlignContext, cadence_report), AV_OPT_TYPE_BOOL, {.i64=0}, 0, 1,
      AV_OPT_FLAG_VIDEO_PARAM | AV_OPT_FLAG_FILTERING_PARAM },
#endif
#ifdef FRAMEALIGN_EVENTS
    { "timeline_events", "Log clock, quiet-run and two-sided gap evidence as JSON records",
      offsetof(FrameAlignContext, timeline_events), AV_OPT_TYPE_BOOL, {.i64=0}, 0, 1,
      AV_OPT_FLAG_VIDEO_PARAM | AV_OPT_FLAG_FILTERING_PARAM },
#endif
    { "gap_spans", "Log half-open unmatched ranges before applying the output limit",
      offsetof(FrameAlignContext, gap_spans), AV_OPT_TYPE_BOOL, {.i64=0}, 0, 1,
      AV_OPT_FLAG_VIDEO_PARAM | AV_OPT_FLAG_FILTERING_PARAM },
    { "alignment", "Recognize pictures (on) or pair by position without measuring a match (off)",
      offsetof(FrameAlignContext, alignment), AV_OPT_TYPE_BOOL, {.i64=1}, 0, 1,
      AV_OPT_FLAG_VIDEO_PARAM | AV_OPT_FLAG_FILTERING_PARAM },
#ifdef FRAMEALIGN_TRACE
    { "rate_map", "Allow verified frame reuse across rates with file_recovery",
      offsetof(FrameAlignContext, rate_map), AV_OPT_TYPE_BOOL, {.i64=0}, 0, 1,
      AV_OPT_FLAG_VIDEO_PARAM | AV_OPT_FLAG_FILTERING_PARAM },
#endif
    { "buffer_mib", "Combined packed picture budget in MiB for both inputs (excludes overhead)",
      offsetof(FrameAlignContext, buffer_mib), AV_OPT_TYPE_INT, {.i64=2048}, 1, 65536,
      AV_OPT_FLAG_VIDEO_PARAM | AV_OPT_FLAG_FILTERING_PARAM },
    { NULL }
};
AVFILTER_DEFINE_CLASS(framealign);

static int output_props(AVFilterLink *out)
{
    AVFilterContext *ctx = out->src;
    const FrameAlignContext *s = ctx->priv;
    AVFilterLink *in = ctx->inputs[out == ctx->outputs[1]];
    AVRational rate = ff_filter_link(ctx->inputs[0])->frame_rate;
    if (!s->alignment && (ctx->nb_inputs != 2 || s->relock || s->file_recovery || s->rate_map ||
        s->texture || s->context || s->blend_guard || s->scenes || s->guard_replays ||
        s->guard_chroma || s->timeline_events || s->cadence_report
#ifdef FRAMEALIGN_TRACE
        || s->trace_gaps || s->regional || s->cadence || s->cli_defaults
#endif
        )) {
        av_log(ctx, AV_LOG_ERROR, "alignment=off requires framealign without recognition or analysis options. "
               "Only max_pairs and gap_spans may be combined with it.\n");
        return AVERROR(EINVAL);
    }
    if (rate.num <= 0 || rate.den <= 0)
        rate = (AVRational){25, 1};
    ff_filter_link(out)->frame_rate = rate;
    out->time_base = av_inv_q(rate);
    out->w = in->w;
    out->h = in->h;
    out->sample_aspect_ratio = in->sample_aspect_ratio;
    return 0;
}

// Match the CLI's scale=32:32:flags=area,format=gray. The legacy scaler
// cannot see a tagged input matrix. The frame API can, including BT.709.
static int gray_plane(Input *in, const AVFrame *f, uint8_t *dst)
{
    AVFrame *src = av_frame_clone(f);
    AVFrame *out = in->thumbnail;
    int ret;
    if (!src)
        return AVERROR(ENOMEM);
    // vf_scale defaults to progressive scaling and unspecified input chroma
    // location. Change only this reference, never the retained source frame.
    src->flags &= ~AV_FRAME_FLAG_INTERLACED;
    src->chroma_location = AVCHROMA_LOC_UNSPECIFIED;
    out->color_primaries = src->color_primaries;
    out->color_trc = src->color_trc;
    out->colorspace = AVCOL_SPC_UNSPECIFIED;
    out->color_range = AVCOL_RANGE_JPEG;
    ret = sws_scale_frame(in->gray, out, src);
    av_frame_free(&src);
    if (ret < 0)
        return ret;
    for (int y = 0; y < 32; y++)
        memcpy(dst + y * 32, out->data[0] + y * out->linesize[0], 32);
    return 0;
}

static int collect(AVFilterContext *ctx, int k, AVFrame *f)
{
    FrameAlignContext *s = ctx->priv;
    Input *in = &s->in[k];
    int64_t bytes;
    uint8_t *dst, *planes[4];
    int ret;
    int strides[4] = {32, 32, 32, 0};
    if (in->count >= LIMIT) {
        av_log(ctx, AV_LOG_ERROR,
               "Batch limit exceeded on %s at picture %d (%d pictures per input). "
               "Trim before alignment or use the file matcher.\n",
               k ? "candidate" : "reference", in->count + 1, LIMIT);
        return AVERROR(E2BIG);
    }
    if (f->width != ctx->inputs[k]->w || f->height != ctx->inputs[k]->h ||
        f->format != AV_PIX_FMT_YUV420P || f->color_range == AVCOL_RANGE_JPEG) {
        av_log(ctx, AV_LOG_ERROR, "Use fixed-size limited-range yuv420p for this prototype.\n");
        return AVERROR(EINVAL);
    }
    /* Count visible Y, U and V samples. Chroma rounds up on odd edges.
     * Retained buffers may also contain padding and cropped-out pixels. */
    bytes = (int64_t)f->width * f->height +
            2 * ((f->width + 1LL) / 2) * ((f->height + 1LL) / 2);
    if (bytes > s->buffer_mib * MIB - s->picture_bytes) {
        av_log(ctx, AV_LOG_ERROR,
               "Batch limit exceeded on %s at picture %d (buffer_mib=%d shared by both inputs). "
               "Increase buffer_mib if memory permits, trim both inputs or use the file matcher.\n",
               k ? "candidate" : "reference", in->count + 1, s->buffer_mib);
        return AVERROR(E2BIG);
    }
#ifdef FRAMEALIGN_REGIONAL
    if (s->regional && (int64_t)f->width * f->height > REGIONAL_PIXELS / (in->count + 1)) {
        av_log(ctx, AV_LOG_ERROR,
               "Regional recovery exceeds 134217728 pixels per input. "
               "Trim the inputs or disable regional_recovery.\n");
        return AVERROR(E2BIG);
    }
#endif
    if (!in->features) {
        in->features = av_mallocz(LIMIT * STRIDE + 64);
        in->gray = sws_alloc_context();
        in->thumbnail = av_frame_alloc();
        in->color = sws_getContext(f->width, f->height, f->format, 32, 32,
                                   AV_PIX_FMT_YUV444P, SWS_AREA, NULL, NULL, NULL);
        if (!in->features || !in->gray || !in->color || !in->thumbnail)
            return AVERROR(ENOMEM);
        in->gray->flags = SWS_AREA;
        in->thumbnail->format = AV_PIX_FMT_GRAY8;
        in->thumbnail->width = in->thumbnail->height = 32;
        if ((ret = av_frame_get_buffer(in->thumbnail, 32)) < 0)
            return ret;
    }
    dst = in->features + in->count * STRIDE;
    planes[0] = dst;
    planes[1] = dst + PLANE;
    planes[2] = dst + 2 * PLANE;
    planes[3] = NULL;
    if (sws_scale(in->color, (const uint8_t *const *)f->data, f->linesize, 0,
                  f->height, planes, strides) != 32)
        return AVERROR_EXTERNAL;
    if ((ret = gray_plane(in, f, dst)) < 0)
        return ret;
    s->picture_bytes += bytes;
    in->pts_us[in->count] = f->pts == AV_NOPTS_VALUE ? AV_NOPTS_VALUE :
        av_rescale_q(f->pts, ctx->inputs[k]->time_base, AV_TIME_BASE_Q);
    in->frames[in->count++] = f;
    return 0;
}

#ifdef FRAMEALIGN_REGIONAL
/* Keep the original AVFrames for output. Pack pixels only on explicit request
 * and release these copies before emitting the first verified pair. */
typedef struct RegionalDeck {
    const uint8_t *pictures, *thumbnails;
    const int64_t *times;
    size_t count;
    const float *pcm;
    size_t samples;
    int64_t origin;
} RegionalDeck;

#ifdef FRAMEALIGN_NO_INITIAL
#define REGIONAL_MATCH framealign_regional_v1
#else
#define REGIONAL_MATCH framealign_regional_v2
#endif
extern int32_t REGIONAL_MATCH(const RegionalDeck *, size_t, size_t, uint32_t, Match *,
                                      size_t, SceneMark *, SceneMark *, GapHint *, uint32_t *, uint32_t);

static int regional(AVFilterContext *ctx, GapHint *hints, uint32_t flags, int capacity)
{
    FrameAlignContext *s = ctx->priv;
    const int w = ctx->inputs[0]->w, h = ctx->inputs[0]->h;
    const int64_t pixels = (int64_t)w * h;
    RegionalDeck decks[2] = { 0 };
    uint8_t *images[2] = { NULL, NULL };
    uint32_t stats[8] = { 0 };
    int count, ret = 0;
    if (w < 32 || h < 32 || (w | h) & 1 || w != ctx->inputs[1]->w || h != ctx->inputs[1]->h ||
        pixels > REGIONAL_PIXELS / FFMAX(s->in[0].count, s->in[1].count)) {
        av_log(ctx, AV_LOG_ERROR, "Regional recovery needs equal even sizes and at most 134217728 pixels per input.\n");
        return AVERROR(EINVAL);
    }
    for (int k = 0; k < 2; k++) {
        Input *in = &s->in[k];
        size_t frame_size = pixels + pixels / 2;
        uint8_t *dst = images[k] = av_malloc_array(in->count, frame_size);
        if (!dst) {
            ret = AVERROR(ENOMEM);
            goto end;
        }
        for (int i = 0; i < in->count; i++) {
            const AVFrame *f = in->frames[i];
            for (int p = 0; p < 3; p++) {
                const int cols = p ? w / 2 : w, rows = p ? h / 2 : h;
                for (int y = 0; y < rows; y++) {
                    memcpy(dst, f->data[p] + (ptrdiff_t)y * f->linesize[p], cols);
                    dst += cols;
                }
            }
        }
        decks[k].pictures = images[k];
        decks[k].thumbnails = in->features;
        decks[k].times = in->pts_us;
        decks[k].count = in->count;
#ifdef HAVE_AVALIGN
        if (s->regional == 1 && ctx->nb_inputs == 4 && s->audio.n[0] && s->audio.n[1]) {
            decks[k].pcm = s->audio.pcm[k];
            decks[k].samples = s->audio.n[k];
            decks[k].origin = s->audio.start[k];
        }
#endif
    }
    count = REGIONAL_MATCH(decks, w, h, flags, s->matches, capacity,
                                   s->in[0].marks, s->in[1].marks,
                                   s->trace_gaps ? hints : NULL, stats, s->regional == 2);
    if (count < 0 || count > capacity) {
        av_log(ctx, AV_LOG_ERROR, "Regional comparison failed. Check input geometry and timestamps.\n");
        ret = AVERROR_INVALIDDATA;
        goto end;
    }
    av_log(ctx, AV_LOG_INFO, "regional_added=%u replay_vetoes=%u detail_vetoes=%u audio_anchors=%u prior_vetoes=%u mode=%s support_vetoes=%u phase_vetoes=%u initial_withheld=%u\n",
           stats[0], stats[1], stats[2], stats[3], stats[4],
           s->regional == 2 ? "shared_clock" : ctx->nb_inputs == 4 ? "audio" : "picture", stats[5], stats[6], stats[7]);
    s->count = count;
end:
    av_free(images[0]);
    av_free(images[1]);
    return ret;
}
#endif

/* Use the complete validated map so omitted pairs never appear as gaps. */
static void report_gap_spans(AVFilterContext *ctx)
{
    const FrameAlignContext *s = ctx->priv;
    int left = 0, right = 0;
    for (int k = 0; k <= s->count; k++) {
        const int end_left  = k < s->count ? (int)s->matches[k].reference : s->in[0].count;
        const int end_right = k < s->count ? (int)s->matches[k].candidate : s->in[1].count;
        if (left < end_left || right < end_right) {
            const char *position = !s->count ? "unresolved" : !k ? "lead" :
                                   k == s->count ? "tail" : "interior";
            av_log(ctx, AV_LOG_INFO, "gap_span position=%s left=[%d,%d) right=[%d,%d)\n",
                   position, left, FFMAX(left, end_left), right, FFMAX(right, end_right));
        }
        left = end_left + 1;
        right = end_right + 1;
    }
}

#ifdef FRAMEALIGN_EVENTS
extern int32_t framealign_events_v1(const uint8_t *, size_t, const uint8_t *, size_t,
                                    const int64_t *, const int64_t *, const Match *, size_t,
                                    void *, void (*)(void *, const uint8_t *, int32_t));

static void log_event(void *ctx, const uint8_t *row, int32_t length)
{
    av_log(ctx, AV_LOG_INFO, "timeline_event=%.*s\n", (int)length, (const char *)row);
}
#endif

#ifdef FRAMEALIGN_CLOCK_RUNS
extern int32_t framealign_clock_runs_v1(const int64_t *, const uint8_t *, size_t,
                                        const int64_t *, const uint8_t *, size_t,
                                        const Match *, size_t, void *,
                                        void (*)(void *, const uint8_t *, int32_t));

static void log_clock_run(void *ctx, const uint8_t *row, int32_t length)
{
    av_log(ctx, AV_LOG_INFO, "cadence_report=%.*s\n", (int)length, (const char *)row);
}

static int report_cadence(AVFilterContext *ctx)
{
    const FrameAlignContext *s = ctx->priv;
    uint8_t scan[2][LIMIT];
    for (int k = 0; k < 2; k++) {
        const Input *in = &s->in[k];
        for (int i = 0; i < in->count; i++) {
            int flags = in->frames[i]->flags;
            scan[k][i] = !(flags & AV_FRAME_FLAG_INTERLACED) ? 'P' :
                          (flags & AV_FRAME_FLAG_TOP_FIELD_FIRST) ? 'T' : 'B';
        }
    }
    return framealign_clock_runs_v1(s->in[0].pts_us, scan[0], s->in[0].count,
                                    s->in[1].pts_us, scan[1], s->in[1].count,
                                    s->matches, s->count, ctx, log_clock_run);
}
#endif

static int prepare(AVFilterContext *ctx)
{
    FrameAlignContext *s = ctx->priv;
    Input *a = &s->in[0], *b = &s->in[1];
    uint32_t flags = s->relock | (s->texture << 1) | (s->blend_guard << 2) |
                           (s->context << 3) | (s->guard_replays << 4) | (s->guard_chroma << 5) |
                           (s->file_recovery << 6) | (s->rate_map << 9);
    if (s->relock && s->file_recovery) {
        av_log(ctx, AV_LOG_ERROR, "Choose file_recovery or relock, not both.\n");
        return AVERROR(EINVAL);
    }
#ifdef FRAMEALIGN_LEGACY_ABI
    if (a->count && b->count)
        s->count = framealign_batch_v1(a->features, a->count, b->features,
                                       b->count, a->pts_us, b->pts_us,
                                       flags, s->matches, LIMIT);
#else
    if (s->scenes && a->count && b->count) {
        a->marks = av_calloc(a->count, sizeof(*a->marks));
        b->marks = av_calloc(b->count, sizeof(*b->marks));
        if (!a->marks || !b->marks)
            return AVERROR(ENOMEM);
    }
#ifdef FRAMEALIGN_TRACE
    if (s->rate_map && (!s->file_recovery || s->regional || s->cadence || s->cli_defaults)) {
        av_log(ctx, AV_LOG_ERROR, "rate_map requires file_recovery without regional_recovery, cadence_recovery or cli_defaults.\n");
        return AVERROR(EINVAL);
    }
#ifdef FRAMEALIGN_CLI_DEFAULTS
    if (s->cli_defaults) {
        if (flags || s->regional || s->cadence || s->scenes || s->trace_gaps) {
            av_log(ctx, AV_LOG_ERROR, "cli_defaults requires standalone settings without recovery, scenes or trace_gaps.\n");
            return AVERROR(EINVAL);
        }
        flags = 1U << 8;
    }
#endif
    if (s->cadence)
        flags |= 128U;
    if (s->regional || s->cadence)
        flags |= 62U | (s->file_recovery ? 0U : 1U);
    if ((s->trace_gaps || s->regional || s->cadence) && a->count && b->count) {
        const int capacity = s->rate_map ? FFMAX(a->count, b->count) : FFMIN(a->count, b->count);
        GapHint *hints = av_calloc(capacity, sizeof(*hints));
        int n = 0;
        if (!hints)
            return AVERROR(ENOMEM);
#ifdef FRAMEALIGN_REGIONAL
        if (s->regional) {
            int ret = regional(ctx, hints, flags, capacity);
            if (ret < 0) {
                av_free(hints);
                return ret;
            }
        } else
#endif
            s->count = framealign_batch_v3(a->features, a->count, b->features, b->count,
                                           a->pts_us, b->pts_us, flags, s->matches, capacity,
                                           a->marks, b->marks, hints);
        for (; s->trace_gaps && s->count >= 0 && n < capacity && hints[n].tier; n++) {
            const GapHint *h = &hints[n];
            if (h->reference >= a->count || h->candidate >= b->count ||
                h->tier > 4 || h->distance > 8 || h->scope > 3 ||
                (n && (h->reference <= h[-1].reference || h->candidate <= h[-1].candidate))) {
                av_free(hints);
                return AVERROR_INVALIDDATA;
            }
            av_log(ctx, AV_LOG_INFO, "gap_hint reference=%u candidate=%u distance=%u tier=%u "
                   "scene_peer=%u scope=%u steps=%u,%u,%u phase_milli=%u center_sad=%u ring_sad=%u "
                   "reference_pts=%"PRId64" candidate_pts=%"PRId64" scored=0\n",
                   h->reference, h->candidate, h->distance, h->tier, h->scene_peer, h->scope,
                   h->left_step, h->right_step, h->run, h->phase_milli, h->center_sad, h->ring_sad,
                   a->frames[h->reference]->pts, b->frames[h->candidate]->pts);
        }
        av_free(hints);
        if (s->trace_gaps && s->count >= 0)
            av_log(ctx, AV_LOG_INFO, "gap_hints=%d scored=0\n", n);
    } else
#endif
    if (a->count && b->count)
        s->count = framealign_batch_v2(a->features, a->count, b->features,
                                       b->count, a->pts_us, b->pts_us,
                                       flags, s->matches, LIMIT, a->marks, b->marks);
#endif
    if (s->count < 0 || s->count > (s->rate_map ? FFMAX(a->count, b->count) : FFMIN(a->count, b->count)))
        return AVERROR_EXTERNAL;
    for (int n = 0; n < s->count; n++) {
        const Match *m = &s->matches[n];
        if (m->reference >= a->count || m->candidate >= b->count || m->distance > 64)
            return AVERROR_INVALIDDATA;
        if (n) {
            const int same_left  = m->reference == m[-1].reference;
            const int same_right = m->candidate == m[-1].candidate;
            if (m->reference < m[-1].reference || m->candidate < m[-1].candidate ||
                (same_left && same_right) || (!s->rate_map && (same_left || same_right)))
                return AVERROR_INVALIDDATA;
        }
    }
#ifdef FRAMEALIGN_EVENTS
    if (s->timeline_events &&
        framealign_events_v1(a->features, a->count, b->features, b->count,
                             a->pts_us, b->pts_us, s->matches, s->count, ctx, log_event) < 0)
        return AVERROR_EXTERNAL;
#endif
#ifdef FRAMEALIGN_CLOCK_RUNS
    if (s->cadence_report && report_cadence(ctx) < 0)
        return AVERROR_EXTERNAL;
#endif
    if (s->gap_spans)
        report_gap_spans(ctx);
    /* Limit only output. Keep the full validated map for timestamps and A/V analysis. */
    s->emit_count = s->max_pairs ? FFMIN(s->count, s->max_pairs) : s->count;
    if (s->max_pairs)
        av_log(ctx, AV_LOG_INFO, "pair_output limit=%d available=%d planned=%d omitted=%d\n",
               s->max_pairs, s->count, s->emit_count, s->count - s->emit_count);
    av_log(ctx, AV_LOG_INFO, "framealign reference_count=%d candidate_count=%d matched=%d scope=plan\n",
           a->count, b->count, s->emit_count);
    for (int k = 0; k < 2; k++) {
        const Input *in = &s->in[k];
        for (int i = 0; in->marks && i < in->count; i++) {
            const SceneMark *m = &in->marks[i];
            if (m->start > i || m->end <= i || m->end > in->count)
                return AVERROR_INVALIDDATA;
            if (m->start == i)
                av_log(ctx, AV_LOG_INFO, "scene side=%d id=%u start=%u end=%u repeat_of=%d peer=%d recurring=%u\n",
                       k, m->id, m->start, m->end, m->repeat_of, m->peer, m->recurring);
        }
    }
    s->prepared = 1;
    return 0;
}

static int send_pair(AVFilterContext *ctx, AVFrame **slot[2], int64_t index)
{
    int ret;
    for (int k = 0; k < 2; k++) {
        AVFrame *f = *slot[k];
        *slot[k] = NULL;
        if (ff_outlink_get_status(ctx->outputs[k])) {
            av_frame_free(&f);
            continue;
        }
        f->pts = index;
        f->duration = 1;
        f->time_base = ctx->outputs[k]->time_base;
        ret = ff_filter_frame(ctx->outputs[k], f);
        if (ret < 0)
            return ret;
    }
    return 0;
}

/* A preceding alignment filter may have attached a distance, scene or color
 * decision. It belongs to that earlier comparison, never to this index pair. */
static int index_pair(AVFilterContext *ctx)
{
    FrameAlignContext *s = ctx->priv;
    AVFrame **slot[2] = { &s->pending[0], &s->pending[1] };
    const int64_t n = s->dispatched;
    int64_t us[2];
    int ret;
    for (int k = 0; k < 2; k++) {
        int64_t pts = s->pending[k]->pts;
        us[k] = pts == AV_NOPTS_VALUE ? pts : av_rescale_q(pts, ctx->inputs[k]->time_base, AV_TIME_BASE_Q);
    }
    for (int k = 0; k < 2; k++) {
        AVDictionary **meta = &s->pending[k]->metadata;
        const AVDictionaryEntry *entry;
        while ((entry = av_dict_get(*meta, "lavfi.phalign.", NULL, AV_DICT_IGNORE_SUFFIX))) {
            ret = av_dict_set(meta, entry->key, NULL, 0);
            if (ret < 0)
                return ret;
        }
        if ((ret = av_dict_set(meta, "lavfi.phalign.source", "index", 0)) < 0 ||
            (ret = av_dict_set(meta, "lavfi.phalign.alignment", "off", 0)) < 0)
            return ret;
#define SET(name, val) do { ret = av_dict_set_int(meta, "lavfi.phalign." name, val, 0); if (ret < 0) return ret; } while (0)
        SET("measured", 0);
        SET("pair", n);
        SET("reference", n);
        SET("candidate", n);
        SET("reference_pts", s->pending[0]->pts);
        SET("candidate_pts", s->pending[1]->pts);
        SET("reference_us", us[0]);
        SET("candidate_us", us[1]);
#undef SET
    }
    av_log(ctx, AV_LOG_INFO, "position=%"PRId64" reference=%"PRId64" candidate=%"PRId64
           " source=index alignment=off measured=0 reference_pts=%"PRId64" candidate_pts=%"PRId64" stage=dispatch\n",
           n, n, n, s->pending[0]->pts, s->pending[1]->pts);
    ret = send_pair(ctx, slot, n);
    if (ret >= 0)
        s->dispatched++;
    return ret;
}

/* Keep at most one picture per deck. Drain the longer input to report its
 * actual tail without filling it with fabricated partners. */
static int activate_index(AVFilterContext *ctx)
{
    FrameAlignContext *s = ctx->priv;
    for (int k = 0; k < 2; k++) {
        AVFilterLink *link = ctx->inputs[k];
        int ret, status;
        int64_t pts;
        if (s->pending[k] || s->in[k].eof)
            continue;
        ret = ff_inlink_consume_frame(link, &s->pending[k]);
        if (ret < 0)
            return ret;
        if (ret > 0) {
            s->positions[k]++;
        } else if (ff_inlink_acknowledge_status(link, &status, &pts)) {
            if (status != AVERROR_EOF)
                return status;
            s->in[k].eof = 1;
        } else {
            ff_inlink_request_frame(link);
        }
    }
    if (s->in[0].eof && s->in[1].eof) {
        int64_t a = s->positions[0], b = s->positions[1], paired = FFMIN(a, b);
        if (s->gap_spans && a != b)
            av_log(ctx, AV_LOG_INFO, "gap_span position=tail left=[%"PRId64",%"PRId64") right=[%"PRId64",%"PRId64")\n",
                   paired, a, paired, b);
        av_log(ctx, AV_LOG_INFO, "framealign alignment=off source=index measured=0 reference_count=%"PRId64
               " candidate_count=%"PRId64" paired=%"PRId64" dispatched=%"PRId64" omitted=%"PRId64
               " reference_tail=%"PRId64" candidate_tail=%"PRId64"\n",
               a, b, paired, s->dispatched, paired - s->dispatched, a - paired, b - paired);
        for (int k = 0; k < 2; k++)
            if (!ff_outlink_get_status(ctx->outputs[k]))
                ff_outlink_set_status(ctx->outputs[k], AVERROR_EOF, s->dispatched);
    } else if ((s->pending[0] || s->in[0].eof) && (s->pending[1] || s->in[1].eof)) {
        ff_filter_set_ready(ctx, 100);
        if (s->pending[0] && s->pending[1] && (!s->max_pairs || s->dispatched < s->max_pairs))
            return index_pair(ctx);
        av_frame_free(&s->pending[0]);
        av_frame_free(&s->pending[1]);
    }
    return 0;
}

static int dispatch_match(AVFilterContext *ctx, AVFrame **slot[2])
{
    FrameAlignContext *s = ctx->priv;
    Match m = s->matches[s->next];
    int ret;
    for (int k = 0; k < 2; k++) {
        AVDictionary **meta = &(*slot[k])->metadata;
#define SET(name, val) do { ret = av_dict_set_int(meta, "lavfi.phalign." name, val, 0); if (ret < 0) return ret; } while (0)
        if (av_dict_get(*meta, "lavfi.phalign.alignment", NULL, 0)) {
            if ((ret = av_dict_set(meta, "lavfi.phalign.source", "recognition", 0)) < 0 ||
                (ret = av_dict_set(meta, "lavfi.phalign.alignment", "on", 0)) < 0)
                return ret;
            SET("measured", 1);
        }
        SET("pair", s->next);
        SET("reference", m.reference);
        SET("candidate", m.candidate);
        SET("reference_pts", (*slot[0])->pts);
        SET("candidate_pts", (*slot[1])->pts);
        SET("distance", m.distance);
        SET("reference_us", s->in[0].pts_us[m.reference]);
        SET("candidate_us", s->in[1].pts_us[m.candidate]);
        SET("reference_step", m.left_step);
        SET("candidate_step", m.right_step);
        SET("step_run", m.run);
        if (s->scenes) {
            const SceneMark *left = &s->in[0].marks[m.reference];
            const SceneMark *right = &s->in[1].marks[m.candidate];
            SET("reference_scene", left->id);
            SET("candidate_scene", right->id);
            SET("reference_scene_start", left->start);
            SET("candidate_scene_start", right->start);
            SET("reference_recurring", left->recurring);
            SET("candidate_recurring", right->recurring);
            SET("reference_peer_scene", left->peer);
            SET("candidate_peer_scene", right->peer);
            SET("reference_repeat_of", left->repeat_of);
            SET("candidate_repeat_of", right->repeat_of);
        }
#undef SET
    }
    /* Dispatch can precede a closed pad or cancellation. Only the sink knows delivery. */
    av_log(ctx, AV_LOG_INFO, "pair=%d reference=%u candidate=%u distance=%u reference_pts=%"PRId64" candidate_pts=%"PRId64" steps=%u,%u,%u stage=dispatch\n",
           s->next, m.reference, m.candidate, m.distance, (*slot[0])->pts, (*slot[1])->pts,
           m.left_step, m.right_step, m.run);
    ret = send_pair(ctx, slot, s->next);
    if (ret < 0)
        return ret;
    s->next++;
    return 0;
}

static int emit_pair(AVFilterContext *ctx)
{
    FrameAlignContext *s = ctx->priv;
    const Match *m = &s->matches[s->next];
    AVFrame **slot[2] = { &s->in[0].frames[m->reference], &s->in[1].frames[m->candidate] };
    AVFrame *copy = NULL;
    int ret;

    /* At most one index repeats, always contiguously. Clone before setting
     * metadata or output PTS. The final use sends the untouched original. */
    if (s->rate_map && s->next + 1 < s->emit_count) {
        const int reuse = m->reference == m[1].reference ? 0 :
                          m->candidate == m[1].candidate ? 1 : -1;
        if (reuse >= 0) {
            copy = av_frame_clone(*slot[reuse]);
            if (!copy)
                return AVERROR(ENOMEM);
            slot[reuse] = &copy;
        }
    }
    ret = dispatch_match(ctx, slot);
    /* send_pair clears consumed slots, including closed outputs. On failure
     * free any unsent clone here. uninit owns all remaining input slots. */
    av_frame_free(&copy);
    return ret;
}

static int read_video(AVFilterContext *ctx)
{
    FrameAlignContext *s = ctx->priv;
    int ret;
    if (!s->prepared) {
        for (int k = 0; k < 2; k++) {
            AVFilterLink *link = ctx->inputs[k];
            Input *in = &s->in[k];
            int status;
            int64_t pts;
            AVFrame *f;
            if (in->eof)
                continue;
            ret = ff_inlink_consume_frame(link, &f);
            if (ret < 0)
                return ret;
            if (ret > 0) {
                ret = collect(ctx, k, f);
                if (ret < 0) {
                    av_frame_free(&f);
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
#if defined(FRAMEALIGN_REGIONAL) && defined(HAVE_AVALIGN)
        if (s->regional && ctx->nb_inputs == 4 && !s->audio.prepared)
            return 0;
#endif
        ret = prepare(ctx);
        if (ret < 0)
            return ret;
    }
    return 1;
}

static int activate(AVFilterContext *ctx)
{
    FrameAlignContext *s = ctx->priv;
    int ret;
    for (int k = 0; k < 2; k++) {
        int status = ff_outlink_get_status(ctx->outputs[k]);
        /* A downstream trim can finish just one consumer. Keep the other
         * branch alive and release the unused pictures in emit_pair(). */
        if (status && (status != AVERROR_EOF || ff_outlink_get_status(ctx->outputs[1-k]))) {
            for (int j = 0; j < 2; j++)
                ff_inlink_set_status(ctx->inputs[j], status);
            if (!ff_outlink_get_status(ctx->outputs[1-k]))
                ff_outlink_set_status(ctx->outputs[1-k], status, s->alignment ? s->next : s->dispatched);
            return 0;
        }
    }
    if (!ff_outlink_frame_wanted(ctx->outputs[0]) && !ff_outlink_frame_wanted(ctx->outputs[1]))
        return FFERROR_NOT_READY;
    if (!s->alignment)
        return activate_index(ctx);
    ret = read_video(ctx);
    if (ret <= 0)
        return ret;
    if (s->next == s->emit_count) {
        for (int k = 0; k < 2; k++)
            if (!ff_outlink_get_status(ctx->outputs[k]))
                ff_outlink_set_status(ctx->outputs[k], AVERROR_EOF, s->next);
        return 0;
    }
    ff_filter_set_ready(ctx, 100);
    return emit_pair(ctx);
}

static av_cold void uninit(AVFilterContext *ctx)
{
    FrameAlignContext *s = ctx->priv;
#ifdef HAVE_AVALIGN
    ff_align_audio_free(&s->audio);
#endif
    for (int k = 0; k < 2; k++) {
        Input *in = &s->in[k];
        av_frame_free(&s->pending[k]);
        for (int n = 0; n < in->count; n++)
            av_frame_free(&in->frames[n]);
        av_freep(&in->marks);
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
    { .name = "reference", .type = AVMEDIA_TYPE_VIDEO, .config_props = output_props },
    { .name = "candidate", .type = AVMEDIA_TYPE_VIDEO, .config_props = output_props },
};

const FFFilter ff_vf_framealign = {
    .p.name = "framealign",
    .p.description = NULL_IF_CONFIG_SMALL("Match two bounded video inputs using the FrameAlign Rust core."),
    .p.priv_class = &framealign_class,
    .priv_size = sizeof(FrameAlignContext),
    .uninit = uninit,
    FILTER_INPUTS(inputs),
    FILTER_OUTPUTS(outputs),
    FILTER_PIXFMTS(AV_PIX_FMT_YUV420P),
    .activate = activate,
};

#ifdef HAVE_AVALIGN
#define avalign_options framealign_options
AVFILTER_DEFINE_CLASS(avalign);

static void compare_clocks(AVFilterContext *ctx)
{
    FrameAlignContext *s = ctx->priv;
    int64_t lo = INT64_MAX, hi = INT64_MIN, av;
    for (int k = 0; k < s->count; k++) {
        const Match *m = &s->matches[k];
        const int64_t a = s->in[0].pts_us[m->reference], b = s->in[1].pts_us[m->candidate];
        int64_t d = av_sat_sub64(b, a);
        if (a == AV_NOPTS_VALUE || b == AV_NOPTS_VALUE ||
            (k && (a <= s->in[0].pts_us[m[-1].reference] || b <= s->in[1].pts_us[m[-1].candidate]))) {
            lo = AV_NOPTS_VALUE;
            break;
        }
        lo = FFMIN(lo, d);
        hi = FFMAX(hi, d);
    }
    av = s->audio.delay == AV_NOPTS_VALUE ? AV_NOPTS_VALUE : framealign_av_us(s->audio.delay, lo, hi, s->count);
    if (av == AV_NOPTS_VALUE)
        av_log(ctx, AV_LOG_INFO, "av_delta_us=unknown\n");
    else
        av_log(ctx, AV_LOG_INFO, "av_delta_us=%"PRId64" video_delay_range_us=%"PRId64",%"PRId64"\n", av, lo, hi);
    s->reported = 1;
}

static int activate_av(AVFilterContext *ctx)
{
    FrameAlignContext *s = ctx->priv;
    int v, a, done = 1;
    int video = ff_outlink_frame_wanted(ctx->outputs[0]) || ff_outlink_frame_wanted(ctx->outputs[1]);
    int audio = ff_outlink_frame_wanted(ctx->outputs[2]) || ff_outlink_frame_wanted(ctx->outputs[3]);
    for (int k = 0; k < 4; k++)
        done &= !!ff_outlink_get_status(ctx->outputs[k]);
    if (done) {
        for (int k = 0; k < 4; k++)
            ff_inlink_set_status(ctx->inputs[k], AVERROR_EOF);
        return 0;
    }
    if (!video && !audio)
        return FFERROR_NOT_READY;
    // Keep requesting both media types. A demuxer can interleave all four.
    v = read_video(ctx);
    if (v < 0)
        return v;
#ifdef FRAMEALIGN_REGIONAL
    s->audio.allow_unlocked = s->regional;
#endif
    a = ff_align_audio_input(ctx, &s->audio);
    if (a < 0)
        return a;
#ifdef FRAMEALIGN_REGIONAL
    if (s->regional && a && !v && s->in[0].eof && s->in[1].eof) {
        v = read_video(ctx);
        if (v < 0)
            return v;
    }
#endif
    if (!v || !a)
        return 0;
    if (!s->reported)
        compare_clocks(ctx);
    if (video) {
        if (s->next == s->emit_count) {
            for (int k = 0; k < 2; k++)
                if (!ff_outlink_get_status(ctx->outputs[k]))
                    ff_outlink_set_status(ctx->outputs[k], AVERROR_EOF, s->next);
        } else {
            int ret = emit_pair(ctx);
            if (ret < 0)
                return ret;
            ff_filter_set_ready(ctx, 100);
        }
    }
    return audio ? ff_align_audio_output(ctx, &s->audio) : 0;
}

static const AVFilterPad av_inputs[] = {
    { .name = "reference_video", .type = AVMEDIA_TYPE_VIDEO },
    { .name = "candidate_video", .type = AVMEDIA_TYPE_VIDEO },
    { .name = "reference_audio", .type = AVMEDIA_TYPE_AUDIO },
    { .name = "candidate_audio", .type = AVMEDIA_TYPE_AUDIO },
};
static const AVFilterPad av_outputs[] = {
    { .name = "reference_video", .type = AVMEDIA_TYPE_VIDEO, .config_props = output_props },
    { .name = "candidate_video", .type = AVMEDIA_TYPE_VIDEO, .config_props = output_props },
    { .name = "reference_audio", .type = AVMEDIA_TYPE_AUDIO, .config_props = ff_align_audio_props },
    { .name = "candidate_audio", .type = AVMEDIA_TYPE_AUDIO, .config_props = ff_align_audio_props },
};

const FFFilter ff_avf_avalign = {
    .p.name = "avalign",
    .p.description = NULL_IF_CONFIG_SMALL("Measure independent video and audio alignment on two bounded inputs."),
    .p.priv_class = &avalign_class,
    .priv_size = sizeof(FrameAlignContext),
    .uninit = uninit,
    FILTER_INPUTS(av_inputs),
    FILTER_OUTPUTS(av_outputs),
    FILTER_QUERY_FUNC2(ff_align_formats),
    .activate = activate_av,
};
#endif
