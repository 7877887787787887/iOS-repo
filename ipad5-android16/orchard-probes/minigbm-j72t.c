/* SPDX-License-Identifier: Apache-2.0 */
/* Test the Android minigbm ADBE backend under Orchard. No modesets. */
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
#include <xf86drm.h>
#include <drm_fourcc.h>
#include "drv.h"

static int test(struct driver *drv, int gpu, uint32_t format, int scanout) {
    uint32_t resolved, handle;
    uint64_t flags;
    drv_resolve_format_and_use_flags(drv, format, BO_USE_RENDERING | BO_USE_TEXTURE | BO_USE_SCANOUT,
                                     &resolved, &flags);
    if (resolved != format || !!(flags & BO_USE_SCANOUT) != scanout ||
        !drv_get_combination(drv, resolved, flags)) return 1;
    struct bo *bo = drv_bo_create(drv, 1536, 2048, resolved, flags);
    if (!bo) return 2;
    int share = drv_bo_get_plane_fd(bo, 0);
    int result = 3;
    if (share >= 0) {
        if (!drmPrimeFDToHandle(gpu, share, &handle)) {
            result = drmCloseBufferHandle(gpu, handle) ? 4 : 0;
        }
        close(share);
    }
    unsigned stride = drv_bo_get_plane_stride(bo, 0);
    drv_bo_destroy(bo);
    if (stride < 1536 * 4) return 5;
    if (!result) printf("PASS %.4s stride=%u scanout=%d import=PowerVR\n", (char *)&format, stride, scanout);
    return result;
}

int main(void) {
    int display = open("/dev/dri/card1", O_RDWR | O_CLOEXEC);
    int gpu = open("/dev/dri/renderD128", O_RDWR | O_CLOEXEC);
    if (display < 0 || gpu < 0) return 10;
    drmVersionPtr v = drmGetVersion(gpu);
    if (!v || strcmp(v->name, "powervr")) return 11;
    drmFreeVersion(v);
    if (drmIsMaster(display) && drmDropMaster(display)) return 12;
    struct driver *drv = drv_create(display);
    if (!drv || strcmp(drv_get_name(drv), "adbe")) return 13;
    uint32_t formats[] = { DRM_FORMAT_XRGB8888, DRM_FORMAT_ARGB8888,
                           DRM_FORMAT_XBGR8888, DRM_FORMAT_ABGR8888 };
    int result = 0;
    for (int i = 0; i < 4; i++) {
        result = test(drv, gpu, formats[i], i < 2);
        if (result) {
            fprintf(stderr, "FAIL format index %d step %d\n", i, result);
            break;
        }
    }
    drv_destroy(drv);
    close(gpu);
    close(display);
    return result;
}
