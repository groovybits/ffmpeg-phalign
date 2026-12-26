/* SPDX-License-Identifier: LGPL-2.1-or-later */
/* A libavfilter consumer with no direct dependency on the matcher or the CLI.
 * Drain the candidate first, then the reference. */
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <libavfilter/avfilter.h>
#include <libavfilter/buffersink.h>
#include <libavutil/dict.h>
#include <libavutil/frame.h>

#ifdef NDEBUG
#error "Tests require assertions"
#endif

static long value(const AVFrame *frame, const char *key)
{
    const AVDictionaryEntry *entry = av_dict_get(frame->metadata, key, NULL, 0);
    char *end;
    long result;

    assert(entry);
    result = strtol(entry->value, &end, 10);
    assert(!*end);
    return result;
}

static void consume(int cancel)
{
    const char *graph =
        "testsrc2=s=128x96:r=4:d=3,split[a][src];"
        "[src]select='not(eq(n,5))',setpts=N[b];"
        "[a][b]framealign[x][y];[x]buffersink@ref;[y]buffersink@cand";
    const char *names[] = { "buffersink@cand", "buffersink@ref" };
    AVFilterGraph *g = avfilter_graph_alloc();
    AVFrame *frame = av_frame_alloc();

    assert(frame && g && avfilter_get_by_name("framealign"));
    assert(avfilter_graph_parse_ptr(g, graph, NULL, NULL, NULL) == 0);
    assert(avfilter_graph_config(g, NULL) == 0);
    for (int k = 0; k < 2; k++) {
        AVFilterContext *sink = avfilter_graph_get_filter(g, names[k]);
        assert(sink);
        for (int i = 0; i < 11; i++) {
            int ref = i + (i >= 5);
            assert(av_buffersink_get_frame(sink, frame) == 0);
            assert(frame->pts == i && frame->duration == 1);
            assert(value(frame, "lavfi.framealign.reference") == ref);
            assert(value(frame, "lavfi.framealign.candidate") == i);
            assert(value(frame, "lavfi.framealign.reference_us") == ref * 250000);
            assert(value(frame, "lavfi.framealign.candidate_us") == i * 250000);
            if (cancel) {
                /* Release a graph with the other output still unrequested. */
                avfilter_graph_free(&g);
                assert(value(frame, "lavfi.framealign.reference") == ref);
                av_frame_free(&frame);
                return;
            }
            av_frame_unref(frame);
        }
        assert(av_buffersink_get_frame(sink, frame) == AVERROR_EOF);
    }
    av_frame_free(&frame);
    avfilter_graph_free(&g);
}

int main(void)
{
    consume(1);
    consume(0);
    puts("Early graph teardown and independent delivery of 11 pairs passed");
    return 0;
}
