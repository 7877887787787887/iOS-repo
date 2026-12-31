/* Private guest-only loader smoke test. No GPU device is opened. */
#include <dlfcn.h>
#include <stdio.h>
#include <hardware/hardware.h>
#include <hardware/hwvulkan.h>

int main(void)
{
    void *handle = dlopen("/data/vulkan.j72s.so", RTLD_NOW | RTLD_LOCAL);
    if (!handle) { fprintf(stderr, "HAL dlopen: %s\n", dlerror()); return 1; }
    struct hwvulkan_module_t *module = dlsym(handle, "HMI");
    if (!module || module->common.tag != HARDWARE_MODULE_TAG || !module->common.methods ||
        !module->common.methods->open) return 2;
    struct hw_device_t *common = NULL;
    int rc = module->common.methods->open(&module->common, HWVULKAN_DEVICE_0, &common);
    if (rc || !common) { fprintf(stderr, "HAL open: %d\n", rc); return 3; }
    hwvulkan_device_t *device = (hwvulkan_device_t *)common;
    uint32_t count = 0;
    VkResult status = device->EnumerateInstanceExtensionProperties(NULL, &count, NULL);
    if (status != VK_SUCCESS) { fprintf(stderr, "HAL enumerate: %d\n", status); return 4; }
    printf("PASS experimental HAL opened and enumerated %u instance extensions\n", count);
    if (common->close(common)) return 5;
    if (dlclose(handle)) return 6;
    return 0;
}
