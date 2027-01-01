/* VM-only Android-init diagnostic. It never modifies device storage. */
#include <cros_gralloc/cros_gralloc_driver.h>
#include <hardware/gralloc.h>
#include <android/log.h>
#include <dlfcn.h>
#include <cstdio>
#include <unistd.h>
#ifdef J72T_PRIME_PROBE
#include <errno.h>
#include <fcntl.h>
extern "C" {
#include "drv_priv.h"
#include "drv_helpers.h"
}
#endif

int main() {
    setvbuf(stdout, nullptr, _IONBF, 0);
    setvbuf(stderr, nullptr, _IONBF, 0);
#ifdef J72T_PRIME_PROBE
    /* /dev/null deliberately rejects DRM ioctls. This is a VM-only failure
     * test, not an attempt to access the physical display or GPU. */
    int null_fd = open("/dev/null", O_RDWR | O_CLOEXEC);
    if (null_fd < 0) { __android_log_write(ANDROID_LOG_ERROR, "J72Prime", "FAIL open"); return 4; }
    struct driver test_driver{};
    struct bo test_bo{};
    struct drv_import_fd_data input{};
    test_driver.fd = null_fd;
    test_bo.drv = &test_driver;
    test_bo.meta.num_planes = 1;
    input.fds[0] = null_fd;
    input.width = 128; input.height = 128; input.format = DRM_FORMAT_ABGR8888;
    int status = drv_prime_bo_import(&test_bo, &input);
#ifdef J72T_DUMB_PROBE
    int dumb_status = drv_dumb_bo_create_ex(&test_bo, 1536, 48, DRM_FORMAT_ABGR8888, 0, 0);
    if (dumb_status != -ENOTTY) { close(null_fd); __android_log_write(ANDROID_LOG_ERROR, "J72Dumb", "FAIL errno"); return 4; }
    __android_log_write(ANDROID_LOG_INFO, "J72Dumb", "PASS controlled ioctl returned ENOTTY");
#endif
    close(null_fd);
    if (status != -ENOTTY) { __android_log_write(ANDROID_LOG_ERROR, "J72Prime", "FAIL errno"); return 4; }
    __android_log_write(ANDROID_LOG_INFO, "J72Prime", "PASS controlled ioctl returned ENOTTY");
#endif
    auto driver = cros_gralloc_driver::get_instance();
    if (!driver) { __android_log_write(ANDROID_LOG_ERROR, "J72Mapper", "BOOT FAIL driver"); return 1; }
    void *provider = dlopen("libj72t_mapper5.so", RTLD_NOW | RTLD_LOCAL | RTLD_NODELETE);
    using Query = int (*)(const native_handle_t *, uint32_t, uint32_t, uint32_t, uint64_t);
    auto query = provider ? reinterpret_cast<Query>(dlsym(provider, "j72_pvr_mapper5_query")) : nullptr;
    if (!query) { __android_log_write(ANDROID_LOG_ERROR, "J72Mapper", "BOOT FAIL provider"); return 2; }
    struct Format { int hal; uint32_t drm; };
    const Format formats[] = {{HAL_PIXEL_FORMAT_RGBA_8888, DRM_FORMAT_ABGR8888},
                              {HAL_PIXEL_FORMAT_RGBX_8888, DRM_FORMAT_XBGR8888},
                              {HAL_PIXEL_FORMAT_BGRA_8888, DRM_FORMAT_ARGB8888}};
    for (const auto &format : formats) {
        cros_gralloc_buffer_descriptor desc{};
        desc.width = 128; desc.height = 128;
        desc.droid_format = format.hal;
        desc.droid_usage = GRALLOC_USAGE_HW_RENDER | GRALLOC_USAGE_HW_TEXTURE;
        desc.drm_format = format.drm;
        desc.use_flags = BO_USE_RENDERING | BO_USE_TEXTURE;
        desc.enable_metadata_fd = true;
        desc.name = "j72t-vm-boot-probe";
        native_handle_t *native = nullptr;
        if (!driver->is_supported(&desc) || driver->allocate(&desc, &native) || !native) {
            __android_log_write(ANDROID_LOG_ERROR, "J72Mapper", "BOOT FAIL allocation"); return 2;
        }
        auto handle = cros_gralloc_convert_handle(native);
        bool valid = handle && handle->num_planes == 1 && handle->fds[0] >= 0 &&
                     query(native, handle->format, desc.width, desc.height, handle->strides[0]) == 1 &&
                     query(native, handle->format, desc.width, desc.height, handle->strides[0] + 4) == 0;
        bool released = driver->release(native) == 0;
        native_handle_close(native);
        native_handle_delete(native);
        if (!valid || !released) { __android_log_write(ANDROID_LOG_ERROR, "J72Mapper", "BOOT FAIL validation"); return 3; }
    }
    if (provider) dlclose(provider);
    __android_log_write(ANDROID_LOG_INFO, "J72Mapper", "BOOT PASS RGBA RGBX BGRA allocator and declared mapper");
    return 0;
}
