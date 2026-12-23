/* SPDX-License-Identifier: Apache-2.0 */
/* Explicit, offscreen test. Never opens the display framebuffer or changes brightness. */
#ifndef VK_USE_PLATFORM_ANDROID_KHR
#define VK_USE_PLATFORM_ANDROID_KHR 1
#endif
#include <android/hardware_buffer.h>
#include <stdlib.h>
#include <string.h>
#include <sys/system_properties.h>
#include <unistd.h>
#include <vulkan/vulkan.h>
#include "pixels.h"

enum { BGRA_8888 = 5 }; /* Android graphics.common PixelFormat::BGRA_8888 */
#define REQUIRE(test) do { if (!(test)) { \
    fprintf(stderr, "J72t display check failed at line %d (%s)\n", __LINE__, #test); \
    exit(1); } } while (0)
#define OK(call) do { int rc_ = (call); if (rc_ != 0) { \
    fprintf(stderr, "%s returned %d at line %d\n", #call, rc_, __LINE__); \
    exit(1); } } while (0)

static bool property_is(const char *name, const char *expected) {
    char value[PROP_VALUE_MAX] = {0};
    return __system_property_get(name, value) > 0 && strcmp(value, expected) == 0;
}

static const char *const extensions[] = {
    VK_ANDROID_EXTERNAL_MEMORY_ANDROID_HARDWARE_BUFFER_EXTENSION_NAME,
    VK_EXT_QUEUE_FAMILY_FOREIGN_EXTENSION_NAME,
    VK_KHR_EXTERNAL_SEMAPHORE_FD_EXTENSION_NAME,
};

static uint32_t check_device(VkPhysicalDevice gpu) {
    VkPhysicalDeviceProperties properties;
    vkGetPhysicalDeviceProperties(gpu, &properties);
    printf("GPU %s vendor %#x API %u.%u\n", properties.deviceName, properties.vendorID,
           VK_VERSION_MAJOR(properties.apiVersion), VK_VERSION_MINOR(properties.apiVersion));
    REQUIRE(properties.deviceType == VK_PHYSICAL_DEVICE_TYPE_INTEGRATED_GPU);
    REQUIRE(properties.vendorID == 0x1010 && strstr(properties.deviceName, "PowerVR"));
    REQUIRE(properties.apiVersion >= VK_API_VERSION_1_1);
    uint32_t n = 0;
    OK(vkEnumerateDeviceExtensionProperties(gpu, NULL, &n, NULL));
    REQUIRE(n && n <= 4096);
    VkExtensionProperties *available = calloc(n, sizeof(*available));
    REQUIRE(available);
    OK(vkEnumerateDeviceExtensionProperties(gpu, NULL, &n, available));
    for (size_t i = 0; i < sizeof(extensions) / sizeof(*extensions); ++i) {
        uint32_t j = 0;
        while (j < n && strcmp(extensions[i], available[j].extensionName)) ++j;
        if (j == n) fprintf(stderr, "Missing required extension %s\n", extensions[i]);
        REQUIRE(j != n);
    }
    free(available);
    const VkExternalSemaphoreHandleTypeFlagBits sync = VK_EXTERNAL_SEMAPHORE_HANDLE_TYPE_SYNC_FD_BIT;
    const VkPhysicalDeviceExternalSemaphoreInfo info = {
        .sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_EXTERNAL_SEMAPHORE_INFO, .handleType = sync,
    };
    VkExternalSemaphoreProperties props = {.sType = VK_STRUCTURE_TYPE_EXTERNAL_SEMAPHORE_PROPERTIES};
    vkGetPhysicalDeviceExternalSemaphoreProperties(gpu, &info, &props);
    /* Same sync FD capabilities checked by Android 16's Vulkan RenderEngine. */
    REQUIRE(props.exportFromImportedHandleTypes & sync);
    REQUIRE(props.compatibleHandleTypes & sync);
    REQUIRE(props.externalSemaphoreFeatures & VK_EXTERNAL_SEMAPHORE_FEATURE_EXPORTABLE_BIT);
    REQUIRE(props.externalSemaphoreFeatures & VK_EXTERNAL_SEMAPHORE_FEATURE_IMPORTABLE_BIT);
    vkGetPhysicalDeviceQueueFamilyProperties(gpu, &n, NULL);
    REQUIRE(n && n <= 256);
    VkQueueFamilyProperties *families = calloc(n, sizeof(*families));
    REQUIRE(families);
    vkGetPhysicalDeviceQueueFamilyProperties(gpu, &n, families);
    uint32_t family = 0;
    while (family < n && !(families[family].queueFlags & VK_QUEUE_GRAPHICS_BIT)) ++family;
    free(families);
    REQUIRE(family < n);
    return family;
}

static void run_case(VkPhysicalDevice gpu, VkDevice dev, uint32_t family, uint32_t android_format,
                     uint32_t width, uint32_t height) {
    printf("Testing Android format %u at %ux%u\n", android_format, width, height);
    const bool bgra = android_format == BGRA_8888;
    const VkFormat format = bgra ? VK_FORMAT_B8G8R8A8_UNORM : VK_FORMAT_R8G8B8A8_UNORM;
    const VkExternalMemoryHandleTypeFlagBits handle =
        VK_EXTERNAL_MEMORY_HANDLE_TYPE_ANDROID_HARDWARE_BUFFER_BIT_ANDROID;
    const VkImageUsageFlags usage = VK_IMAGE_USAGE_SAMPLED_BIT |
        VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT | VK_IMAGE_USAGE_TRANSFER_DST_BIT;
    const VkPhysicalDeviceExternalImageFormatInfo ext = {
        .sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_EXTERNAL_IMAGE_FORMAT_INFO, .handleType = handle,
    };
    const VkPhysicalDeviceImageFormatInfo2 query = {
        .sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_IMAGE_FORMAT_INFO_2, .pNext = &ext,
        .format = format, .type = VK_IMAGE_TYPE_2D, .tiling = VK_IMAGE_TILING_OPTIMAL, .usage = usage,
    };
    VkExternalImageFormatProperties support = {.sType = VK_STRUCTURE_TYPE_EXTERNAL_IMAGE_FORMAT_PROPERTIES};
    VkImageFormatProperties2 limits = {.sType = VK_STRUCTURE_TYPE_IMAGE_FORMAT_PROPERTIES_2, .pNext = &support};
    OK(vkGetPhysicalDeviceImageFormatProperties2(gpu, &query, &limits));
    REQUIRE(support.externalMemoryProperties.externalMemoryFeatures & VK_EXTERNAL_MEMORY_FEATURE_IMPORTABLE_BIT);
    REQUIRE(limits.imageFormatProperties.maxExtent.width >= width &&
            limits.imageFormatProperties.maxExtent.height >= height);
    const AHardwareBuffer_Desc desc = {
        .width = width, .height = height, .layers = 1, .format = android_format,
        .usage = AHARDWAREBUFFER_USAGE_GPU_SAMPLED_IMAGE | AHARDWAREBUFFER_USAGE_GPU_FRAMEBUFFER |
                 AHARDWAREBUFFER_USAGE_COMPOSER_OVERLAY | AHARDWAREBUFFER_USAGE_CPU_READ_RARELY,
    };
    AHardwareBuffer *buffer = NULL;
    OK(AHardwareBuffer_allocate(&desc, &buffer));
    AHardwareBuffer_Desc actual = {0};
    AHardwareBuffer_describe(buffer, &actual);
    REQUIRE(actual.width == width && actual.height == height && actual.layers == 1);
    REQUIRE(actual.format == android_format && actual.stride >= width);
    REQUIRE((actual.usage & desc.usage) == desc.usage);
    if (bgra) REQUIRE((actual.stride % 16) == 0);
    PFN_vkGetAndroidHardwareBufferPropertiesANDROID describe =
        (PFN_vkGetAndroidHardwareBufferPropertiesANDROID)vkGetDeviceProcAddr(
            dev, "vkGetAndroidHardwareBufferPropertiesANDROID");
    REQUIRE(describe);
    VkAndroidHardwareBufferFormatPropertiesANDROID fmt = {
        .sType = VK_STRUCTURE_TYPE_ANDROID_HARDWARE_BUFFER_FORMAT_PROPERTIES_ANDROID,
    };
    VkAndroidHardwareBufferPropertiesANDROID props = {
        .sType = VK_STRUCTURE_TYPE_ANDROID_HARDWARE_BUFFER_PROPERTIES_ANDROID, .pNext = &fmt,
    };
    OK(describe(dev, buffer, &props));
    REQUIRE(fmt.format == format && props.memoryTypeBits != 0);
    REQUIRE(props.allocationSize >= (VkDeviceSize)actual.stride * height * 4);
    const VkExternalMemoryImageCreateInfo external = {
        .sType = VK_STRUCTURE_TYPE_EXTERNAL_MEMORY_IMAGE_CREATE_INFO, .handleTypes = handle,
    };
    const VkImageCreateInfo image_info = {
        .sType = VK_STRUCTURE_TYPE_IMAGE_CREATE_INFO, .pNext = &external, .imageType = VK_IMAGE_TYPE_2D,
        .format = format, .extent = {width, height, 1}, .mipLevels = 1, .arrayLayers = 1,
        .samples = VK_SAMPLE_COUNT_1_BIT, .tiling = VK_IMAGE_TILING_OPTIMAL, .usage = usage,
        .sharingMode = VK_SHARING_MODE_EXCLUSIVE, .initialLayout = VK_IMAGE_LAYOUT_UNDEFINED,
    };
    VkImage image;
    OK(vkCreateImage(dev, &image_info, NULL, &image));
    const VkImportAndroidHardwareBufferInfoANDROID import = {
        .sType = VK_STRUCTURE_TYPE_IMPORT_ANDROID_HARDWARE_BUFFER_INFO_ANDROID, .buffer = buffer,
    };
    const VkMemoryDedicatedAllocateInfo dedicated = {
        .sType = VK_STRUCTURE_TYPE_MEMORY_DEDICATED_ALLOCATE_INFO, .pNext = &import, .image = image,
    };
    const VkMemoryAllocateInfo allocation = {
        .sType = VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO, .pNext = &dedicated,
        .allocationSize = props.allocationSize, .memoryTypeIndex = (uint32_t)__builtin_ctz(props.memoryTypeBits),
    };
    VkDeviceMemory memory;
    OK(vkAllocateMemory(dev, &allocation, NULL, &memory));
    OK(vkBindImageMemory(dev, image, memory, 0));
    VkCommandPool pool;
    const VkCommandPoolCreateInfo pool_info = {
        .sType = VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO, .queueFamilyIndex = family,
    };
    OK(vkCreateCommandPool(dev, &pool_info, NULL, &pool));
    VkCommandBuffer cmd;
    const VkCommandBufferAllocateInfo cmd_info = {
        .sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO, .commandPool = pool,
        .level = VK_COMMAND_BUFFER_LEVEL_PRIMARY, .commandBufferCount = 1,
    };
    OK(vkAllocateCommandBuffers(dev, &cmd_info, &cmd));
    const VkCommandBufferBeginInfo begin = {
        .sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO,
        .flags = VK_COMMAND_BUFFER_USAGE_ONE_TIME_SUBMIT_BIT,
    };
    OK(vkBeginCommandBuffer(cmd, &begin));
    VkImageMemoryBarrier barrier = {
        .sType = VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER, .image = image,
        .subresourceRange = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 1},
        .oldLayout = VK_IMAGE_LAYOUT_UNDEFINED, .newLayout = VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL,
        .srcQueueFamilyIndex = VK_QUEUE_FAMILY_FOREIGN_EXT, .dstQueueFamilyIndex = family,
        .dstAccessMask = VK_ACCESS_TRANSFER_WRITE_BIT,
    };
    vkCmdPipelineBarrier(cmd, VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT, VK_PIPELINE_STAGE_TRANSFER_BIT,
                         0, 0, NULL, 0, NULL, 1, &barrier);
    const VkClearColorValue red = {.float32 = {1, 0, 0, 1}};
    vkCmdClearColorImage(cmd, image, barrier.newLayout, &red, 1, &barrier.subresourceRange);
    barrier.srcQueueFamilyIndex = family;
    barrier.dstQueueFamilyIndex = VK_QUEUE_FAMILY_FOREIGN_EXT;
    barrier.oldLayout = barrier.newLayout;
    barrier.newLayout = VK_IMAGE_LAYOUT_GENERAL;
    barrier.srcAccessMask = VK_ACCESS_TRANSFER_WRITE_BIT;
    barrier.dstAccessMask = 0;
    vkCmdPipelineBarrier(cmd, VK_PIPELINE_STAGE_TRANSFER_BIT, VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT,
                         0, 0, NULL, 0, NULL, 1, &barrier);
    OK(vkEndCommandBuffer(cmd));
    VkQueue queue;
    vkGetDeviceQueue(dev, family, 0, &queue);
    /* Exercise the actual sync FD route after the ownership transfer. */
    const VkExportSemaphoreCreateInfo export_info = {
        .sType = VK_STRUCTURE_TYPE_EXPORT_SEMAPHORE_CREATE_INFO,
        .handleTypes = VK_EXTERNAL_SEMAPHORE_HANDLE_TYPE_SYNC_FD_BIT,
    };
    VkSemaphoreCreateInfo semaphore = {
        .sType = VK_STRUCTURE_TYPE_SEMAPHORE_CREATE_INFO, .pNext = &export_info,
    };
    VkSemaphore signal, imported;
    OK(vkCreateSemaphore(dev, &semaphore, NULL, &signal));
    semaphore.pNext = NULL;
    OK(vkCreateSemaphore(dev, &semaphore, NULL, &imported));
    PFN_vkGetSemaphoreFdKHR get_fd =
        (PFN_vkGetSemaphoreFdKHR)vkGetDeviceProcAddr(dev, "vkGetSemaphoreFdKHR");
    PFN_vkImportSemaphoreFdKHR import_fd =
        (PFN_vkImportSemaphoreFdKHR)vkGetDeviceProcAddr(dev, "vkImportSemaphoreFdKHR");
    REQUIRE(get_fd && import_fd);
    const VkSubmitInfo submit = {
        .sType = VK_STRUCTURE_TYPE_SUBMIT_INFO, .commandBufferCount = 1, .pCommandBuffers = &cmd,
        .signalSemaphoreCount = 1, .pSignalSemaphores = &signal,
    };
    const VkFenceCreateInfo fence_info = {.sType = VK_STRUCTURE_TYPE_FENCE_CREATE_INFO};
    VkFence fence;
    OK(vkCreateFence(dev, &fence_info, NULL, &fence));
    OK(vkQueueSubmit(queue, 1, &submit, VK_NULL_HANDLE));
    const VkSemaphoreGetFdInfoKHR get_info = {
        .sType = VK_STRUCTURE_TYPE_SEMAPHORE_GET_FD_INFO_KHR, .semaphore = signal,
        .handleType = VK_EXTERNAL_SEMAPHORE_HANDLE_TYPE_SYNC_FD_BIT,
    };
    int fd = -1;
    OK(get_fd(dev, &get_info, &fd));
    /* A signaled sync FD can be -1. A successful import consumes a real FD. */
    const VkImportSemaphoreFdInfoKHR import_info = {
        .sType = VK_STRUCTURE_TYPE_IMPORT_SEMAPHORE_FD_INFO_KHR, .semaphore = imported,
        .handleType = VK_EXTERNAL_SEMAPHORE_HANDLE_TYPE_SYNC_FD_BIT,
        .flags = VK_SEMAPHORE_IMPORT_TEMPORARY_BIT, .fd = fd,
    };
    OK(import_fd(dev, &import_info));
    const VkPipelineStageFlags stage = VK_PIPELINE_STAGE_ALL_COMMANDS_BIT;
    const VkSubmitInfo wait = {
        .sType = VK_STRUCTURE_TYPE_SUBMIT_INFO, .waitSemaphoreCount = 1,
        .pWaitSemaphores = &imported, .pWaitDstStageMask = &stage,
    };
    OK(vkQueueSubmit(queue, 1, &wait, fence));
    OK(vkWaitForFences(dev, 1, &fence, VK_TRUE, UINT64_C(5000000000)));
    void *pixels = NULL;
    OK(AHardwareBuffer_lock(buffer, AHARDWAREBUFFER_USAGE_CPU_READ_RARELY, -1, NULL, &pixels));
    const bool match = check_pixels(pixels, width, height, actual.stride, bgra,
                                    android_format == AHARDWAREBUFFER_FORMAT_R8G8B8X8_UNORM);
    OK(AHardwareBuffer_unlock(buffer, NULL));
    vkDestroyFence(dev, fence, NULL);
    vkDestroySemaphore(dev, imported, NULL);
    vkDestroySemaphore(dev, signal, NULL);
    vkDestroyCommandPool(dev, pool, NULL);
    vkDestroyImage(dev, image, NULL);
    vkFreeMemory(dev, memory, NULL);
    AHardwareBuffer_release(buffer);
    REQUIRE(match);
    printf("Matched %ux%u pixels at stride %u\n", width, height, actual.stride);
}

int main(int argc, char **argv) {
    setvbuf(stdout, NULL, _IONBF, 0);
    const char *mode = argc == 2 ? argv[1] : "all";
    const bool all = strcmp(mode, "all") == 0;
    const bool rgba = all || strcmp(mode, "rgba") == 0;
    const bool rgbx = all || strcmp(mode, "rgbx") == 0;
    const bool bgra = all || strcmp(mode, "bgra") == 0;
    if (argc > 2 || !(rgba || rgbx || bgra)) {
        fputs("Usage: j72t-display-probe [all|rgba|rgbx|bgra]\n", stderr);
        return 2;
    }
    alarm(30);
    REQUIRE(property_is("ro.product.vendor.device", "j72t-port"));
    REQUIRE(property_is("ro.board.platform", "s8003"));
    REQUIRE(property_is("ro.hardware.vulkan", "j72s"));
    REQUIRE(property_is("ro.surface_flinger.default_composition_pixel_format", "5"));
    const VkApplicationInfo app = {
        .sType = VK_STRUCTURE_TYPE_APPLICATION_INFO, .pApplicationName = "J72t display test",
        .apiVersion = VK_API_VERSION_1_1,
    };
    const VkInstanceCreateInfo info = {.sType = VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO, .pApplicationInfo = &app};
    VkInstance instance;
    OK(vkCreateInstance(&info, NULL, &instance));
    uint32_t count = 1;
    VkPhysicalDevice gpu;
    OK(vkEnumeratePhysicalDevices(instance, &count, &gpu));
    REQUIRE(count == 1);
    const uint32_t family = check_device(gpu);
    const float priority = 1.0f;
    const VkDeviceQueueCreateInfo queues = {
        .sType = VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO, .queueFamilyIndex = family,
        .queueCount = 1, .pQueuePriorities = &priority,
    };
    const VkDeviceCreateInfo config = {
        .sType = VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO, .queueCreateInfoCount = 1,
        .pQueueCreateInfos = &queues, .enabledExtensionCount = sizeof(extensions) / sizeof(*extensions),
        .ppEnabledExtensionNames = extensions,
    };
    VkDevice device;
    OK(vkCreateDevice(gpu, &config, NULL, &device));
    if (bgra) run_case(gpu, device, family, BGRA_8888, 1536, 2048);
    if (rgba) run_case(gpu, device, family, AHARDWAREBUFFER_FORMAT_R8G8B8A8_UNORM, 67, 53);
    if (rgbx) run_case(gpu, device, family, AHARDWAREBUFFER_FORMAT_R8G8B8X8_UNORM, 67, 53);
    vkDestroyDevice(device, NULL);
    vkDestroyInstance(instance, NULL);
    printf("J72t %s import, Vulkan clear, sync FD and readback passed. Panel untested.\n", mode);
    return 0;
}
