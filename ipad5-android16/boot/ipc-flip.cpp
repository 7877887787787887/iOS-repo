// Disposable VKMS guest only. Reuse the same minigbm and PRIME path.
#define J72_VM_FLIP
#include "adbe-buffers.cpp"
#include <cstring>
#include <poll.h>
#include <time.h>

static uint64_t boot_ns() {
    timespec t{};
    if (clock_gettime(CLOCK_BOOTTIME, &t)) return 0;
    return uint64_t(t.tv_sec) * 1000000000 + t.tv_nsec;
}
#include <linux/sync_file.h>

// Query the active VKMS objects. IDs are assigned at runtime.
static uint32_t property(int fd, uint32_t obj, uint32_t type, const char *name) {
    uint32_t ids[64]{};
    uint64_t values[64]{};
    drm_mode_obj_get_properties query{};
    query.obj_id = obj;
    query.obj_type = type;
    query.props_ptr = uintptr_t(ids);
    query.prop_values_ptr = uintptr_t(values);
    query.count_props = 64;
    if (ioctl(fd, DRM_IOCTL_MODE_OBJ_GETPROPERTIES, &query) || query.count_props > 64)
        return 0;
    for (unsigned i = 0; i < query.count_props; ++i) {
        drm_mode_get_property prop{};
        prop.prop_id = ids[i];
        if (ioctl(fd, DRM_IOCTL_MODE_GETPROPERTY, &prop)) return 0;
        if (!strcmp(prop.name, name)) return ids[i];
    }
    return 0;
}

struct AtomicDisplay {
    uint32_t objects[2]{}, keys[3]{};
    int previous = -1;

    bool init(int fd, uint32_t crtc) {
        drm_set_client_cap cap{DRM_CLIENT_CAP_ATOMIC, 1};
        uint32_t plane = 0;
        drm_mode_get_plane_res res{};
        res.plane_id_ptr = uintptr_t(&plane);
        res.count_planes = 1;
        if (ioctl(fd, DRM_IOCTL_SET_CLIENT_CAP, &cap) ||
            ioctl(fd, DRM_IOCTL_MODE_GETPLANERESOURCES, &res) ||
            res.count_planes != 1 || !plane) return false;
        drm_mode_get_plane active{};
        active.plane_id = plane;
        if (ioctl(fd, DRM_IOCTL_MODE_GETPLANE, &active) || active.crtc_id != crtc)
            return false;
        objects[0] = plane;
        objects[1] = crtc;
        keys[0] = property(fd, plane, DRM_MODE_OBJECT_PLANE, "FB_ID");
        keys[1] = property(fd, plane, DRM_MODE_OBJECT_PLANE, "IN_FENCE_FD");
        keys[2] = property(fd, crtc, DRM_MODE_OBJECT_CRTC, "OUT_FENCE_PTR");
        return keys[0] && keys[1] && keys[2];
    }

    bool submit(int fd, uint32_t id, uint64_t cookie, bool first, bool delayed) {
        int out = -1;
        uint32_t counts[] = {2, 1};
        uint64_t values[] = {id, uint64_t(previous), uintptr_t(&out)};
        drm_mode_atomic req{};
        req.count_objs = 2;
        req.objs_ptr = uintptr_t(objects);
        req.count_props_ptr = uintptr_t(counts);
        req.props_ptr = uintptr_t(keys);
        req.prop_values_ptr = uintptr_t(values);
        if (first) {
            drm_mode_crtc current{};
            current.crtc_id = objects[1];
            if (ioctl(fd, DRM_IOCTL_MODE_GETCRTC, &current)) return false;
            auto original = current.fb_id;
            req.flags = DRM_MODE_ATOMIC_TEST_ONLY;
            values[0] = 0; // Active plane without an FB is invalid.
            if (!ioctl(fd, DRM_IOCTL_MODE_ATOMIC, &req) || errno != EINVAL || out != -1)
                return false;
            values[0] = id;
            values[1] = fd; // An open DRM card is not a sync_file.
            if (!ioctl(fd, DRM_IOCTL_MODE_ATOMIC, &req) || errno != EINVAL || out != -1)
                return false;
            values[1] = uint64_t(-1);
            if (ioctl(fd, DRM_IOCTL_MODE_ATOMIC, &req) || out != -1 ||
                ioctl(fd, DRM_IOCTL_MODE_GETCRTC, &current) || current.fb_id != original ||
                original == id) return false;
            fprintf(stderr, "PASS VKMS atomic missing FB and bad fence rejected valid tested unchanged\n");
        }
        int producer = -1, acquire = -1;
        if (delayed) {
            producer = open("/dev/j72t-vm-fence", O_RDWR | O_CLOEXEC);
            if (producer < 0) return false;
            acquire = ioctl(producer, _IO('J', 1), 0);
            if (acquire < 0) return false;
            values[1] = acquire;
        }
        req.flags = DRM_MODE_ATOMIC_NONBLOCK | DRM_MODE_PAGE_FLIP_EVENT;
        req.user_data = cookie;
        if (ioctl(fd, DRM_IOCTL_MODE_ATOMIC, &req) || out < 0) return false;
        if (delayed) {
            uint64_t start = boot_ns();
            pollfd waiting[] = {{acquire, POLLIN, 0}, {out, POLLIN, 0}, {fd, POLLIN, 0}};
            if (!start) return false;
            int ready = poll(waiting, 3, 180);
            if (ready < 0) { perror("producer wait"); return false; }
            if (ready) {
                fprintf(stderr, "Premature readiness acquire=%d output=%d flip=%d\n",
                        waiting[0].revents, waiting[1].revents, waiting[2].revents);
                return false;
            }
            uint64_t release = boot_ns();
            if (release < start + 180000000 || ioctl(producer, _IO('J', 2), 0) ||
                poll(waiting, 1, 500) != 1 || waiting[0].revents != POLLIN ||
                close(acquire) || close(producer)) return false;
            fprintf(stderr, "PASS VKMS held %llu release %llu\n",
                    (unsigned long long)start, (unsigned long long)release);
        }
        if (previous >= 0 && close(previous)) return false;
        previous = out;
        pollfd done{out, POLLIN, 0};
        sync_file_info info{};
        return poll(&done, 1, 1500) == 1 && done.revents == POLLIN &&
               !ioctl(out, SYNC_IOC_FILE_INFO, &info) && info.status == 1 && info.num_fences;
    }
};

static bool present(int fd, cros_gralloc_driver &drv, Buffer *frames, bool delayed) {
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
    AtomicDisplay atomic{};
    constexpr unsigned timed = 180;
    drm_event_vblank events[timed + 1]{};
    constexpr unsigned end = 3 + timed + 1;
    for (unsigned i = 0; i < end + unsigned(delayed); ++i) {
        if (i == end) usleep(350000);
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
            if (i < 3) {
                if (ioctl(fd, DRM_IOCTL_MODE_PAGE_FLIP, &flip)) return false;
            } else {
                if (i == 3 && !atomic.init(fd, crtc)) return false;
                if (!atomic.submit(fd, id, flip.user_data, i == 3, i == end)) return false;
            }
            if (poll(&ready, 1, 1500) != 1 ||
                read(fd, &event, sizeof(event)) != sizeof(event) ||
                event.base.type != DRM_EVENT_FLIP_COMPLETE || event.base.length != sizeof(event) ||
                event.user_data != flip.user_data || event.crtc_id != crtc ||
                event.tv_usec >= 1000000) return false;
            if (i >= 3 && i < end) events[i - 3] = event;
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
    if (atomic.previous < 0 || close(atomic.previous)) return false;
    fprintf(stderr, "PASS VKMS atomic 181 output fences 180 input fences\n");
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
    if (!present(fd, *drv, frames, strstr(line, "j72vm.hold=1") != nullptr)) return 83;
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
