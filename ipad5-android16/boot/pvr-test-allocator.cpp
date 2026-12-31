/* VM-only test double for Android service discovery. Never install. */
#include <aidl/android/hardware/graphics/allocator/BnAllocator.h>
#include <android/binder_manager.h>
#include <dlfcn.h>
#include <cstdlib>
#include <cstring>
#include <memory>
#include <sys/system_properties.h>
#include <unistd.h>

using namespace aidl::android::hardware::graphics::allocator;
static bool test_mode(const char *value) {
    const char *mode = std::getenv("J72_FAKE_MAPPER_CASE");
    return mode && !std::strcmp(mode, value);
}
static unsigned service_lookups, ready_reads;
extern "C" __attribute__((visibility("default")))
int __system_property_get(const char *name, char *value) {
    if (name && !std::strcmp(name, "servicemanager.ready")) {
        if (test_mode("not-ready") || (test_mode("ready-once") && ready_reads++ > 0)) {
            value[0] = '\0'; return 0;
        }
        std::memcpy(value, "true", 5); return 4;
    }
    auto real = reinterpret_cast<int (*)(const char *, char *)>(dlsym(RTLD_NEXT, "__system_property_get"));
    return real ? real(name, value) : 0;
}
class FakeAllocator final : public BnAllocator {
public:
    ndk::ScopedAStatus allocate(const std::vector<uint8_t>&, int32_t, AllocationResult*) override {
        return ndk::ScopedAStatus::fromExceptionCode(EX_UNSUPPORTED_OPERATION);
    }
    ndk::ScopedAStatus allocate2(const BufferDescriptorInfo&, int32_t, AllocationResult*) override {
        return ndk::ScopedAStatus::fromExceptionCode(EX_UNSUPPORTED_OPERATION);
    }
    ndk::ScopedAStatus isSupported(const BufferDescriptorInfo&, bool*) override {
        return ndk::ScopedAStatus::fromExceptionCode(EX_UNSUPPORTED_OPERATION);
    }
    ndk::ScopedAStatus getIMapperLibrarySuffix(std::string *out) override {
        if (test_mode("suffix-error")) return ndk::ScopedAStatus::fromExceptionCode(EX_UNSUPPORTED_OPERATION);
        *out = test_mode("bad-suffix") ? "../not-a-mapper" : "minigbm";
        return ndk::ScopedAStatus::ok();
    }
};

extern "C" __attribute__((visibility("default")))
int access(const char *path, int mode) {
    if (path && !std::strcmp(path, "/dev/binder") && mode == F_OK) return 0;
    auto real = reinterpret_cast<int (*)(const char *, int)>(dlsym(RTLD_NEXT, "access"));
    return real ? real(path, mode) : -1;
}
extern "C" __attribute__((visibility("default")))
bool AServiceManager_isDeclared(const char *name) {
    return !test_mode("undeclared") && name && !std::strcmp(name, "android.hardware.graphics.allocator.IAllocator/default");
}
extern "C" __attribute__((visibility("default")))
AIBinder *AServiceManager_checkService(const char *name) {
    if (!AServiceManager_isDeclared(name) || test_mode("missing-service")) return nullptr;
    if (test_mode("service-dies") && service_lookups++ > 0) return nullptr;
    static auto allocator = ndk::SharedRefBase::make<FakeAllocator>();
    ndk::SpAIBinder binder = allocator->asBinder();
    if (!binder.get()) return nullptr;
    AIBinder_incStrong(binder.get());
    return binder.get();
}
extern "C" __attribute__((visibility("default")))
bool AIBinder_isAlive(const AIBinder *binder) {
    if (test_mode("service-dies")) return false;
    auto real = reinterpret_cast<bool (*)(const AIBinder *)>(dlsym(RTLD_NEXT, "AIBinder_isAlive"));
    return real && real(binder);
}
extern "C" __attribute__((visibility("default")))
void *AServiceManager_openDeclaredPassthroughHal(const char *type, const char *suffix, int flags) {
    if (test_mode("missing-mapper") || !type || !suffix || std::strcmp(type, "mapper") || std::strcmp(suffix, "minigbm")) return nullptr;
    return dlopen("/vendor/lib64/hw/mapper.minigbm.so", flags);
}
