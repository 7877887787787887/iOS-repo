#include <assert.h>
#include <errno.h>
#include <stdarg.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

struct driver { int fd; };
struct bo { struct driver *drv; struct { size_t num_planes; uint32_t tiling; } meta;
            union { uint32_t u32; } handle; };
struct drv_import_fd_data { int fds[4]; uint32_t width, height, format, tiling; };
struct drm_prime_handle { uint32_t handle, flags; int32_t fd; };
#define DRM_IOCTL_PRIME_FD_TO_HANDLE 99
static int results[4], errors[4], calls, closes, logged_errno;
static uint32_t handles[4];

static int drmIoctl(int fd, unsigned long request, struct drm_prime_handle *handle)
{
    assert(fd == 5 && request == DRM_IOCTL_PRIME_FD_TO_HANDLE && calls < 4);
    int i = calls++;
    handle->handle = handles[i];
    errno = errors[i];
    return results[i];
}
static int drv_gem_close(struct driver *driver, uint32_t handle)
{
    assert(driver && handle);
    closes++;
    errno = ENOTTY; /* Deliberately overwrite the failed ioctl's errno. */
    return 0;
}
static void drv_loge(const char *fmt, ...)
{
    va_list ap;
    va_start(ap, fmt);
    (void)va_arg(ap, unsigned int);
    logged_errno = va_arg(ap, int);
    va_end(ap);
    errno = EACCES; /* Logging may change errno too. */
}

#include "prime-import.inc"

static void reset(void)
{
    memset(results, 0, sizeof results); memset(errors, 0, sizeof errors);
    memset(handles, 0, sizeof handles); calls = closes = logged_errno = 0;
    errno = 0;
}
int main(void)
{
    struct driver driver = {5};
    struct bo bo = { .drv = &driver, .meta = {2, 0} };
    struct drv_import_fd_data input = { .fds = {10, 11}, .width = 1536,
                                        .height = 48, .format = 1, .tiling = 7 };
    reset(); results[0] = -1; errors[0] = ENOMEM;
    assert(drv_prime_bo_import(&bo, &input) == -ENOMEM && logged_errno == ENOMEM && !closes);
    reset(); handles[0] = 21; results[1] = -1; errors[1] = EIO;
    assert(drv_prime_bo_import(&bo, &input) == -EIO && logged_errno == EIO && closes == 1);
    reset(); handles[0] = 21; handles[1] = 22;
    assert(drv_prime_bo_import(&bo, &input) == -EINVAL && logged_errno == EINVAL && closes == 2);
    reset(); handles[0] = handles[1] = 21;
    assert(drv_prime_bo_import(&bo, &input) == 0 && bo.meta.tiling == 7 && !closes);
    reset(); results[0] = -1; errors[0] = 0;
    assert(drv_prime_bo_import(&bo, &input) == -EIO && logged_errno == EIO);
    puts("PASS PRIME import errno survives logging and cleanup; success and missing errno checked");
}
