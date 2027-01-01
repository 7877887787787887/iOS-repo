// Host check against the exact minigbm sources used to build the VM driver.
// Exercise the backend and real combination lookup without opening a DRM node.
#include <assert.h>
#include <stdio.h>
#include <string.h>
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

int main(int argc, char **argv)
{
    assert(argc == 2);
    bool yuv_cpu = !strcmp(argv[1], "--adbe-yuv-cpu");
    bool rgb10 = yuv_cpu || !strcmp(argv[1], "--adbe-layers");
    assert(rgb10 || !strcmp(argv[1], "--adbe-fp16"));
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
    if (yuv_cpu) {
        const uint64_t cpu = BO_USE_SW_READ_OFTEN | BO_USE_SW_WRITE_OFTEN;
        uint32_t resolved;
        uint64_t flags;
        adbe_resolve_format(&driver, DRM_FORMAT_FLEX_YCbCr_420_888, cpu, &resolved, &flags);
        assert(resolved == DRM_FORMAT_YVU420_ANDROID && flags == cpu);
        assert(drv_get_combination(&driver, resolved, flags) != NULL);
        adbe_resolve_format(&driver, DRM_FORMAT_FLEX_YCbCr_420_888, cpu | BO_USE_TEXTURE, &resolved, &flags);
        assert(resolved == DRM_FORMAT_NV12 && flags == (cpu | BO_USE_TEXTURE));
        adbe_resolve_format(&driver, DRM_FORMAT_FLEX_YCbCr_420_888, cpu | BO_USE_CAMERA_WRITE, &resolved, &flags);
        assert(resolved == DRM_FORMAT_NV12 && flags == (cpu | BO_USE_CAMERA_WRITE));
        adbe_resolve_format(&driver, DRM_FORMAT_FLEX_YCbCr_420_888, cpu | BO_USE_PROTECTED, &resolved, &flags);
        assert(resolved == DRM_FORMAT_NV12 && flags == (cpu | BO_USE_PROTECTED));
        adbe_resolve_format(&driver, DRM_FORMAT_FLEX_YCbCr_420_888, cpu | BO_USE_HW_VIDEO_DECODER, &resolved, &flags);
        assert(resolved == DRM_FORMAT_NV12 && flags == (cpu | BO_USE_HW_VIDEO_DECODER));
        adbe_resolve_format(&driver, DRM_FORMAT_FLEX_YCbCr_420_888, cpu | BO_USE_HW_VIDEO_ENCODER, &resolved, &flags);
        assert(resolved == DRM_FORMAT_NV12 && flags == (cpu | BO_USE_HW_VIDEO_ENCODER));
        adbe_resolve_format(&driver, DRM_FORMAT_FLEX_YCbCr_420_888, cpu | BO_USE_LINEAR, &resolved, &flags);
        assert(resolved == DRM_FORMAT_YVU420_ANDROID && flags == (cpu | BO_USE_LINEAR));
        adbe_resolve_format(&driver, DRM_FORMAT_FLEX_YCbCr_420_888, 0, &resolved, &flags);
        assert(resolved == DRM_FORMAT_NV12 && flags == 0);
        puts("PASS flexible YUV remaps only CPU requests; GPU, camera, protected, hardware-codec and empty requests preserved");
    }
    assert(drv_num_planes_from_format(fp) == 1);
    assert(drv_stride_from_format(fp, 1, 0) == 8);
    assert(drv_stride_from_format(fp, 1536, 0) == 12288);
    const uint32_t ten = DRM_FORMAT_ABGR2101010;
    if (rgb10) {
        check(&driver, ten, app, true, false);
        check(&driver, ten, BO_USE_RENDERING | BO_USE_TEXTURE, true, false);
        check(&driver, ten, app | BO_USE_SW_READ_OFTEN, true, false);
    } else {
        check(&driver, ten, app, false, true);
    }
    check(&driver, ten, BO_USE_SCANOUT, false, true);
    check(&driver, ten, BO_USE_RENDERING | BO_USE_SCANOUT, false, true);
    check(&driver, ten, app | BO_USE_PROTECTED, false, true);
    check(&driver, ten, app | BO_USE_CAMERA_WRITE, false, true);
    check(&driver, ten, app | BO_USE_HW_VIDEO_DECODER, false, true);
    check(&driver, DRM_FORMAT_ARGB2101010, app, false, true);
    assert(drv_num_planes_from_format(ten) == 1);
    assert(drv_stride_from_format(ten, 1, 0) == 4);
    assert(drv_stride_from_format(ten, 1536, 0) == 6144);
    drv_array_destroy(driver.combos);
    puts("PASS RGB10_A2 and FP16 client usage, scanout restrictions, YV12, plane count and stride");
}
