// SPDX-License-Identifier: Apache-2.0
#pragma once
#include <stdint.h>

// Pinned ADBE minigbm rounds dumb allocations to 64-pixel tiles.
// Width is the visible width, never the padded stride in pixels.
static inline int adbe_layout_ok(uint32_t width, uint32_t height, uint32_t pitch,
                                 uint32_t pixel_stride, uint32_t plane_size,
                                 uint64_t storage, uint32_t offset, int direct)
{
    uint64_t min_pitch = (((uint64_t)width + 63) & ~63ULL) * 4;
    uint64_t min_height = ((uint64_t)height + 63) & ~63ULL;
    return width && height && !offset && pitch >= min_pitch && !(pitch % 4) &&
           (!direct || pitch == (uint64_t)width * 4) && pixel_stride == pitch / 4 &&
           plane_size >= (uint64_t)pitch * height && storage >= pitch * min_height &&
           storage >= plane_size;
}
