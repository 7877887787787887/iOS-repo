/* Experimental single-plane Mapper 5 bridge. The caller supplies a mapper
 * obtained through Android's declared-HAL discovery, and owns the original
 * native handle throughout. Callbacks use zero for success, and metadata
 * returns the byte count or a negative error, matching the stable-C API.
 */
#ifndef J72_PVR_MAPPER5_ADAPTER_H
#define J72_PVR_MAPPER5_ADAPTER_H
#include "pvr-mapper5-layout.h"

struct j72_m5_ops {
    void *context;
    int (*import_buffer)(void *context, const void *original, void **imported);
    int (*get_metadata)(void *context, const void *imported, int64_t type,
                        void *destination, size_t capacity);
    int (*free_buffer)(void *context, const void *imported);
};

static bool j72_m5_query(const struct j72_m5_ops *ops, const void *original,
                         uint32_t fourcc, uint32_t width, uint32_t height,
                         uint64_t pitch, struct j72_m5_layout *out)
{
    if (!ops || !ops->import_buffer || !ops->get_metadata || !ops->free_buffer ||
        !original || !out) return false;

    void *imported = NULL;
    if (ops->import_buffer(ops->context, original, &imported) != 0) return false;
    if (!imported) return false;

    uint8_t format[1024], modifier[1024], planes[1024];
    int f = ops->get_metadata(ops->context, imported, 7, format, sizeof format);
    int m = ops->get_metadata(ops->context, imported, 8, modifier, sizeof modifier);
    int p = ops->get_metadata(ops->context, imported, 15, planes, sizeof planes);
    struct j72_m5_layout layout;
    bool valid = f > 0 && (size_t)f <= sizeof format &&
                 m > 0 && (size_t)m <= sizeof modifier &&
                 p > 0 && (size_t)p <= sizeof planes &&
                 j72_m5_decode(format, (size_t)f, modifier, (size_t)m,
                               planes, (size_t)p, fourcc, width, height, pitch, &layout);
    if (ops->free_buffer(ops->context, imported) != 0) valid = false;
    if (valid) *out = layout;
    return valid;
}
#endif
