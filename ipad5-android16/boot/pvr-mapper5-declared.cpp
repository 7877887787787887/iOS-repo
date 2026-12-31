/* Experimental Android 16 provider using the declared allocator/mapper HAL.
 * This is not deployed on the device; see the accompanying VM tests. */
#include <android/binder_manager.h>
#include <android/hardware/graphics/mapper/IMapper.h>
#include <aidl/android/hardware/graphics/allocator/IAllocator.h>
#include <dlfcn.h>
#include <cstring>
#include <algorithm>
#include <chrono>
#include <condition_variable>
#include <deque>
#include <new>
#include <pthread.h>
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

/* All Binder operations run on one process-lifetime worker. The graphics
 * caller has a bounded wait; a permanently hung service consumes at most
 * one worker and later callers fail rather than spawning more threads.
 * This does not bound time spent inside the vendor mapper itself. */
struct ResolveRequest {
    std::condition_variable done;
    bool complete = false;
    bool cancelled = false;
    std::shared_ptr<MapperState> state;
};

struct MapperResolver {
    std::mutex mutex;
    std::condition_variable work;
    std::deque<std::shared_ptr<ResolveRequest>> queue;
    std::shared_ptr<MapperState> cached; /* worker thread only */

    std::shared_ptr<MapperState> resolve_on_worker() {
        constexpr char service[] = "android.hardware.graphics.allocator.IAllocator/default";
        if (cached && (!AIBinder_isAlive(cached->binder.get()) ||
                       AIBinder_ping(cached->binder.get()) != STATUS_OK))
            cached.reset();
        if (cached) return cached;
        if (!AServiceManager_isDeclared(service)) return {};
        ndk::SpAIBinder binder(AServiceManager_checkService(service));
        if (!binder.get()) return {};
        auto allocator = IAllocator::fromBinder(binder);
        if (!allocator) return {};
        int32_t version = 0;
        std::string suffix;
        if (!allocator->getInterfaceVersion(&version).isOk() || version < 2 ||
            !allocator->getIMapperLibrarySuffix(&suffix).isOk() ||
            suffix.empty() || suffix.size() > 64)
            return {};
        for (unsigned char c : suffix) {
            if (!((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') ||
                  (c >= '0' && c <= '9') || c == '_' || c == '-' || c == '.')) return {};
        }
        void *lib = AServiceManager_openDeclaredPassthroughHal("mapper", suffix.c_str(),
                                                                RTLD_NOW | RTLD_LOCAL);
        if (!lib) return {};
        auto load = reinterpret_cast<AIMapper_Error (*)(AIMapper **)>(dlsym(lib, "AIMapper_loadIMapper"));
        AIMapper *mapper = nullptr;
        if (!load || load(&mapper) != AIMAPPER_ERROR_NONE || !mapper ||
            mapper->version != AIMAPPER_VERSION_5 || !mapper->v5.importBuffer ||
            !mapper->v5.getStandardMetadata || !mapper->v5.freeBuffer) {
            dlclose(lib);
            return {};
        }
        auto candidate = std::make_shared<MapperState>();
        candidate->binder = binder;
        candidate->allocator = allocator;
        candidate->library = lib;
        candidate->mapper = mapper;
        cached = candidate;
        return candidate;
    }

    static void *thread_main(void *opaque) {
        auto *self = static_cast<MapperResolver *>(opaque);
        for (;;) {
            std::shared_ptr<ResolveRequest> request;
            {
                std::unique_lock<std::mutex> lock(self->mutex);
                self->work.wait(lock, [&] { return !self->queue.empty(); });
                request = self->queue.front();
                self->queue.pop_front();
                if (request->cancelled) continue;
            }
            auto result = self->resolve_on_worker();
            {
                std::lock_guard<std::mutex> lock(self->mutex);
                if (!request->cancelled) {
                    request->state = std::move(result);
                    request->complete = true;
                    request->done.notify_one();
                }
            }
        }
        return nullptr;
    }

    bool start() {
        pthread_attr_t attr;
        if (pthread_attr_init(&attr) != 0) return false;
        int status = pthread_attr_setdetachstate(&attr, PTHREAD_CREATE_DETACHED);
        pthread_t thread;
        if (!status) status = pthread_create(&thread, &attr, thread_main, this);
        pthread_attr_destroy(&attr);
        return status == 0;
    }

    std::shared_ptr<MapperState> resolve() {
        auto request = std::make_shared<ResolveRequest>();
        std::unique_lock<std::mutex> lock(mutex);
        queue.erase(std::remove_if(queue.begin(), queue.end(),
                                   [](const auto &item) { return item->cancelled; }), queue.end());
        if (queue.size() >= 32) return {};
        queue.push_back(request);
        work.notify_one();
        if (!request->done.wait_for(lock, std::chrono::milliseconds(50),
                                    [&] { return request->complete; })) {
            request->cancelled = true;
            return {};
        }
        return request->state;
    }
};

extern "C" __attribute__((visibility("default")))
int j72_pvr_mapper5_query(const native_handle_t *native, uint32_t format,
                          uint32_t width, uint32_t height, uint64_t pitch);

static MapperResolver *get_resolver() {
    static std::mutex init_mutex;
    static MapperResolver *resolver = nullptr;
    std::lock_guard<std::mutex> lock(init_mutex);
    if (resolver) return resolver;
    /* Keep this library mapped while its detached worker can execute. */
    Dl_info info{};
    if (!dladdr(reinterpret_cast<void *>(&j72_pvr_mapper5_query), &info) || !info.dli_fname)
        return nullptr;
    void *self = dlopen(info.dli_fname, RTLD_NOW | RTLD_LOCAL | RTLD_NOLOAD | RTLD_NODELETE);
    if (!self) return nullptr;
    auto *candidate = new (std::nothrow) MapperResolver;
    if (!candidate || !candidate->start()) {
        delete candidate;
        dlclose(self);
        return nullptr;
    }
    /* Intentional process-lifetime references: callbacks may be stuck in
     * Binder and must not access unloaded code or destroyed synchronization. */
    resolver = candidate;
    return resolver;
}

extern "C" __attribute__((visibility("default")))
int j72_pvr_mapper5_query(const native_handle_t *native, uint32_t format,
                          uint32_t width, uint32_t height, uint64_t pitch)
{
    char ready[PROP_VALUE_MAX] = {};
    if (!native || native->numFds < 1 || native->data[0] < 0 || access("/dev/binder", F_OK) != 0 ||
        __system_property_get("servicemanager.ready", ready) <= 0 || std::strcmp(ready, "true"))
        return 0;
    auto *resolver = get_resolver();
    if (!resolver) return 0;
    auto state = resolver->resolve();
    if (!state) return 0;
    j72_m5_ops ops{state->mapper, import_buffer, metadata, free_buffer};
    j72_m5_layout layout{};
    if (!j72_m5_query(&ops, native, format, width, height, pitch, &layout)) return 0;
    return j72_m5_fits_backing(&layout, lseek(native->data[0], 0, SEEK_END)) ? 1 : 0;
}
