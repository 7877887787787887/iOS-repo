/* Experimental Android 16 provider using the declared allocator/mapper HAL.
 * This is not deployed on the device; see the accompanying VM tests. */
#include <android/binder_manager.h>
#include <android/hardware/graphics/mapper/IMapper.h>
#include <aidl/android/hardware/graphics/allocator/IAllocator.h>
#include <dlfcn.h>
#include <cstring>
#include <memory>
#include <mutex>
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

struct MapperState {
    ndk::SpAIBinder binder;
    std::shared_ptr<IAllocator> allocator;
    void *library = nullptr;
    AIMapper *mapper = nullptr;
    ~MapperState() { if (library) dlclose(library); }
};
static std::mutex mapper_mutex;
static std::shared_ptr<MapperState> cached_mapper;

extern "C" __attribute__((visibility("default")))
int j72_pvr_mapper5_query(const native_handle_t *native, uint32_t format,
                          uint32_t width, uint32_t height, uint64_t pitch)
{
    constexpr char service[] = "android.hardware.graphics.allocator.IAllocator/default";
    char ready[PROP_VALUE_MAX] = {};
    if (!native || access("/dev/binder", F_OK) != 0 ||
        __system_property_get("servicemanager.ready", ready) <= 0 || std::strcmp(ready, "true"))
        return 0;

    std::shared_ptr<MapperState> state;
    {
        std::lock_guard<std::mutex> lock(mapper_mutex);
        /* isAlive alone can remain true after a remote process dies when the
         * client has not registered a death recipient. Ping to observe death
         * before using the cached mapper. This synchronous call can block if
         * the remote process is hung; the path remains experimental. */
        if (cached_mapper && (!AIBinder_isAlive(cached_mapper->binder.get()) ||
                              AIBinder_ping(cached_mapper->binder.get()) != STATUS_OK))
            cached_mapper.reset();
        if (!cached_mapper) {
            if (!AServiceManager_isDeclared(service)) return 0;
            ndk::SpAIBinder binder(AServiceManager_checkService(service));
            if (!binder.get()) return 0;
            auto allocator = IAllocator::fromBinder(binder);
            if (!allocator) return 0;
            int32_t version = 0;
            std::string suffix;
            if (!allocator->getInterfaceVersion(&version).isOk() || version < 2 ||
                !allocator->getIMapperLibrarySuffix(&suffix).isOk() ||
                suffix.empty() || suffix.size() > 64)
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
            if (!load || load(&mapper) != AIMAPPER_ERROR_NONE || !mapper ||
                mapper->version != AIMAPPER_VERSION_5 || !mapper->v5.importBuffer ||
                !mapper->v5.getStandardMetadata || !mapper->v5.freeBuffer) {
                dlclose(lib);
                return 0;
            }
            auto candidate = std::make_shared<MapperState>();
            candidate->binder = binder;
            candidate->allocator = allocator;
            candidate->library = lib;
            candidate->mapper = mapper;
            cached_mapper = std::move(candidate);
        }
        state = cached_mapper;
    }

    j72_m5_ops ops{state->mapper, import_buffer, metadata, free_buffer};
    j72_m5_layout layout{};
    return j72_m5_query(&ops, native, format, width, height, pitch, &layout) ? 1 : 0;
}
