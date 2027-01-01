#include <assert.h>
#include <errno.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/sysmacros.h>

#define DRM_FORMAT_R16 1
#define DRM_FORMAT_YVU420_ANDROID 2
#define DRM_FORMAT_YVU420 3
#define DRM_FORMAT_NV12 4
#define DRM_FORMAT_NV21 5
#define DRM_FORMAT_P010 6
#define DRM_IOCTL_MODE_CREATE_DUMB 101
#define BO_QUIRK_DUMB32BPP 1
#define MESA_LLVMPIPE_TILE_SIZE 64
#define DIV_ROUND_UP(x, y) (((x) + (y) - 1) / (y))
#define ALIGN(x, y) (DIV_ROUND_UP((x), (y)) * (y))
struct driver { int fd; };
struct bo { struct driver *drv; struct { uint32_t height, total_size; } meta;
            union { uint32_t u32; } handle; };
struct drm_mode_create_dumb { uint32_t height, width, bpp, flags, handle, pitch; uint64_t size; };
struct layout { int bytes_per_pixel[1]; };
static int fail_ioctl, fail_stat, error_number, logged, calls, formatted;
static const struct layout *layout_from_format(uint32_t format)
{
    static const struct layout layout = {{4}};
    (void)format; return &layout;
}
static int drmIoctl(int fd, unsigned long request, struct drm_mode_create_dumb *d)
{
    assert(fd == 5 && request == DRM_IOCTL_MODE_CREATE_DUMB);
    assert(d->width == 1536 && d->height == 64 && d->bpp == 32);
    calls++; errno = error_number;
    if (fail_ioctl) return -1;
    d->pitch = 6144; d->handle = 42; d->size = 393216; return 0;
}
static int fake_fstat(int fd, struct stat *s)
{
    assert(fd == 5);
    if (fail_stat) { errno = EBADF; return -1; }
    s->st_rdev = makedev(226, 1); errno = EACCES; return 0;
}
#define fstat fake_fstat
static void drv_loge(const char *fmt, ...)
{
    va_list ap; va_start(ap, fmt); assert(strstr(fmt, "drm_dev=%u:%u"));
    assert(va_arg(ap, int) == 5);
    assert(va_arg(ap, int) == (error_number ? error_number : EIO));
    assert(va_arg(ap, unsigned) == 7);
    assert(va_arg(ap, unsigned) == 1536);
    assert(va_arg(ap, unsigned) == 48);
    assert(va_arg(ap, unsigned) == 1536);
    assert(va_arg(ap, unsigned) == 64);
    assert(va_arg(ap, unsigned) == 32);
    assert(va_arg(ap, int) == !fail_stat);
    assert(va_arg(ap, unsigned) == (fail_stat ? 0u : 226u));
    assert(va_arg(ap, unsigned) == (fail_stat ? 0u : 1u));
    va_end(ap); logged++; errno = ENOSPC;
}
static void drv_bo_from_format(struct bo *bo, uint32_t pitch, int planes, uint32_t height, uint32_t format)
{
    assert(bo && pitch == 6144 && planes == 1 && height == 48 && format == 7); formatted++;
}
#include "dumb-create.inc"
int main(void)
{
    struct driver d = {5}; struct bo bo = { .drv = &d, .meta = {48, 0} };
    fail_ioctl = 1; error_number = ENOMEM;
    assert(drv_dumb_bo_create_ex(&bo, 1536, 48, 7, 0, 0) == -ENOMEM);
    fail_stat = 1;
    assert(drv_dumb_bo_create_ex(&bo, 1536, 48, 7, 0, 0) == -ENOMEM);
    error_number = 0;
    assert(drv_dumb_bo_create_ex(&bo, 1536, 48, 7, 0, 0) == -EIO);
    fail_ioctl = 0;
    assert(drv_dumb_bo_create_ex(&bo, 1536, 48, 7, 0, 0) == 0);
    assert(calls == 4 && logged == 3 && formatted == 1 && bo.handle.u32 == 42 && bo.meta.total_size == 393216);
    puts("PASS local display allocation errors retain ioctl errno and report device and geometry");
}
