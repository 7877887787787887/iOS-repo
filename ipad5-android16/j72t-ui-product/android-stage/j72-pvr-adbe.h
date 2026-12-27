// SPDX-License-Identifier: Apache-2.0
// For the Orchard ADBE backend in Android minigbm.
#include "j72-pvr-fd.h"
#include <sys/mman.h>

#ifdef J72_PVR_OPAQUE_SCANOUT
static int j72_opaque_scanout(uint32_t fmt, uint64_t usage)
{
    return fmt == DRM_FORMAT_XRGB8888 && (usage & BO_USE_SCANOUT) &&
           (usage & BO_USE_RENDERING) && !(usage & ~(BO_USE_RENDER_MASK | BO_USE_SCANOUT));
}
#endif

static int j72_create(struct bo *bo, uint32_t w, uint32_t h, uint32_t fmt, uint64_t usage)
{
    if (usage & BO_USE_PROTECTED)
        return -EINVAL;
#ifdef J72_PVR_OPAQUE_SCANOUT
    if (!j72_opaque_scanout(fmt, usage)) {
        if (!(usage & BO_USE_RENDERING) || (usage & BO_USE_SCANOUT) ||
            (fmt != DRM_FORMAT_ABGR8888 && fmt != DRM_FORMAT_XBGR8888))
            return drv_dumb_bo_create(bo, w, h, fmt, usage);
        if (usage & ~BO_USE_RENDER_MASK)
            return -EINVAL;
    }
    if (!w || !h || w > 8192 || h > 8192 || bo->meta.num_planes != 1)
        return -EINVAL;

#else
    if (!(usage & BO_USE_RENDERING) || (usage & BO_USE_SCANOUT) ||
        (fmt != DRM_FORMAT_ABGR8888 && fmt != DRM_FORMAT_XBGR8888))
        return drv_dumb_bo_create(bo, w, h, fmt, usage);
    if (!w || !h || w > 8192 || h > 8192 || bo->meta.num_planes != 1 ||
        (usage & ~BO_USE_RENDER_MASK))
        return -EINVAL;
#endif

    // Align the row to 64 bytes and leave room for PowerVR transfer padding.
    uint32_t stride = (w * 4 + 63) & ~63u;
    uint32_t bytes = (stride * h + 16384u) & ~16383u;
    int fd = new_pvr_fd(bytes);
    if (fd < 0)
        return -ENODEV;
    struct drv_import_fd_data data = { .fds = {fd}, .strides = {stride},
        .width = w, .height = h, .format = fmt, .use_flags = usage,
        .format_modifier = DRM_FORMAT_MOD_LINEAR };
    int ret = drv_prime_bo_import(bo, &data);
    close(fd);
    if (ret)
        return ret;
    bo->meta.strides[0] = stride;
    bo->meta.sizes[0] = bytes;
    bo->meta.total_size = bytes;
    bo->meta.format_modifier = DRM_FORMAT_MOD_LINEAR;
    return 0;
}

static void *j72_map(struct bo *bo, struct vma *vma, uint32_t flags)
{
    if ((bo->meta.use_flags & BO_USE_PROTECTED) || bo->meta.num_planes != 1 ||
        bo->meta.offsets[0] || !bo->meta.total_size)
        return MAP_FAILED;
#ifdef J72_PVR_OPAQUE_SCANOUT
    if ((bo->meta.use_flags & BO_USE_SCANOUT) &&
        !j72_opaque_scanout(bo->meta.format, bo->meta.use_flags))
#else
    if (bo->meta.use_flags & BO_USE_SCANOUT)
#endif
        return drv_dumb_bo_map(bo, vma, flags);
    int fd = drv_bo_get_plane_fd(bo, 0);
    if (fd < 0)
        return MAP_FAILED;
    vma->length = bo->meta.total_size;
    void *addr = mmap(NULL, vma->length, drv_get_prot(flags), MAP_SHARED, fd, 0);
    close(fd);
    return addr;
}
