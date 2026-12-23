/* SPDX-License-Identifier: Apache-2.0 */
/* Reuse the existing DRM name stub and run the original format checks too. */
#define main test_direct_formats
#include "adbe_allocator_test.c"
#undef main

static int check(struct driver *drv, const char *name, uint32_t format,
                 uint64_t requested, uint64_t expected, int allowed) {
    uint32_t resolved;
    uint64_t flags;
    drv_resolve_format_and_use_flags(drv, format, requested, &resolved, &flags);
    int supported = drv_get_combination(drv, resolved, flags) != NULL;
    if (resolved == format && flags == expected && supported == allowed)
        return 0;
    fprintf(stderr, "%s: format=%#x flags=%#llx supported=%d\n",
            name, resolved, (unsigned long long)flags, supported);
    return 1;
}

int main(void) {
    if (test_direct_formats()) return 1;
    struct driver *drv = drv_create(-1);
    if (!drv) return 1;
    const uint64_t layer = BO_USE_TEXTURE | BO_USE_SCANOUT;
    const uint64_t gpu = layer | BO_USE_RENDERING;
    const uint64_t cpu = layer | BO_USE_SW_WRITE_OFTEN | BO_USE_SW_READ_RARELY;
    int errors = 0;
    /* minigbm converts Android RGBA/RGBX to DRM ABGR/XBGR on this board. */
    const uint32_t formats[] = {DRM_FORMAT_ABGR8888, DRM_FORMAT_XBGR8888};
    for (size_t i = 0; i < 2; i++) {
        uint32_t f = formats[i];
        errors += check(drv, "app GPU", f, gpu, gpu & ~BO_USE_SCANOUT, 1);
        errors += check(drv, "app CPU", f, cpu, cpu & ~BO_USE_SCANOUT, 1);
        errors += check(drv, "app texture", f, layer, BO_USE_TEXTURE, 1);
        errors += check(drv, "direct only", f, BO_USE_SCANOUT, BO_USE_SCANOUT, 0);
        errors += check(drv, "GPU only", f, BO_USE_RENDERING, BO_USE_RENDERING, 1);
        errors += check(drv, "cursor", f, layer | BO_USE_CURSOR, layer | BO_USE_CURSOR, 0);
        errors += check(drv, "camera", f, layer | BO_USE_CAMERA_WRITE, layer | BO_USE_CAMERA_WRITE, 0);
        errors += check(drv, "protected", f, layer | BO_USE_PROTECTED, layer | BO_USE_PROTECTED, 0);
    }
    errors += check(drv, "display BGRA", DRM_FORMAT_ARGB8888, gpu, gpu, 1);
    errors += check(drv, "display BGRX", DRM_FORMAT_XRGB8888, gpu, gpu, 1);
    drv_destroy(drv);
    if (errors) fprintf(stderr, "%d layer checks failed\n", errors);
    else puts("18 layer checks and original ADBE format checks passed");
    return errors != 0;
}
