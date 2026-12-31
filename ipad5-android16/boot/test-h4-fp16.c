// Host check against the exact minigbm sources used to build the VM driver.
// Exercise the backend and real combination lookup without opening a DRM node.
#include <assert.h>
#include <stdio.h>
#include "dumb_driver.c"

static void check(struct driver *driver, uint32_t format, uint64_t usage,
                  bool supported, bool scanout)
{
    uint32_t resolved;
    uint64_t flags;
    adbe_resolve_format(driver, format, usage, &resolved, &flags);
    assert(resolved == format);
    assert(flags == (scanout ? usage : (usage & ~BO_USE_SCANOUT)));
    assert((drv_get_combination(driver, resolved, flags) != NULL) == supported);
}

int main(void)
{
    struct driver driver = {0};
    driver.combos = drv_array_init(sizeof(struct combination));
    assert(driver.combos && !adbe_init(&driver));
    const uint32_t fp = DRM_FORMAT_ABGR16161616F;
    const uint64_t app = BO_USE_SCANOUT | BO_USE_TEXTURE | BO_USE_RENDERING;
    check(&driver, fp, app, true, false);
    check(&driver, fp, BO_USE_RENDERING | BO_USE_TEXTURE, true, false);
    check(&driver, fp, BO_USE_SCANOUT, false, true);
    check(&driver, fp, BO_USE_SCANOUT | BO_USE_RENDERING, false, true);
    check(&driver, fp, app | BO_USE_PROTECTED, false, true);
    check(&driver, fp, app | BO_USE_CAMERA_WRITE, false, true);
    check(&driver, fp, app | BO_USE_HW_VIDEO_DECODER, false, true);
    check(&driver, DRM_FORMAT_ARGB8888, app, true, true);
    check(&driver, DRM_FORMAT_XRGB8888, app, true, true);
    check(&driver, DRM_FORMAT_ABGR8888, app, true, false);
    check(&driver, DRM_FORMAT_YVU420_ANDROID, BO_USE_SW_WRITE_OFTEN, true, false);
    check(&driver, DRM_FORMAT_YVU420_ANDROID, app, false, false);
    assert(drv_num_planes_from_format(fp) == 1);
    assert(drv_stride_from_format(fp, 1, 0) == 8);
    assert(drv_stride_from_format(fp, 1536, 0) == 12288);
    drv_array_destroy(driver.combos);
    puts("PASS FP16 client usage, scanout restrictions, YV12, plane count and stride");
}
