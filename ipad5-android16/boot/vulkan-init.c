// Query the pinned Android Vulkan HAL. Optional offscreen render test, no display modeset.
#include <dlfcn.h>
#include <hardware/hwvulkan.h>
#include <stdio.h>
#include <string.h>
#ifdef TEST_SYNC
#include "vulkan-sync.h"
#endif
#ifdef TEST_OFFSCREEN
#include "vulkan-offscreen.h"
#endif

int main(void) {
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
    VkInstanceCreateInfo info = {.sType = VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO};
#ifdef TEST_SYNC
    VkApplicationInfo app = {.sType = VK_STRUCTURE_TYPE_APPLICATION_INFO,
        .apiVersion = VK_API_VERSION_1_1};
    info.pApplicationInfo = &app;
#endif
    VkInstance instance;
    VkResult result = dev->CreateInstance(&info, NULL, &instance);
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
    result = enumerate(instance, &count, &gpu);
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
