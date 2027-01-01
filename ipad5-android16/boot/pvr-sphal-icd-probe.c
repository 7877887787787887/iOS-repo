/* VM-only full-Android SP-HAL loader check. Does not access a physical GPU. */
#include <android/log.h>
#include <dlfcn.h>
#include <fcntl.h>
#include <hardware/hardware.h>
#include <hardware/hwvulkan.h>
#include <stdint.h>
#include <string.h>
#include <unistd.h>

int main(void)
{
    char domain[128] = {0};
    int context_fd = open("/proc/self/attr/current", O_RDONLY | O_CLOEXEC);
    ssize_t count = context_fd < 0 ? -1 : read(context_fd, domain, sizeof(domain) - 1);
    if (context_fd >= 0) close(context_fd);
    if (count <= 0) return 9;
    while (count > 0 && (domain[count - 1] == '\n' || domain[count - 1] == '\0')) domain[--count] = '\0';
    if (strcmp(domain, "u:r:surfaceflinger:s0")) return 10;
    int config_fd = open("/linkerconfig/ld.config.txt", O_RDONLY | O_CLOEXEC);
    if (config_fd < 0) return 11;
    close(config_fd);
    void *support = dlopen("libvndksupport.so", RTLD_NOW | RTLD_LOCAL);
    typedef void *(*load_fn)(const char *, int);
    typedef int (*unload_fn)(void *);
    typedef void *(*namespace_fn)(const char *);
    load_fn load = support ? (load_fn)dlsym(support, "android_load_sphal_library") : NULL;
    unload_fn unload = support ? (unload_fn)dlsym(support, "android_unload_sphal_library") : NULL;
    namespace_fn get_namespace = support ? (namespace_fn)dlsym(support, "android_get_exported_namespace") : NULL;
    if (!load || !unload || !get_namespace || !get_namespace("sphal")) {
        __android_log_write(ANDROID_LOG_ERROR, "J72PvrSphal", "FAIL SPHAL namespace"); return 1;
    }
    void *library = load("/vendor/lib64/hw/vulkan.j72s.so", RTLD_NOW | RTLD_LOCAL);
    if (!library) {
        __android_log_print(ANDROID_LOG_ERROR, "J72PvrSphal", "FAIL HAL load: %s", dlerror()); return 2;
    }
    struct hwvulkan_module_t *module = dlsym(library, "HMI");
    if (!module || module->common.tag != HARDWARE_MODULE_TAG || !module->common.methods ||
        !module->common.methods->open) return 3;
    struct hw_device_t *common = NULL;
    if (module->common.methods->open(&module->common, HWVULKAN_DEVICE_0, &common) || !common) return 4;
    hwvulkan_device_t *device = (hwvulkan_device_t *)common;
    uint32_t extensions = 0;
    if (device->EnumerateInstanceExtensionProperties(NULL, &extensions, NULL) != VK_SUCCESS) return 5;
    VkApplicationInfo app = { .sType = VK_STRUCTURE_TYPE_APPLICATION_INFO, .apiVersion = VK_API_VERSION_1_0 };
    VkInstanceCreateInfo info = { .sType = VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO, .pApplicationInfo = &app };
    VkInstance instance = VK_NULL_HANDLE;
    if (device->CreateInstance(&info, NULL, &instance) != VK_SUCCESS || !instance) return 6;
    PFN_vkEnumeratePhysicalDevices enumerate = (PFN_vkEnumeratePhysicalDevices)
        device->GetInstanceProcAddr(instance, "vkEnumeratePhysicalDevices");
    PFN_vkDestroyInstance destroy = (PFN_vkDestroyInstance)
        device->GetInstanceProcAddr(instance, "vkDestroyInstance");
    if (!enumerate || !destroy) return 7;
    uint32_t physical = 0;
    VkResult status = enumerate(instance, &physical, NULL);
    destroy(instance, NULL);
    if (status != VK_SUCCESS || physical != 0 || common->close(common) || unload(library)) return 8;
    dlclose(support);
    __android_log_print(ANDROID_LOG_INFO, "J72PvrSphal",
                        "PASS experimental ICD SPHAL instance extensions=%u physical=0 domain=surfaceflinger linkerconfig=present", extensions);
    return 0;
}
