// Copyright (c) 2026 Christi Kennedy
// SPDX-License-Identifier: LGPL-2.1-or-later
#ifndef AVFILTER_AUDIOALIGN_H
#define AVFILTER_AUDIOALIGN_H
#include "avfilter.h"
#include "filters.h"

typedef struct AudioHit {
    int32_t lag;
    uint32_t overlap;
    double correlation, rms_difference, gain_db;
} AudioHit;

typedef struct AudioState {
    float *pcm[2];
    int n[2], eof[2], next, prepared, allow_unlocked;
    int64_t start[2], delay;
    AudioHit hit;
} AudioState;

int ff_align_audio_props(AVFilterLink *);
int ff_align_formats(const AVFilterContext *, AVFilterFormatsConfig **, AVFilterFormatsConfig **);
int ff_align_audio_input(AVFilterContext *, AudioState *);
int ff_align_audio_output(AVFilterContext *, AudioState *);
void ff_align_audio_free(AudioState *);
int64_t framealign_av_us(int64_t, int64_t, int64_t, size_t);
#endif
