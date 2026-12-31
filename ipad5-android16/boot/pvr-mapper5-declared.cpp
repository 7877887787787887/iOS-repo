/* Experimental Android 16 provider using the declared allocator/mapper HAL.
 * This is not deployed on the device; see the accompanying VM tests. */
#include <android/binder_manager.h>
#include <android/hardware/graphics/mapper/IMapper.h>
#include <aidl/android/hardware/graphics/allocator/IAllocator.h>
#include <dlfcn.h>
#include <cstring>
#include <string>
#include <sys/system_properties.h>
#include <unistd.h>
#include "pvr-mapper5-adapter.h"

using aidl::android::hardware::graphics::allocator::IAllocator;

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
    constexpr char service[] = "android.hardware.graphics.allocator.IAllocator/default";
    char ready[PROP_VALUE_MAX] = {};
    if (!native || access("/dev/binder", F_OK) != 0 ||
        __system_property_get("servicemanager.ready", ready) <= 0 || std::strcmp(ready, "true") ||
        !AServiceManager_isDeclared(service)) return 0;
    /* Do not hold the graphics thread indefinitely while a service starts. */
    ndk::SpAIBinder binder(AServiceManager_checkService(service));
    if (!binder.get()) return 0;
    auto allocator = IAllocator::fromBinder(binder);
    if (!allocator) return 0;
    int32_t version = 0;
    std::string suffix;
    if (!allocator->getInterfaceVersion(&version).isOk() || version < 2 ||
        !allocator->getIMapperLibrarySuffix(&suffix).isOk() || suffix.empty() || suffix.size() > 64)
        return 0;
    for (unsigned char c : suffix) {
        if (!((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') ||
              (c >= '0' && c <= '9') || c == '_' || c == '-' || c == '.')) return 0;
    }
    void *lib = AServiceManager_openDeclaredPassthroughHal("mapper", suffix.c_str(),
                                                            RTLD_NOW | RTLD_LOCAL);
    if (!lib) return 0;
    auto load = reinterpret_cast<AIMapper_Error (*)(AIMapper **)>(dlsym(lib, "AIMapper_loadIMapper"));
    AIMapper *mapper = nullptr;
    bool valid = false;
    if (load && load(&mapper) == AIMAPPER_ERROR_NONE && mapper &&
        mapper->version == AIMAPPER_VERSION_5 && mapper->v5.importBuffer &&
        mapper->v5.getStandardMetadata && mapper->v5.freeBuffer) {
        j72_m5_ops ops{mapper, import_buffer, metadata, free_buffer};
        j72_m5_layout layout{};
        valid = j72_m5_query(&ops, native, format, width, height, pitch, &layout);
    }
    dlclose(lib);
    return valid ? 1 : 0;
}
