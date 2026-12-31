/* Experimental Android Vulkan HAL bridge for the private Mesa 25 build.
 * It does not implement Android hardware-buffer support.
 */
#include <errno.h>
#include <stdlib.h>
#include <string.h>
#include <hardware/hardware.h>
#include <hardware/hwvulkan.h>

extern VKAPI_ATTR PFN_vkVoidFunction VKAPI_CALL
vk_icdGetInstanceProcAddr(VkInstance instance, const char *name);

static int bridge_close(struct hw_device_t *device)
{
    if (!device) return -EINVAL;
    free(device);
    return 0;
}

static int bridge_open(const struct hw_module_t *module, const char *name,
                       struct hw_device_t **result)
{
    if (!module || !name || !result || strcmp(name, HWVULKAN_DEVICE_0))
        return -EINVAL;
    *result = NULL;
    PFN_vkEnumerateInstanceExtensionProperties enumerate =
        (PFN_vkEnumerateInstanceExtensionProperties)
        vk_icdGetInstanceProcAddr(VK_NULL_HANDLE, "vkEnumerateInstanceExtensionProperties");
    PFN_vkCreateInstance create = (PFN_vkCreateInstance)
        vk_icdGetInstanceProcAddr(VK_NULL_HANDLE, "vkCreateInstance");
    PFN_vkGetInstanceProcAddr get = (PFN_vkGetInstanceProcAddr)
        vk_icdGetInstanceProcAddr(VK_NULL_HANDLE, "vkGetInstanceProcAddr");
    if (!enumerate || !create || !get) return -ENOSYS;
    hwvulkan_device_t *device = calloc(1, sizeof(*device));
    if (!device) return -ENOMEM;
    device->common.tag = HARDWARE_DEVICE_TAG;
    device->common.version = HWVULKAN_DEVICE_API_VERSION_0_1;
    device->common.module = (struct hw_module_t *)module;
    device->common.close = bridge_close;
    device->EnumerateInstanceExtensionProperties = enumerate;
    device->CreateInstance = create;
    device->GetInstanceProcAddr = get;
    *result = &device->common;
    return 0;
}

static struct hw_module_methods_t bridge_methods = { .open = bridge_open };

__attribute__((visibility("default"))) struct hwvulkan_module_t HAL_MODULE_INFO_SYM = {
    .common = {
        .tag = HARDWARE_MODULE_TAG,
        .module_api_version = HWVULKAN_MODULE_API_VERSION_0_1,
        .hal_api_version = HARDWARE_HAL_API_VERSION,
        .id = HWVULKAN_HARDWARE_MODULE_ID,
        .name = "Experimental Mesa PowerVR Vulkan bridge",
        .author = "J72t development",
        .methods = &bridge_methods,
    },
};
