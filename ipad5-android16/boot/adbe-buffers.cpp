// Isolated J72t test. No page flip, plane update, modeset or writes to a live framebuffer.
#include <cros_gralloc/cros_gralloc_driver.h>
#include <hardware/gralloc.h>
#include <drm.h>
#include <drm_mode.h>
#include <fcntl.h>
#include <sys/ioctl.h>
#include <unistd.h>
#include <cstdio>

struct Buffer {
    native_handle_t *native = nullptr;
    drm_prime_handle dma{};
    drm_mode_fb_cmd2 fb{};
};

static bool allocate(cros_gralloc_driver &drv, int display, Buffer &buf, bool target) {
    cros_gralloc_buffer_descriptor desc{};
    desc.width = 1536;
    desc.height = target ? 2048 : 48;
    desc.droid_format = target ? HAL_PIXEL_FORMAT_BGRA_8888 : HAL_PIXEL_FORMAT_RGBA_8888;
    desc.droid_usage = GRALLOC_USAGE_HW_RENDER | GRALLOC_USAGE_HW_COMPOSER | GRALLOC_USAGE_HW_TEXTURE;
    desc.drm_format = target ? DRM_FORMAT_ARGB8888 : DRM_FORMAT_ABGR8888;
    desc.use_flags = BO_USE_RENDERING | BO_USE_TEXTURE | BO_USE_SCANOUT;
    desc.enable_metadata_fd = true;
    desc.name = "j72t-adbe-private";
    if (!drv.is_supported(&desc) || drv.allocate(&desc, &buf.native) || !buf.native) return false;
    auto h = cros_gralloc_convert_handle(buf.native);
    if (!h || h->num_planes != 1 || h->format != desc.drm_format ||
        h->strides[0] != desc.width * 4 || h->offsets[0] != 0 ||
        h->sizes[0] < h->strides[0] * desc.height || !!(h->use_flags & BO_USE_SCANOUT) != target)
        return false;
    // Import using a different DRM file, as the hardware composer does.
    buf.dma.fd = h->fds[0];
    if (ioctl(display, DRM_IOCTL_PRIME_FD_TO_HANDLE, &buf.dma) || !buf.dma.handle) {
        perror("ADBE PRIME_FD_TO_HANDLE");
        return false;
    }
    if (!target) return true;
    drm_mode_fb_cmd2 fb{};
    fb.width = desc.width;
    fb.height = desc.height;
    fb.pixel_format = DRM_FORMAT_XRGB8888;
    fb.handles[0] = buf.dma.handle;
    fb.pitches[0] = h->strides[0];
    if (ioctl(display, DRM_IOCTL_MODE_ADDFB2, &fb) || !fb.fb_id) {
        perror("ADBE ADDFB2");
        return false;
    }
    buf.fb = fb;
    return true;
}

int main() {
    auto drv = cros_gralloc_driver::get_instance();
    if (!drv) return 2;
    int display = open("/dev/dri/card1", O_RDWR | O_CLOEXEC);
    if (display < 0) return 3;
    Buffer buffers[4]{};
    bool ok = true;
    for (int i = 0; i < 4; ++i) {
        if (!allocate(*drv, display, buffers[i], i != 0)) {
            fprintf(stderr, "Buffer %d failed\n", i);
            ok = false;
            break;
        }
    }
    for (auto &buf : buffers) {
        if (buf.fb.fb_id && ioctl(display, DRM_IOCTL_MODE_RMFB, &buf.fb.fb_id)) ok = false;
        if (buf.dma.handle) {
            drm_gem_close gem{};
            gem.handle = buf.dma.handle;
            if (ioctl(display, DRM_IOCTL_GEM_CLOSE, &gem)) ok = false;
        }
        if (buf.native) {
            if (drv->release(buf.native)) ok = false;
            native_handle_close(buf.native);
            native_handle_delete(buf.native);
        }
    }
    close(display);
    if (!ok) return 4;
    puts("PASS SystemUI 1536x48 import and three simultaneous ADBE 1536x2048 framebuffers released");
}
