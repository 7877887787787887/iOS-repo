// Disposable VKMS guest only. Reuse the same minigbm and PRIME path.
#define J72_VM_FLIP
#include "adbe-buffers.cpp"
#include <cstring>
#include <poll.h>

static bool present(int fd, cros_gralloc_driver &drv, Buffer *frames) {
    drm_mode_card_res res{};
    uint32_t crtc = 0, conn = 0;
    res.crtc_id_ptr = uintptr_t(&crtc);
    res.connector_id_ptr = uintptr_t(&conn);
    res.count_crtcs = res.count_connectors = 1;
    if (ioctl(fd, DRM_IOCTL_MODE_GETRESOURCES, &res) || res.count_crtcs != 1 ||
        res.count_connectors != 1 || !crtc || !conn) return false;
    fprintf(stderr, "VKMS crtc %u connector %u\n", crtc, conn);
    drm_mode_get_connector c{};
    drm_mode_modeinfo mode{};
    c.connector_id = conn;
    if (ioctl(fd, DRM_IOCTL_MODE_GETCONNECTOR, &c)) return false;
    fprintf(stderr, "VKMS detected %u modes\n", c.count_modes);
    c = {};
    c.connector_id = conn;
    c.count_modes = 1;
    c.modes_ptr = uintptr_t(&mode);
    if (ioctl(fd, DRM_IOCTL_MODE_GETCONNECTOR, &c) || c.count_modes != 1 ||
        mode.hdisplay != 1536 || mode.vdisplay != 2048) return false;
    fprintf(stderr, "VKMS mode %ux%u\n", mode.hdisplay, mode.vdisplay);
    // First establish the three buffers with stable preview samples.
    // Then repaint every pixel on each timed flip, cycling the same buffers.
    constexpr unsigned timed = 180;
    drm_event_vblank events[timed + 1]{};
    for (unsigned i = 0; i < 3 + timed + 1; ++i) {
        auto &buf = frames[i % 3];
        uint32_t id = buf.native_fb.fb_id;
        rectangle rect = {0, 0, 1536, 2048};
        uint8_t *planes[DRV_MAX_PLANES]{};
        if (!id || drv.lock(buf.native, -1, false, &rect, BO_MAP_WRITE, planes) || !planes[0])
            return false;
        auto p = reinterpret_cast<uint32_t *>(planes[0]);
        for (unsigned j = 0; j < 1536 * 2048; ++j)
            p[j] = 0xff000000u | ((j * 37u + (i + 1) * 0x13579bu) & 0xffffffu);
        int fence = -1;
        if (drv.unlock(buf.native, &fence) || fence >= 0) return false;
        if (i < 3) fprintf(stderr, "VKMS submitting %u\n", id);
        if (!i) {
            drm_mode_crtc set{};
            set.set_connectors_ptr = uintptr_t(&conn);
            set.count_connectors = 1;
            set.crtc_id = crtc;
            set.fb_id = id;
            set.mode_valid = 1;
            set.mode = mode;
            if (ioctl(fd, DRM_IOCTL_MODE_SETCRTC, &set)) return false;
        } else {
            drm_mode_crtc_page_flip flip{};
            flip.crtc_id = crtc;
            flip.fb_id = id;
            flip.flags = DRM_MODE_PAGE_FLIP_EVENT;
            flip.user_data = (uint64_t(i) << 32) | id;
            pollfd ready{fd, POLLIN, 0};
            drm_event_vblank event{};
            if (ioctl(fd, DRM_IOCTL_MODE_PAGE_FLIP, &flip) || poll(&ready, 1, 1500) != 1 ||
                read(fd, &event, sizeof(event)) != sizeof(event) ||
                event.base.type != DRM_EVENT_FLIP_COMPLETE || event.base.length != sizeof(event) ||
                event.user_data != flip.user_data || event.crtc_id != crtc ||
                event.tv_usec >= 1000000) return false;
            if (i >= 3) events[i - 3] = event;
        }
        drm_mode_crtc current{};
        current.crtc_id = crtc;
        if (ioctl(fd, DRM_IOCTL_MODE_GETCRTC, &current) || current.fb_id != id ||
            !current.mode_valid) return false;
        if (i < 3) {
            fprintf(stderr, "PASS VKMS frame %u id %u\n", i, id);
            usleep(350000);
        }
    }
    // No logging or intentional delays inside the timed sequence.
    for (auto &e : events)
        fprintf(stderr, "V %u %u %u %06u\n", uint32_t(e.user_data), e.sequence,
                e.tv_sec, e.tv_usec);
    usleep(350000); // Keep the final painted frame available to the observer.
    drm_mode_crtc off{};
    off.crtc_id = crtc;
    return !ioctl(fd, DRM_IOCTL_MODE_SETCRTC, &off);
}

int main() {
    char line[1024]{};
    int cmd = open("/proc/cmdline", O_RDONLY | O_CLOEXEC);
    if (cmd < 0 || read(cmd, line, sizeof(line)-1) <= 0 || !strstr(line, "j72vm.ipc=1") ||
        !strstr(line, "j72vm.flip=1") || getuid() != 1000 ||
        access("/sys/module/vkms", F_OK)) return 80;
    close(cmd);
    // Open first to own the virtual card before the allocator opens it.
    int fd = open("/dev/dri/card0", O_RDWR | O_CLOEXEC);
    auto drv = cros_gralloc_driver::get_instance();
    if (fd < 0 || !drv) return 81;
    Buffer frames[3]{};
    for (auto &buf : frames)
        if (!allocate(*drv, fd, buf, 1536, 2048, true)) return 82;
    if (!present(fd, *drv, frames)) { perror("virtual display"); return 83; }
    for (auto &buf : frames) {
        drm_gem_close gem{};
        gem.handle = buf.dma.handle;
        if (ioctl(fd, DRM_IOCTL_MODE_RMFB, &buf.native_fb.fb_id) ||
            ioctl(fd, DRM_IOCTL_MODE_RMFB, &buf.fb.fb_id) ||
            ioctl(fd, DRM_IOCTL_GEM_CLOSE, &gem) || drv->release(buf.native) ||
            native_handle_close(buf.native) || native_handle_delete(buf.native)) return 84;
    }
    return close(fd) ? 85 : 0;
}
