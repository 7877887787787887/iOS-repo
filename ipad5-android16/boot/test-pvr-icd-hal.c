/* Host test for the experimental bridge. No GPU or device is opened. */
#include <assert.h>
#include "pvr-icd-hal.c"

static int available;
static void placeholder(void) { }

VKAPI_ATTR PFN_vkVoidFunction VKAPI_CALL
vk_icdGetInstanceProcAddr(VkInstance instance, const char *name)
{
    assert(instance == VK_NULL_HANDLE);
    assert(name);
    return available ? placeholder : NULL;
}

int main(void)
{
    struct hw_device_t *device = NULL;
    struct hw_module_t *module = &HAL_MODULE_INFO_SYM.common;
    assert(module->tag == HARDWARE_MODULE_TAG);
    assert(!strcmp(module->id, HWVULKAN_HARDWARE_MODULE_ID));
    assert(module->methods->open(module, "wrong", &device) == -EINVAL);
    assert(device == NULL);
    assert(module->methods->open(module, HWVULKAN_DEVICE_0, &device) == -ENOSYS);
    assert(device == NULL);
    available = 1;
    assert(module->methods->open(module, HWVULKAN_DEVICE_0, &device) == 0);
    assert(device && device->tag == HARDWARE_DEVICE_TAG && device->module == module);
    hwvulkan_device_t *vk = (hwvulkan_device_t *)device;
    assert(vk->CreateInstance && vk->EnumerateInstanceExtensionProperties && vk->GetInstanceProcAddr);
    assert(device->close(device) == 0);
    return 0;
}
