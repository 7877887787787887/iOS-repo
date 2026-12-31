// SPDX-License-Identifier: Apache-2.0
#pragma once
#include "adbe-layout.h"

// Private CPU-mapped test buffers only. The sender writes a canary in
// every padding word. The importer must invert only the visible pixels.
static inline int adbe_pattern(uint32_t *data, uint32_t width, uint32_t height,
                               uint32_t stride, uint32_t plane_size, unsigned phase)
{
    if (!data || !width || !height || stride < width || phase > 2 ||
        (uint64_t)stride * height > plane_size / 4)
        return 0;
    for (uint32_t y = 0; y < height; ++y) {
        uint32_t *row = data + y * stride;
        for (uint32_t x = 0; x < stride; ++x) {
            uint32_t initial = (y * width + x) ^ 0xff123456u;
            if (x >= width) {
                uint32_t guard = 0x51ab0000u ^ (y * stride + x);
                if (!phase) row[x] = guard;
                else if (row[x] != guard) return 0;
            } else if (!phase) {
                row[x] = initial;
            } else {
                if (row[x] != (phase == 1 ? initial : ~initial)) return 0;
                if (phase == 1) row[x] = ~initial;
            }
        }
    }
    return 1;
}
