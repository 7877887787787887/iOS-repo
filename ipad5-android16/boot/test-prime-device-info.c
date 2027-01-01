#include <assert.h>
#include <errno.h>
#include <stdarg.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/sysmacros.h>

struct driver { int fd; };
struct bo { struct driver *drv; struct { size_t num_planes; uint32_t tiling; } meta;
            union { uint32_t u32; } handle; };
struct drv_import_fd_data { int fds[4]; uint32_t width, height, format, tiling; };
struct drm_prime_handle { uint32_t handle, flags; int32_t fd; };
#define DRM_IOCTL_PRIME_FD_TO_HANDLE 99
static int calls, closes, stat_fails, logged, ioctl_errno;
static int drmIoctl(int fd, unsigned long request, struct drm_prime_handle *handle)
{
    assert(fd == 5 && request == DRM_IOCTL_PRIME_FD_TO_HANDLE && handle->fd == 10);
    calls++; errno = ioctl_errno; return -1;
}
static int drv_gem_close(struct driver *driver, uint32_t handle)
{
    (void)driver; (void)handle; closes++; errno = ENOTTY; return 0;
}
static int fake_fstat(int fd, struct stat *s)
{
    assert(fd == 5 || fd == 10);
    if (stat_fails) { errno = EBADF; return -1; }
    if (fd == 5) s->st_rdev = makedev(226, 128);
    else { s->st_mode = 0100600; s->st_size = 4096; }
    errno = EACCES; return 0;
}
#define fstat fake_fstat
static void drv_loge(const char *fmt, ...)
{
    va_list ap; va_start(ap, fmt);
    assert(strstr(fmt, "drm_dev=%u:%u"));
    assert(va_arg(ap, unsigned) == 10);
    assert(va_arg(ap, int) == (ioctl_errno ? ioctl_errno : EIO));
    assert(va_arg(ap, size_t) == 0);
    assert(va_arg(ap, unsigned) == 1);
    assert(va_arg(ap, unsigned) == 1536);
    assert(va_arg(ap, unsigned) == 48);
    assert(va_arg(ap, int) == !stat_fails);
    assert(va_arg(ap, unsigned) == (stat_fails ? 0u : 226u));
    assert(va_arg(ap, unsigned) == (stat_fails ? 0u : 128u));
    assert(va_arg(ap, int) == !stat_fails);
    assert(va_arg(ap, unsigned) == (stat_fails ? 0u : 0100600u));
    assert(va_arg(ap, long long) == (stat_fails ? 0ll : 4096ll));
    va_end(ap); logged++; errno = ENOSPC;
}
#include "prime-import.inc"
int main(void)
{
    struct driver driver = {5};
    struct bo bo = { .drv = &driver, .meta = {1, 0} };
    struct drv_import_fd_data input = { .fds = {10}, .width = 1536, .height = 48, .format = 1 };
    ioctl_errno = ENOMEM;
    assert(drv_prime_bo_import(&bo, &input) == -ENOMEM);
    stat_fails = 1;
    assert(drv_prime_bo_import(&bo, &input) == -ENOMEM);
    ioctl_errno = 0;
    assert(drv_prime_bo_import(&bo, &input) == -EIO);
    assert(calls == 3 && logged == 3 && !closes);
    puts("PASS device, buffer and unavailable-stat diagnostics preserve ioctl errno");
}
