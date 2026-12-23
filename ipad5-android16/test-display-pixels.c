/* SPDX-License-Identifier: Apache-2.0 */
#include <assert.h>
#include <stdlib.h>
#include "j72t-ui-product/android-stage/graphics/pixels.h"

static void check_buffer(uint32_t width, uint32_t height, uint32_t stride, bool bgra, bool rgbx) {
    uint8_t *p = malloc((size_t)stride * height * 4);
    assert(p);
    for (uint32_t y = 0; y < height; ++y) {
        for (uint32_t x = 0; x < stride; ++x) {
            uint8_t *pixel = p + 4 * ((size_t)y * stride + x);
            pixel[0] = (x < width && !bgra) ? 255 : 0;
            pixel[1] = (x < width) ? 0 : 255;
            pixel[2] = (x < width && bgra) ? 255 : 0;
            pixel[3] = rgbx ? 0 : 255;
        }
    }
    assert(check_pixels(p, width, height, stride, bgra, rgbx));
    assert(!check_pixels(p, width, height, width - 1, bgra, rgbx));
    assert(!check_pixels(p, width, height, stride, !bgra, rgbx));
    if (rgbx) assert(!check_pixels(p, width, height, stride, bgra, false));
    p[4 * ((size_t)(height - 1) * stride + width - 1) + 1] = 1;
    assert(!check_pixels(p, width, height, stride, bgra, rgbx));
    free(p);
}

int main(void) {
    check_buffer(67, 53, 80, false, false);
    check_buffer(67, 53, 80, false, true);
    check_buffer(1536, 2048, 1536, true, false);
    assert(!check_pixels(NULL, 1, 1, 1, true, false));
    puts("Pixel reader accepted padded RGBA/RGBX and panel BGRA. Rejected bad strides, channels, alpha and final pixels.");
}
