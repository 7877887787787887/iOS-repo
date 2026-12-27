// SPDX-License-Identifier: Apache-2.0
#pragma once
#include <fcntl.h>
#include <stdint.h>
#include <string.h>
#include <sys/ioctl.h>
#include <unistd.h>
#include <drm.h>
// Orchard pvr_drm.h CREATE_BO ABI. The Android libdrm headers omit it.
struct j72_create_bo { uint64_t size; uint32_t handle, padding; uint64_t flags; };
static int new_pvr_fd(size_t bytes) {
    int render = open("/dev/dri/renderD128", O_RDWR | O_CLOEXEC);
    if (render < 0) return -1;
    char name[32] = {0};
    struct drm_version version = {.name_len = sizeof(name)-1, .name = name};
    // DRM_PVR_BO_ALLOW_CPU_USERSPACE_ACCESS for the two CPU readback mappings.
    struct j72_create_bo create = {.size = bytes, .flags = 1ULL << 2};
    struct drm_prime_handle prime = {.flags = DRM_CLOEXEC | DRM_RDWR, .fd = -1};
    if (!ioctl(render, DRM_IOCTL_VERSION, &version) && !strcmp(name, "powervr") &&
        !ioctl(render, DRM_IOWR(DRM_COMMAND_BASE + 1, struct j72_create_bo), &create)) {
        prime.handle = create.handle;
        if (ioctl(render, DRM_IOCTL_PRIME_HANDLE_TO_FD, &prime)) prime.fd = -1;
    }
    close(render);
    return prime.fd;
}
