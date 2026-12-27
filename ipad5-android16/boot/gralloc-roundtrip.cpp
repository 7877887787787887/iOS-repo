// Android 16 handle lifecycle in a private process. No Binder or display changes.
#include <cros_gralloc/cros_gralloc_driver.h>
#include <hardware/gralloc.h>
#include <cstdio>
#include <unistd.h>

static int roundtrip(cros_gralloc_driver &driver, bool scanout) {
    cros_gralloc_buffer_descriptor desc{};
    desc.width = 1536;
    desc.height = 2048;
    desc.droid_format = scanout ? HAL_PIXEL_FORMAT_BGRA_8888 : HAL_PIXEL_FORMAT_RGBA_8888;
    desc.droid_usage = GRALLOC_USAGE_HW_RENDER | GRALLOC_USAGE_HW_COMPOSER |
                       GRALLOC_USAGE_HW_TEXTURE | GRALLOC_USAGE_SW_READ_OFTEN | GRALLOC_USAGE_SW_WRITE_OFTEN;
    desc.drm_format = scanout ? DRM_FORMAT_ARGB8888 : DRM_FORMAT_ABGR8888;
    desc.use_flags = BO_USE_SCANOUT | BO_USE_RENDERING | BO_USE_TEXTURE |
                     BO_USE_SW_READ_OFTEN | BO_USE_SW_WRITE_OFTEN;
    desc.enable_metadata_fd = true;
    desc.name = "j72t-allocator-check";
    native_handle_t *original = nullptr;
    if (!driver.is_supported(&desc)) return 1;
    if (driver.allocate(&desc, &original) || !original) return 2;
    auto h = cros_gralloc_convert_handle(original);
    if (!h || h->num_planes != 1 || original->numFds != 2 || !h->reserved_region_size ||
        !!(h->use_flags & BO_USE_SCANOUT) != scanout || h->strides[0] != desc.width * 4 ||
        h->format != desc.drm_format || h->sizes[0] < desc.width * desc.height * 4) return 3;
    native_handle_t *clone = native_handle_clone(original);
    if (!clone) return 4;
    rectangle rect = {0, 0, desc.width, desc.height};
    for (int pass = 0; pass < 2; ++pass) {
        auto handle = pass ? clone : original;
        if (pass && driver.retain(handle)) return 5;
        uint8_t *planes[DRV_MAX_PLANES] = {};
        if (driver.lock(handle, -1, false, &rect, pass ? BO_MAP_READ : BO_MAP_WRITE, planes) ||
            !planes[0]) return 6;
        auto pixels = reinterpret_cast<uint32_t *>(planes[0]);
        for (uint32_t i = 0; i < desc.width * desc.height; ++i) {
            uint32_t expected = i ^ 0xff123456u;
            if (!pass) pixels[i] = expected;
            else if (pixels[i] != expected) return 7;
        }
        int fence = -1;
        if (driver.unlock(handle, &fence)) return 8;
        if (fence >= 0) { close(fence); return 9; }
        if (driver.release(handle)) return 10;
        native_handle_close(handle);
        native_handle_delete(handle);
    }
    return 0;
}

int main() {
    auto driver = cros_gralloc_driver::get_instance();
    if (!driver) return 11;
    for (bool scanout : {false, true}) {
        int rc = roundtrip(*driver, scanout);
        if (rc) {
            fprintf(stderr, "Gralloc scanout=%d failed at step %d\n", scanout, rc);
            return rc;
        }
    }
    puts("PASS gralloc RGBA and BGRA metadata clone release reimport 3145728 pixels each");
}
