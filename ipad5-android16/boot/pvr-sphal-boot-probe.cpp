/* VM-only probe for the system process -> SP-HAL library namespace boundary. */
#include <android/hardware_buffer.h>
#include <vndk/hardware_buffer.h>
#include <android/log.h>
#include <dlfcn.h>
#include <cstdint>

int main() {
    AHardwareBuffer_Desc desc{};
    desc.width = 128; desc.height = 128; desc.layers = 1;
    desc.format = AHARDWAREBUFFER_FORMAT_R8G8B8A8_UNORM;
    desc.usage = AHARDWAREBUFFER_USAGE_GPU_SAMPLED_IMAGE | AHARDWAREBUFFER_USAGE_GPU_COLOR_OUTPUT;
    AHardwareBuffer *buffer = nullptr;
    if (AHardwareBuffer_allocate(&desc, &buffer) || !buffer) {
        __android_log_write(ANDROID_LOG_ERROR, "J72Sphal", "FAIL AHardwareBuffer allocation"); return 1;
    }
    AHardwareBuffer_describe(buffer, &desc);
    const native_handle_t *native = AHardwareBuffer_getNativeHandle(buffer);
    void *support = dlopen("libvndksupport.so", RTLD_NOW | RTLD_LOCAL);
    using Load = void *(*)(const char *, int);
    using Unload = int (*)(void *);
    using GetNamespace = void *(*)(const char *);
    using Query = int (*)(const native_handle_t *, uint32_t, uint32_t, uint32_t, uint64_t);
    auto load = support ? reinterpret_cast<Load>(dlsym(support, "android_load_sphal_library")) : nullptr;
    auto unload = support ? reinterpret_cast<Unload>(dlsym(support, "android_unload_sphal_library")) : nullptr;
    auto get_namespace = support ? reinterpret_cast<GetNamespace>(dlsym(support, "android_get_exported_namespace")) : nullptr;
    if (!get_namespace || !get_namespace("sphal")) {
        __android_log_write(ANDROID_LOG_ERROR, "J72Sphal", "FAIL sphal namespace unavailable");
        if (support) dlclose(support);
        AHardwareBuffer_release(buffer);
        return 4;
    }
    void *provider = load ? load("libj72t_mapper5.so", RTLD_NOW | RTLD_LOCAL | RTLD_NODELETE) : nullptr;
    auto query = provider ? reinterpret_cast<Query>(dlsym(provider, "j72_pvr_mapper5_query")) : nullptr;
    if (!query || !native || !desc.stride) {
        __android_log_print(ANDROID_LOG_ERROR, "J72Sphal", "FAIL provider or buffer: %s", dlerror());
        if (provider && unload) unload(provider);
        if (support) dlclose(support);
        AHardwareBuffer_release(buffer);
        return 2;
    }
    const uint32_t abgr8888 = UINT32_C(0x34324241);
    uint64_t pitch = static_cast<uint64_t>(desc.stride) * 4;
    bool valid = query(native, abgr8888, desc.width, desc.height, pitch) == 1 &&
                 query(native, abgr8888, desc.width, desc.height, pitch + 4) == 0;
    if (unload) unload(provider);
    dlclose(support);
    AHardwareBuffer_release(buffer);
    if (!valid) { __android_log_write(ANDROID_LOG_ERROR, "J72Sphal", "FAIL mapper query"); return 3; }
    __android_log_write(ANDROID_LOG_INFO, "J72Sphal", "PASS real AHB and declared mapper via SPHAL namespace");
    return 0;
}
