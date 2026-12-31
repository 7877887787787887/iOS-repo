// SPDX-License-Identifier: Apache-2.0
// Run the actual ADBE backend. Only the kernel allocation ioctls are simulated.
#define main test_formats
#include "adbe_allocator_test.c"
#undef main
#include "adbe-layout.h"
#include <assert.h>

static unsigned int live, next_id, extra;
static uint32_t width, height;

int drmIoctl(int fd, unsigned long request, void *arg)
{
    assert(fd == -1);
    if (request == DRM_IOCTL_MODE_CREATE_DUMB) {
        struct drm_mode_create_dumb *d = arg;
        assert(!live && d->bpp == 32);
        assert(d->width == ((width + 63u) & ~63u));
        assert(d->height == ((height + 63u) & ~63u));
        d->pitch = d->width * 4 + extra;
        d->size = (uint64_t)d->pitch * d->height;
        d->handle = live = ++next_id;
        return 0;
    }
    if (request == DRM_IOCTL_MODE_DESTROY_DUMB) {
        struct drm_mode_destroy_dumb *d = arg;
        assert(live && live == d->handle);
        live = 0;
        return 0;
    }
    fprintf(stderr, "Unexpected DRM request %#lx\n", request);
    abort();
}

static void check(struct driver *drv, uint32_t w, uint32_t h, int direct)
{
    width = w;
    height = h;
    uint32_t format = direct ? DRM_FORMAT_ARGB8888 : DRM_FORMAT_ABGR8888;
    uint32_t resolved;
    uint64_t flags;
    drv_resolve_format_and_use_flags(drv, format, BO_USE_TEXTURE | BO_USE_RENDERING |
                                      BO_USE_SCANOUT, &resolved, &flags);
    assert(resolved == format && !!(flags & BO_USE_SCANOUT) == direct);
    assert(drv_get_combination(drv, resolved, flags));
    struct bo *bo = drv_bo_create(drv, w, h, resolved, flags);
    assert(bo && live && drv_bo_get_num_planes(bo) == 1);
    assert(drv_bo_get_width(bo) == w && drv_bo_get_height(bo) == h);
    assert(drv_bo_get_format(bo) == format);
    uint32_t pitch = drv_bo_get_plane_stride(bo, 0);
    uint32_t size = drv_bo_get_plane_size(bo, 0);
    uint64_t storage = drv_bo_get_total_size(bo);
    assert(adbe_layout_ok(w, h, pitch, pitch / 4, size, storage,
                          drv_bo_get_plane_offset(bo, 0), direct));
    assert(!adbe_layout_ok(w,h,pitch,pitch/4,pitch*h-1,storage,0,direct));
    assert(!adbe_layout_ok(w,h,pitch,pitch/4,size,storage-1,0,direct));
    assert(!adbe_layout_ok(w,h,pitch,pitch/4+1,size,storage,0,direct));
    assert(!adbe_layout_ok(w,h,pitch,pitch/4,size,storage,1,direct));
    if (w == 1233) printf("RGBA %ux%u stride %u plane %u storage %llu\n",
                           w, h, pitch, size, (unsigned long long)storage);
    drv_bo_destroy(bo);
    assert(!live);
}

int main(void)
{
    assert(!test_formats());
    struct driver *drv = drv_create(-1);
    assert(drv);
    check(drv, 1536, 2048, 1);
    for (extra = 0; extra <= 256; extra += 256) {
        check(drv, 1536, 48, 0);
        check(drv, 128, 128, 0);
        for (uint32_t w = 1216; w <= 1281; ++w) {
            check(drv, w, 48, 0);
            check(drv, w, 128, 0);
        }
    }
    assert(!adbe_layout_ok(1536,2048,6400,1600,13107200,13107200,0,1));
    assert(!adbe_layout_ok(1233,48,4932,1233,236736,315648,0,0));
    assert(!adbe_layout_ok(UINT32_MAX,128,512,128,65536,65536,0,0));
    drv_destroy(drv);
    printf("PASS %u simulated ADBE buffer lifetimes\n", next_id);
}
