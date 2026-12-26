/* SPDX-License-Identifier: LGPL-2.1-or-later */
/* Standalone libavfilter test. Run in a separate process because av_max_alloc
 * changes the per-allocation ceiling for all of libavutil. */
#include <assert.h>
#include <errno.h>
#include <limits.h>
#include <stdio.h>
#include <string.h>
#include <libavfilter/avfilter.h>
#include <libavfilter/buffersink.h>
#include <libavfilter/buffersrc.h>
#include <libavutil/buffer.h>
#include <libavutil/dict.h>
#include <libavutil/frame.h>
#include <libavutil/mem.h>

#ifdef NDEBUG
#error "Tests require assertions"
#endif

#define INPUT "video_size=128x96:pix_fmt=yuv420p:time_base=1/25:frame_rate=25/1"
enum { FRAMES = 48 };
enum Test { STALL, CANCEL, NO_MEMORY };

static AVFrame *picture(int i)
{
    AVFrame *f = av_frame_alloc();

    assert(f);
    f->width = 128;
    f->height = 96;
    f->format = AV_PIX_FMT_YUV420P;
    f->pts = i;
    f->duration = 1;
    assert(av_frame_get_buffer(f, 32) == 0);
    for (int y = 0; y < f->height; y++) {
        for (int x = 0; x < f->width; x++) {
            int u = x + i * 3, v = y + i * 2;
            f->data[0][y * f->linesize[0] + x] =
                32 + ((u / 17 + v / 19) % 2) * 91 + (3 * u + 2 * v + u * v / 117) % 73;
        }
    }
    for (int p = 1; p < 3; p++)
        for (int y = 0; y < f->height / 2; y++)
            memset(f->data[p] + y * f->linesize[p], 128, f->width / 2);
    return f;
}

static void exercise(int side, enum Test test)
{
    const char *expr = "buffer@a=" INPUT "[a];buffer@b=" INPUT "[b];"
                       "[a][b]framealign[x][y];[x]buffersink@x;[y]buffersink@y";
    AVFilterGraph *graph = avfilter_graph_alloc();
    AVFilterContext *src[2], *sink[2];
    AVFrame *out = av_frame_alloc();
    AVBufferRef *held[FRAMES];
    int ret;

    assert(graph && out);
    assert(avfilter_graph_parse_ptr(graph, expr, NULL, NULL, NULL) == 0);
    assert(avfilter_graph_config(graph, NULL) == 0);
    src[0] = avfilter_graph_get_filter(graph, "buffer@a");
    src[1] = avfilter_graph_get_filter(graph, "buffer@b");
    sink[0] = avfilter_graph_get_filter(graph, "buffersink@x");
    sink[1] = avfilter_graph_get_filter(graph, "buffersink@y");
    assert(src[0] && src[1] && sink[0] && sink[1]);

    /* Queue all of one side, then request output while the other side stalls. */
    for (int i = 0; i < FRAMES; i++) {
        AVFrame *f = picture(i);
        held[i] = av_buffer_ref(f->buf[0]);
        assert(held[i]);
        assert(av_buffersrc_add_frame(src[side], f) == 0);
        av_frame_free(&f);
    }
    assert(av_buffersrc_close(src[side], FRAMES, 0) == 0);
    if (test == NO_MEMORY)
        av_max_alloc(1024 * 1024); /* The first 6 MiB feature array cannot fit. */
    ret = av_buffersink_get_frame(sink[side], out);
    av_max_alloc(INT_MAX);
    if (test == NO_MEMORY) {
        assert(ret == AVERROR(ENOMEM));
        goto done;
    }
    assert(ret == AVERROR(EAGAIN));
    if (test == CANCEL)
        goto done;

    /* An outstanding input request must resume on fresh data. No pairs before EOF. */
    for (int i = 0; i < FRAMES; i++) {
        AVFrame *f = picture(i);
        assert(av_buffersrc_add_frame(src[1 - side], f) == 0);
        av_frame_free(&f);
        assert(av_buffersink_get_frame(sink[i % 2], out) == AVERROR(EAGAIN));
    }
    assert(av_buffersrc_close(src[1 - side], FRAMES, 0) == 0);
    for (int k = 0; k < 2; k++) {
        AVFilterContext *s = sink[k ^ side];
        for (int i = 0; i < FRAMES; i++) {
            assert(av_buffersink_get_frame(s, out) == 0);
            assert(out->pts == i && out->duration == 1);
            if (!k)
                assert(out->buf[0]->data == held[i]->data);
            av_frame_unref(out);
        }
        assert(av_buffersink_get_frame(s, out) == AVERROR_EOF);
    }

done:
    avfilter_graph_free(&graph);
    av_frame_free(&out);
    for (int i = 0; i < FRAMES; i++) {
        assert(av_buffer_get_ref_count(held[i]) == 1);
        av_buffer_unref(&held[i]);
    }
}

int main(void)
{
    for (int side = 0; side < 2; side++) {
        exercise(side, STALL);
        exercise(side, CANCEL);
        exercise(side, NO_MEMORY);
    }
    puts("Both input orders passed queueing, EAGAIN, EOF, interrupted collection,"
         " allocation failure and source-buffer release");
    return 0;
}
