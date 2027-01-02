/* SPDX-License-Identifier: LGPL-2.1-or-later */
#include <errno.h>
#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "libavfilter/avfilter.h"
#include "libavfilter/buffersink.h"
#include "libavutil/dict.h"
#include "libavutil/error.h"
#include "libavutil/frame.h"

#define PICTURES 48
#define SOURCE_ARGS "size=320x180:rate=8:duration=6"

static const char *const side[] = { "reference", "candidate" };
static const char *const keys[] = {
    "lavfi.phalign.pair", "lavfi.phalign.reference", "lavfi.phalign.candidate",
    "lavfi.phalign.reference_pts", "lavfi.phalign.candidate_pts",
};

static int add(AVFilterGraph *graph, AVFilterContext **ctx, const char *filter,
               const char *name, const char *args)
{
    const AVFilter *type = avfilter_get_by_name(filter);

    if (!type) {
        fprintf(stderr, "missing filter: %s\n", filter);
        return AVERROR_FILTER_NOT_FOUND;
    }
    return avfilter_graph_create_filter(ctx, type, name, args, NULL, graph);
}

static int pull(AVFilterContext *sink, AVFrame *frame, int flags, int paired,
                int *count, int *budget)
{
    int ret;

    if (*budget == 0) {
        fprintf(stderr, "%s: pull budget exhausted after %d pictures\n",
                sink->name, *count);
        return AVERROR(ETIMEDOUT);
    }
    --*budget;
    ret = av_buffersink_get_frame_flags(sink, frame, flags);
    if (ret < 0)
        return ret;

    if (*count >= PICTURES || frame->pts != *count) {
        fprintf(stderr, "%s: expected picture %d, got PTS %"PRId64"\n",
                sink->name, *count, frame->pts);
        ret = AVERROR_INVALIDDATA;
    }
    for (size_t i = 0; ret >= 0 && paired && i < sizeof(keys) / sizeof(*keys); i++) {
        const AVDictionaryEntry *entry = av_dict_get(frame->metadata, keys[i], NULL, 0);
        char expected[16];

        snprintf(expected, sizeof(expected), "%d", *count);
        if (!entry || strcmp(entry->value, expected)) {
            fprintf(stderr, "%s: picture %d, %s=%s\n", sink->name, *count,
                    keys[i], entry ? entry->value : "(missing)");
            ret = AVERROR_INVALIDDATA;
        }
    }
    av_frame_unref(frame);
    if (ret >= 0)
        ++*count;
    return ret;
}

static int run(AVFrame *frame, int active, int budget, unsigned limit, int balanced)
{
    AVFilterGraph *graph = avfilter_graph_alloc();
    AVFilterContext *source, *align = NULL, *sink[2];
    int count[2] = { 0 }, eof[2] = { 0 }, ret = AVERROR(ENOMEM);
    int paired = active >= 0;
    int passive = 1 - active;

    if (!graph)
        return ret;
    graph->nb_threads = 1;
    if (limit && (ret = avfilter_graph_set_max_buffered_frames(graph, AVMEDIA_TYPE_VIDEO, limit)) < 0)
        goto done;
    if (paired && (ret = add(graph, &align, "phalign", "align", "log=0")) < 0)
        goto done;
    for (int i = 0; i < 1 + paired; i++) {
        ret = add(graph, &source, "testsrc2", i ? "src1" : "src0", SOURCE_ARGS);
        if (ret < 0)
            goto done;
        ret = add(graph, &sink[i], "buffersink", side[i], NULL);
        if (ret < 0)
            goto done;
        if (paired && (ret = avfilter_link(source, 0, align, i)) < 0)
            goto done;
        ret = avfilter_link(paired ? align : source, i, sink[i], 0);
        if (ret < 0)
            goto done;
    }
    if ((ret = avfilter_graph_config(graph, NULL)) < 0)
        goto done;
    if (!paired) {
        puts("source control: testsrc2 -> buffersink");
        do {
            ret = pull(sink[0], frame, 0, 0, &count[0], &budget);
        } while (ret >= 0);
        printf("source control: pictures=%d terminal=%s\n", count[0], av_err2str(ret));
        if (ret == AVERROR_EOF)
            ret = count[0] == PICTURES ? 0 : AVERROR_INVALIDDATA;
        goto done;
    }

    puts("paired graph: two testsrc2 inputs -> phalign -> two buffersinks");
    printf("graph link limit=%u, balanced=%d\n", limit, balanced);
    if (balanced)
        goto both;
    printf("solo: reading=%s open_unread=%s\n", side[active], side[passive]);
    do {
        ret = pull(sink[active], frame, 0, 1, &count[active], &budget);
    } while (ret >= 0);

    if (limit) {
        // FFmpeg's graph limit aborts on overflow. It is not resumable.
        printf("limited: %d delivered before %s\n", count[active], av_err2str(ret));
        ret = ret == AVERROR(ENOMEM) && count[active] > 0 &&
              (unsigned)count[active] <= limit ? 0 : AVERROR_INVALIDDATA;
        goto done;
    }
    if (ret == AVERROR(EAGAIN))
        printf("solo: first_stall=EAGAIN pull=%d\n", count[active] + 1);
    else if (ret == AVERROR_EOF)
        printf("solo: first_stall=none terminal=EOF pull=%d\n", count[active] + 1);
    else {
        printf("solo: first_stall=unmeasured pull=%d terminal=%s\n",
               count[active] + 1, av_err2str(ret));
        goto done;
    }
    eof[active] = ret == AVERROR_EOF;

    /* No dequeues on this output until here, and NO_REQUEST only drains
     * pictures already buffered. This measures its high-water mark in solo. */
    do {
        ret = pull(sink[passive], frame, AV_BUFFERSINK_FLAG_NO_REQUEST, 1,
                   &count[passive], &budget);
    } while (ret >= 0);
    if (ret != AVERROR(EAGAIN) && ret != AVERROR_EOF)
        goto done;
    eof[passive] = ret == AVERROR_EOF;
    printf("solo: delivered=%d unread_max_queued=%d queue_end=%s\n",
           count[active], count[passive], eof[passive] ? "EOF" : "EAGAIN");

both:
    puts("requesting both outputs until EOF");
    while (!eof[0] || !eof[1]) {
        for (int i = 0; i < 2; i++) {
            if (eof[i])
                continue;
            ret = pull(sink[i], frame, 0, 1, &count[i], &budget);
            if (ret == AVERROR_EOF)
                eof[i] = 1;
            else if (ret < 0 && ret != AVERROR(EAGAIN))
                goto done;
        }
    }
    printf("recovery: reference=%d candidate=%d ordered pictures, both EOF\n",
           count[0], count[1]);
    ret = count[0] == PICTURES && count[1] == PICTURES ? 0 : AVERROR_INVALIDDATA;
done:
    avfilter_graph_free(&graph);
    return ret;
}

int main(int argc, char **argv)
{
    AVFrame *frame;
    char *end;
    long budget;
    int active, ret;

    if (argc != 3 || (strcmp(argv[1], side[0]) && strcmp(argv[1], side[1])))
        return 2;
    budget = strtol(argv[2], &end, 10);
    if (*end || budget < 1 || budget > 10000)
        return 2;
    active = !strcmp(argv[1], side[1]);

    setvbuf(stdout, NULL, _IOLBF, 0);
    frame = av_frame_alloc();
    if (!frame)
        return 1;
    ret = run(frame, -1, budget, 0, 0);
    if (ret >= 0)
        ret = run(frame, active, budget, 0, 0);
    if (ret >= 0)
        ret = run(frame, active, budget, 12, 1);
    if (ret >= 0)
        ret = run(frame, active, budget, 12, 0);
    if (ret < 0)
        fprintf(stderr, "%s probe: %s\n", side[active], av_err2str(ret));
    av_frame_free(&frame);
    return ret < 0;
}
