/* SPDX-License-Identifier: Apache-2.0 */
#pragma once

#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>

/* Check only active pixels. The kernel may leave padding at the end of each row. */
static bool check_pixels(const uint8_t *base, uint32_t width, uint32_t height, uint32_t stride,
                         bool bgra, bool opaque_x) {
    if (!base || !width || !height || stride < width || stride > SIZE_MAX / 4 / height)
        return false;
    const uint8_t red = bgra ? 2 : 0;
    const uint8_t blue = 2 - red;
    for (uint32_t y = 0; y < height; ++y) {
        const uint8_t *row = base + (size_t)y * stride * 4;
        for (uint32_t x = 0; x < width; ++x) {
            const uint8_t *p = row + (size_t)x * 4;
            if (p[red] != 255 || p[1] != 0 || p[blue] != 0 || (!opaque_x && p[3] != 255)) {
                fprintf(stderr, "Unexpected pixel at (%u,%u) [%u %u %u %u]\n",
                        x, y, p[0], p[1], p[2], p[3]);
                return false;
            }
        }
    }
    return true;
}
