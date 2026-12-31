/* Device-specific experimental provider. Do not ship as a system component:
 * this direct lookup is a test substitute for declared-HAL discovery. */
#include <android/hardware/graphics/mapper/IMapper.h>
#include <dlfcn.h>
#include <unistd.h>
#include "pvr-mapper5-adapter.h"

static int import_buffer(void *ctx, const void *native, void **out)
{
    buffer_handle_t result = nullptr;
    int status = static_cast<AIMapper *>(ctx)->v5.importBuffer(
        static_cast<const native_handle_t *>(native), &result);
    *out = const_cast<native_handle_t *>(result);
    return status;
}
static int metadata(void *ctx, const void *handle, int64_t type, void *data, size_t size)
{
    return static_cast<AIMapper *>(ctx)->v5.getStandardMetadata(
        static_cast<const native_handle_t *>(handle), type, data, size);
}
static int free_buffer(void *ctx, const void *handle)
{
    return static_cast<AIMapper *>(ctx)->v5.freeBuffer(static_cast<const native_handle_t *>(handle));
}

extern "C" __attribute__((visibility("default")))
int j72_pvr_mapper5_query(const native_handle_t *native, uint32_t format,
                          uint32_t width, uint32_t height, uint64_t pitch)
{
    if (!native || native->numFds < 1 || native->data[0] < 0) return 0;
    void *lib = dlopen("/vendor/lib64/hw/mapper.minigbm.so", RTLD_NOW | RTLD_LOCAL);
    if (!lib) return 0;
    auto load = reinterpret_cast<AIMapper_Error (*)(AIMapper **)>(dlsym(lib, "AIMapper_loadIMapper"));
    AIMapper *mapper = nullptr;
    bool valid = false;
    if (load && load(&mapper) == AIMAPPER_ERROR_NONE && mapper &&
        mapper->version == AIMAPPER_VERSION_5 && mapper->v5.importBuffer &&
        mapper->v5.getStandardMetadata && mapper->v5.freeBuffer) {
        j72_m5_ops ops{mapper, import_buffer, metadata, free_buffer};
        j72_m5_layout layout{};
        valid = j72_m5_query(&ops, native, format, width, height, pitch, &layout) &&
                j72_m5_fits_backing(&layout, lseek(native->data[0], 0, SEEK_END));
    }
    dlclose(lib);
    return valid ? 1 : 0;
}
