// Isolated J72t test. No page flip, plane update, modeset or writes to a live framebuffer.
#include <cros_gralloc/cros_gralloc_driver.h>
#include <hardware/gralloc.h>
#include <drm.h>
#include <drm_mode.h>
#include <fcntl.h>
#include <sys/ioctl.h>
#include <unistd.h>
#include <cstdio>
#include <cerrno>
#include "adbe-layout.h"

struct Buffer {
    native_handle_t *native = nullptr;
    drm_prime_handle dma{};
    drm_mode_fb_cmd2 fb{}, native_fb{};
};

static bool allocate(cros_gralloc_driver &drv, int display, Buffer &buf, uint32_t width, uint32_t height, bool target) {
    cros_gralloc_buffer_descriptor desc{};
    desc.width = width;
    desc.height = height;
    desc.droid_format = target ? HAL_PIXEL_FORMAT_BGRA_8888 : HAL_PIXEL_FORMAT_RGBA_8888;
    desc.droid_usage = GRALLOC_USAGE_HW_RENDER | GRALLOC_USAGE_HW_COMPOSER | GRALLOC_USAGE_HW_TEXTURE;
    desc.drm_format = target ? DRM_FORMAT_ARGB8888 : DRM_FORMAT_ABGR8888;
    desc.use_flags = BO_USE_RENDERING | BO_USE_TEXTURE | BO_USE_SCANOUT;
#ifdef J72_VM_FLIP
    // The VM test paints the pattern through a CPU lock.
    desc.droid_usage |= GRALLOC_USAGE_SW_WRITE_OFTEN;
    desc.use_flags |= BO_USE_SW_WRITE_OFTEN;
#endif
    desc.enable_metadata_fd = true;
    desc.name = "j72t-adbe-private";
#ifdef J72_VM_FLIP
    if (!drv.is_supported(&desc) || drv.allocate(&desc, &buf.native) || !buf.native) return false;
#else
    if (!drv.is_supported(&desc)) {
        fprintf(stderr, "ADBE unsupported descriptor %ux%u target=%d format=0x%x use=0x%llx\n",
                width, height, target, desc.drm_format,
                static_cast<unsigned long long>(desc.use_flags));
        return false;
    }
    int allocation = drv.allocate(&desc, &buf.native);
    if (allocation || !buf.native) {
        fprintf(stderr, "ADBE allocate %ux%u target=%d result=%d handle=%d\n",
                width, height, target, allocation, buf.native != nullptr);
        return false;
    }
#endif
    auto h = cros_gralloc_convert_handle(buf.native);
    if (!h || h->num_planes != 1 || h->format != desc.drm_format ||
        h->width != width || h->height != height || h->fds[0] < 0 ||
        h->total_size < h->reserved_region_size ||
        !adbe_layout_ok(width, height, h->strides[0], h->pixel_stride, h->sizes[0],
                        h->total_size - h->reserved_region_size, h->offsets[0], target) ||
        !!(h->use_flags & BO_USE_SCANOUT) != target) {
#ifndef J72_VM_FLIP
        fprintf(stderr, "ADBE layout validation failed %ux%u target=%d converted=%d\n",
                width, height, target, h != nullptr);
        if (h) fprintf(stderr,
            "ADBE layout actual=%ux%u planes=%u format=0x%x fd=%d pitch=%u pixels=%u plane=%u total=%llu reserved=%llu offset=%u flags=0x%llx\n",
            h->width, h->height, h->num_planes, h->format, h->fds[0],
            h->strides[0], h->pixel_stride, h->sizes[0],
            static_cast<unsigned long long>(h->total_size),
            static_cast<unsigned long long>(h->reserved_region_size), h->offsets[0],
            static_cast<unsigned long long>(h->use_flags));
#endif
        return false;
    }
    printf("ADBE %ux%u pitch=%u pixels=%u plane=%u\n", width, height,
           h->strides[0], h->pixel_stride, h->sizes[0]);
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
    // Same fd, stride, handle, geometry and flags. Vary only the fourcc.
    // Keep both registrations alive until all three allocations have run.
    fb.fb_id = 0;
    fb.pixel_format = h->format;
    if (ioctl(display, DRM_IOCTL_MODE_ADDFB2, &fb) != 0) {
        if (errno == EINVAL) return true;
        perror("ADBE native ADDFB2");
        return false;
    }
    buf.native_fb = fb;
    return fb.fb_id && fb.fb_id != buf.fb.fb_id;
}

#ifndef J72_VM_FLIP
int main() {
    auto drv = cros_gralloc_driver::get_instance();
    if (!drv) return 2;
    int display = open("/dev/dri/card1", O_RDWR | O_CLOEXEC);
    if (display < 0) { perror("ADBE open display card"); return 3; }
    struct Case { uint32_t width, height; bool target; };
    constexpr Case cases[] = {
        {1536, 48, false}, {128, 128, false}, {1233, 48, false}, {1233, 128, false},
        {1536, 2048, true}, {1536, 2048, true}, {1536, 2048, true},
    };
    constexpr int count = sizeof(cases) / sizeof(cases[0]);
    Buffer buffers[count]{};
    bool ok = true;
    for (int i = 0; i < count; ++i) {
        const auto &c = cases[i];
        if (!allocate(*drv, display, buffers[i], c.width, c.height, c.target)) {
            fprintf(stderr, "Buffer %d failed\n", i);
            ok = false;
            break;
        }
    }
    unsigned int accepted = 0;
    for (auto &buf : buffers) {
        if (buf.native_fb.fb_id) {
            ++accepted;
            if (ioctl(display, DRM_IOCTL_MODE_RMFB, &buf.native_fb.fb_id)) ok = false;
        }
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
    if (accepted == 3) puts("ADBE native AR24 registered 3/3");
    else if (accepted == 0) puts("ADBE native AR24 rejected 3/3 EINVAL");
    else return 5;
    puts("PASS ADBE RGBA imports 128x128 1233x48 1233x128 released");
    puts("PASS SystemUI 1536x48 import and three simultaneous ADBE 1536x2048 framebuffers released");
}
#endif
