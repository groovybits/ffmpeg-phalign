/* SPDX-License-Identifier: LGPL-2.1-or-later */
/* Negative linkage fixtures for a dedicated test build. */
#include <framealign/framealign.h>

uint32_t framealign_abi_version(void)
{
    return 2U << 16;
}

#ifndef OMIT_BATCH
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <libavfilter/avfilter.h>
#include <libavutil/error.h>

#ifdef NDEBUG
#error "Tests require assertions"
#endif

int32_t framealign_batch_v1(const uint8_t *a, size_t na, const uint8_t *b, size_t nb,
                           const int64_t *apos, const int64_t *bpos, uint32_t flags,
                           FrameAlignPair *out, size_t capacity)
{
    abort(); /* The runtime ABI check must reject this dependency before use. */
}

int main(void)
{
    AVFilterGraph *graph = avfilter_graph_alloc();
    AVFilterContext *ctx = NULL;
    const AVFilter *filter = avfilter_get_by_name("framealign");

    assert(filter && graph);
    assert(avfilter_graph_create_filter(&ctx, filter, "check", NULL, NULL, graph)
           == AVERROR_EXTERNAL);
    avfilter_graph_free(&graph);
    puts("Runtime ABI 2 correctly rejected");
    return 0;
}
#endif
