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
#ifdef J72_M5_TIMING
#include <android/log.h>
#endif
#include "pvr-mapper5-adapter.h"
#ifdef J72_M5_GRACE
#include "pvr-mapper5-wait.h"
#endif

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
#ifdef J72_M5_TIMING
    bool first = false;
#endif
#ifdef J72_M5_TRACE
    int delay_us = 0;
#endif
    std::shared_ptr<MapperState> state;
};

struct MapperResolver {
    std::mutex mutex;
    std::condition_variable work;
    std::deque<std::shared_ptr<ResolveRequest>> queue;
    std::shared_ptr<MapperState> cached; /* worker thread only */
#ifdef J72_M5_GRACE
    J72MapperWait wait_policy; /* under mutex */
#endif
#if defined(J72_M5_COLD_START) || defined(J72_M5_TIMING)
    bool submitted = false; /* under mutex, never reset on failure or binder loss */
#endif
#ifdef J72_M5_WARM_DELAY_US
    bool injected = false; /* disposable VM only, under mutex */
#endif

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
#ifdef J72_M5_DELAY
            /* Controlled startup delay in disposable guests only. */
            if (request->first) usleep(75000);
#endif
#ifdef J72_M5_WARM_DELAY_US
            if (request->delay_us) usleep(request->delay_us);
#endif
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

#ifdef J72_M5_TRACE
    std::shared_ptr<MapperState> resolve(uint32_t format, uint32_t width,
                                         uint32_t height, uint64_t pitch) {
#else
    std::shared_ptr<MapperState> resolve() {
#endif
        auto request = std::make_shared<ResolveRequest>();
        std::unique_lock<std::mutex> lock(mutex);
        queue.erase(std::remove_if(queue.begin(), queue.end(),
                                   [](const auto &item) { return item->cancelled; }), queue.end());
        if (queue.size() >= 32) return {};
        int limit_ms = 50;
#if defined(J72_M5_COLD_START) || defined(J72_M5_TIMING)
        const bool first = !submitted;
        submitted = true;
#endif
#ifdef J72_M5_COLD_START
        /* Only the first lookup pays for Binder discovery and loading the
         * mapper DSO. A stalled allocator must not extend subsequent waits. */
        if (first) limit_ms = 150;
#endif
#ifdef J72_M5_TIMING
        request->first = first;
#ifdef J72_M5_WARM_DELAY_US
        /* Reproduce a late worker on the first padded RGBA import only.
         * No synthetic delay in the untimed build or the bad pitch case. */
        if (!first && !injected && format == 0x34324241u && width == 1233 &&
            height == 48 && pitch == 5120) {
            request->delay_us = J72_M5_WARM_DELAY_US;
            injected = true;
        }
#endif
#endif
#if defined(J72_M5_TIMING) || defined(J72_M5_GRACE)
        const auto start = std::chrono::steady_clock::now();
#endif
        queue.push_back(request);
        work.notify_one();
#ifdef J72_M5_GRACE
        // A single late worker can still return a fresh, verified state. Wait
        // on this request only, with an absolute cap including the first wait.
        const bool eligible = wait_policy.begin();
        auto ready = [&] { return request->complete; };
        bool completed = request->done.wait_until(
            lock, start + std::chrono::milliseconds(limit_ms), ready);
        if (!completed && !first &&
            wait_policy.extend(eligible, start, std::chrono::steady_clock::now())) {
            limit_ms = J72MapperWait::cap.count();
            completed = request->done.wait_until(lock, start + J72MapperWait::cap, ready);
        }
        wait_policy.finish(completed && request->state);
#else
        const bool completed = request->done.wait_for(lock, std::chrono::milliseconds(limit_ms),
                                                      [&] { return request->complete; });
#endif
        if (!completed)
            request->cancelled = true;
#ifdef J72_M5_TIMING
        lock.unlock();
#ifdef J72_M5_TRACE
        const auto elapsed = std::chrono::duration_cast<std::chrono::microseconds>(
            std::chrono::steady_clock::now() - start).count();
        __android_log_print(ANDROID_LOG_INFO, "J72M5Trace",
            "fourcc=%08x width=%u height=%u pitch=%llu first=%d delay_us=%d "
            "limit_ms=%d elapsed_us=%lld result=%s", format, width, height,
            static_cast<unsigned long long>(pitch), first, request->delay_us, limit_ms,
            static_cast<long long>(elapsed),
            !completed ? "timeout" : request->state ? "resolved" : "unavailable");
#endif
        if (first || !completed || !request->state) {
            const auto us = std::chrono::duration_cast<std::chrono::microseconds>(
                std::chrono::steady_clock::now() - start).count();
            __android_log_print(ANDROID_LOG_INFO, "J72M5Time",
                "first=%d limit_ms=%d elapsed_us=%lld result=%s", first, limit_ms,
                static_cast<long long>(us),
                !completed ? "timeout" : request->state ? "resolved" : "unavailable");
        }
#endif
        if (!completed) return {};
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
#ifdef J72_M5_TRACE
    auto state = resolver->resolve(format, width, height, pitch);
#else
    auto state = resolver->resolve();
#endif
    if (!state) return 0;
    j72_m5_ops ops{state->mapper, import_buffer, metadata, free_buffer};
    j72_m5_layout layout{};
    if (!j72_m5_query(&ops, native, format, width, height, pitch, &layout)) return 0;
    return j72_m5_fits_backing(&layout, lseek(native->data[0], 0, SEEK_END)) ? 1 : 0;
}
