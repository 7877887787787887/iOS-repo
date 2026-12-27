// Query the pinned Android Vulkan HAL. Optional offscreen render test, no display modeset.
#include <dlfcn.h>
#include <hardware/hwvulkan.h>
#include <stdio.h>
#include <string.h>
#ifdef TEST_LOADER
#include <sys/system_properties.h>
static int has_driver(void) {
    FILE *maps = fopen("/proc/self/maps", "r");
    if (!maps) return -1;
    char line[512];
    int found = 0;
    while (fgets(line, sizeof(line), maps))
        if (strstr(line, " /vendor/lib64/hw/vulkan.j72s.so\n")) found = 1;
    fclose(maps);
    return found;
}
#endif
#ifdef TEST_SYNC
#include "vulkan-sync.h"
#endif
#ifdef TEST_OFFSCREEN
#include "vulkan-offscreen.h"
#endif

int main(void) {
#ifdef TEST_LOADER
    char name[PROP_VALUE_MAX] = {0};
    if (__system_property_get("ro.hardware.vulkan", name) <= 0) return 20;
    int missing = !strcmp(name, "missing_probe");
    if (!missing && strcmp(name, "j72s")) return 21;
    fprintf(stderr, "Bionic ro.hardware.vulkan=%s\n", name);
    if (has_driver() != 0) return 22;
    void *lib = dlopen("/system/lib64/libvulkan.so", RTLD_NOW | RTLD_LOCAL);
    if (!lib) { fprintf(stderr, "%s\n", dlerror()); return 23; }
    PFN_vkEnumerateInstanceVersion version = (PFN_vkEnumerateInstanceVersion)dlsym(lib, "vkEnumerateInstanceVersion");
    PFN_vkGetInstanceProcAddr get = (PFN_vkGetInstanceProcAddr)dlsym(lib, "vkGetInstanceProcAddr");
    PFN_vkCreateInstance create = (PFN_vkCreateInstance)dlsym(lib, "vkCreateInstance");
    if (!version || !create || !get) return 24;
    uint32_t api = 0;
    if (version(&api) != VK_SUCCESS) return 25;
    fprintf(stderr, "Android Vulkan loader API %u.%u\n", VK_VERSION_MAJOR(api), VK_VERSION_MINOR(api));
    if (!missing && api < VK_API_VERSION_1_1) return 26;
    hwvulkan_device_t loader = {.CreateInstance = create, .GetInstanceProcAddr = get};
    hwvulkan_device_t *dev = &loader;
#else
    void *lib = dlopen("/vendor/lib64/hw/vulkan.j72s.so", RTLD_NOW | RTLD_LOCAL);
    if (!lib) {
        fprintf(stderr, "%s\n", dlerror());
        return 1;
    }
    const hw_module_t *module = dlsym(lib, HAL_MODULE_INFO_SYM_AS_STR);
    if (!module || !module->id || strcmp(module->id, HWVULKAN_HARDWARE_MODULE_ID) ||
        !module->methods || !module->methods->open) return 2;
    hw_device_t *base = NULL;
    int rc = module->methods->open(module, HWVULKAN_DEVICE_0, &base);
    if (rc || !base) {
        fprintf(stderr, "Vulkan HAL open failed %d\n", rc);
        return 3;
    }
    hwvulkan_device_t *dev = (hwvulkan_device_t *)base;
    if (!dev->CreateInstance || !dev->GetInstanceProcAddr) return 4;
#endif
    VkInstanceCreateInfo info = {.sType = VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO};
#ifdef TEST_SYNC
    VkApplicationInfo app = {.sType = VK_STRUCTURE_TYPE_APPLICATION_INFO,
        .apiVersion = VK_API_VERSION_1_1};
    info.pApplicationInfo = &app;
#ifdef TEST_RENDERENGINE
    app.pApplicationName = "surfaceflinger";
    app.pEngineName = "android platform";
    VkExtensionProperties available[128];
    const char *names[128];
    uint32_t num = 128;
    PFN_vkEnumerateInstanceExtensionProperties list =
        (PFN_vkEnumerateInstanceExtensionProperties)get(NULL, "vkEnumerateInstanceExtensionProperties");
    if (!list || list(NULL, &num, available) != VK_SUCCESS) return 29;
    for (uint32_t i = 0; i < num; ++i) names[i] = available[i].extensionName;
    info.enabledExtensionCount = num;
    info.ppEnabledExtensionNames = names;
    fprintf(stderr, "RenderEngine instance extensions %u\n", num);
#endif
#endif
    VkInstance instance;
    VkResult result = dev->CreateInstance(&info, NULL, &instance);
#ifdef TEST_LOADER
    if (missing && result == VK_ERROR_INCOMPATIBLE_DRIVER && has_driver() == 0) {
        puts("PASS missing driver refused");
        return 0;
    }
#endif
    if (result != VK_SUCCESS) {
        fprintf(stderr, "Vulkan instance failed %d\n", result);
        return 5;
    }
    PFN_vkEnumeratePhysicalDevices enumerate = (PFN_vkEnumeratePhysicalDevices)
        dev->GetInstanceProcAddr(instance, "vkEnumeratePhysicalDevices");
    PFN_vkGetPhysicalDeviceProperties properties = (PFN_vkGetPhysicalDeviceProperties)
        dev->GetInstanceProcAddr(instance, "vkGetPhysicalDeviceProperties");
    PFN_vkDestroyInstance destroy = (PFN_vkDestroyInstance)
        dev->GetInstanceProcAddr(instance, "vkDestroyInstance");
    if (!enumerate || !properties || !destroy) return 6;
    uint32_t count = 1;
    VkPhysicalDevice gpu;
#ifdef TEST_RENDERENGINE
    if (!missing) {
        uint32_t found = 0;
        if (enumerate(instance, &found, NULL) != VK_SUCCESS || found != 1) return 30;
    }
#endif
    result = enumerate(instance, &count, &gpu);
#ifdef TEST_LOADER
    if (missing) {
        int rejected = result == VK_SUCCESS && !count && has_driver() == 0;
        destroy(instance, NULL);
        if (!rejected) return 27;
        puts("PASS missing driver refused");
        return 0;
    }
    if (has_driver() != 1) {
        destroy(instance, NULL);
        return 28;
    }
    puts("PASS Android loader selected staged PowerVR HAL");
#endif
    int status = 7;
    if (result == VK_SUCCESS && count == 1) {
        VkPhysicalDeviceProperties props;
        properties(gpu, &props);
        printf("Android Vulkan device %.255s\n", props.deviceName);
        if (strstr(props.deviceName, "PowerVR") && strstr(props.deviceName, "Apple A9"))
            status = 0;
    } else {
        fprintf(stderr, "Vulkan enumeration returned %d count %u\n", result, count);
    }
#ifdef TEST_OFFSCREEN
    if (status == 0) status = offscreen(dev->GetInstanceProcAddr, instance, gpu);
#endif
#ifdef TEST_SYNC
    if (!status) status = sync_probe(dev->GetInstanceProcAddr, instance, gpu);
#endif
    destroy(instance, NULL);
    return status;
}
