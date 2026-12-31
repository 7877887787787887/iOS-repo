/* VM-only Android-init diagnostic. It never modifies device storage. */
#include <cros_gralloc/cros_gralloc_driver.h>
#include <hardware/gralloc.h>
#include <android/log.h>
#include <dlfcn.h>
#include <cstdio>
#include <unistd.h>

int main() {
    setvbuf(stdout, nullptr, _IONBF, 0);
    setvbuf(stderr, nullptr, _IONBF, 0);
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
