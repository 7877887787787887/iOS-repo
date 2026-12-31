/* Android Mapper 5 standard metadata decoder for the experimental PVR path.
 * Only the single-plane, linear 32-bit RGB layouts supported by the PVR
 * experiment are accepted. No allocator-specific native handle is decoded.
 */
#ifndef J72_PVR_MAPPER5_LAYOUT_H
#define J72_PVR_MAPPER5_LAYOUT_H
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <string.h>

struct j72_m5_bytes { const uint8_t *data; size_t size, pos; };
struct j72_m5_layout { uint32_t fourcc; uint64_t stride, size; };

static bool j72_m5_u64(struct j72_m5_bytes *b, uint64_t *out)
{
    if (!b->data || b->pos > b->size || b->size - b->pos < 8) return false;
    uint64_t v = 0;
    for (unsigned i = 0; i < 8; ++i) v |= (uint64_t)b->data[b->pos + i] << (8 * i);
    b->pos += 8;
    *out = v;
    return true;
}

static bool j72_m5_string(struct j72_m5_bytes *b, const char *expected)
{
    uint64_t n;
    size_t len = strlen(expected);
    if (!j72_m5_u64(b, &n) || n != len || b->pos > b->size ||
        len > b->size - b->pos || memcmp(b->data + b->pos, expected, len)) return false;
    b->pos += len;
    return true;
}

static bool j72_m5_header(struct j72_m5_bytes *b, uint64_t type)
{
    uint64_t actual;
    return j72_m5_string(b, "android.hardware.graphics.common.StandardMetadataType") &&
           j72_m5_u64(b, &actual) && actual == type;
}

static bool j72_m5_decode(const uint8_t *fourcc_data, size_t fourcc_size,
                          const uint8_t *modifier_data, size_t modifier_size,
                          const uint8_t *plane_data, size_t plane_size,
                          uint32_t expected_fourcc, uint32_t width, uint32_t height,
                          uint64_t expected_pitch, struct j72_m5_layout *out)
{
    struct j72_m5_bytes f = { fourcc_data, fourcc_size, 0 };
    struct j72_m5_bytes m = { modifier_data, modifier_size, 0 };
    struct j72_m5_bytes p = { plane_data, plane_size, 0 };
    uint64_t v, planes, components, offset, bits, stride, w, h, size, hs, vs;
    /* DRM_FORMAT_ABGR8888, XBGR8888, ARGB8888. */
    if (!out || !width || !height ||
        (expected_fourcc != UINT32_C(0x34324241) &&
         expected_fourcc != UINT32_C(0x34324258) &&
         expected_fourcc != UINT32_C(0x34325241)) ||
        !j72_m5_header(&f, 7) || f.size - f.pos != 4)
        return false;
    uint32_t format = (uint32_t)f.data[f.pos] | ((uint32_t)f.data[f.pos+1] << 8) |
                      ((uint32_t)f.data[f.pos+2] << 16) | ((uint32_t)f.data[f.pos+3] << 24);
    if (format != expected_fourcc || !j72_m5_header(&m, 8) || !j72_m5_u64(&m, &v) ||
        v != 0 || m.pos != m.size || !j72_m5_header(&p, 15) ||
        !j72_m5_u64(&p, &planes) || planes != 1 ||
        !j72_m5_u64(&p, &components) || components < 1 || components > 4) return false;
    for (uint64_t i = 0; i < components; ++i) {
        if (!j72_m5_string(&p, "android.hardware.graphics.common.PlaneLayoutComponentType") ||
            !j72_m5_u64(&p, &v) || !j72_m5_u64(&p, &v) || !j72_m5_u64(&p, &v)) return false;
    }
    if (!j72_m5_u64(&p, &offset) || !j72_m5_u64(&p, &bits) ||
        !j72_m5_u64(&p, &stride) || !j72_m5_u64(&p, &w) || !j72_m5_u64(&p, &h) ||
        !j72_m5_u64(&p, &size) || !j72_m5_u64(&p, &hs) || !j72_m5_u64(&p, &vs) ||
        p.pos != p.size || offset != 0 || bits != 32 || stride != expected_pitch ||
        stride < (uint64_t)width * 4 || w != width || h != height || hs != 1 || vs != 1 ||
        stride > UINT64_MAX / height || size < stride * height) return false;
    *out = (struct j72_m5_layout){ format, stride, size };
    return true;
}
#endif
