// Probe the unprotected RenderEngine sync-fd requirements on the Android HAL.
#include <unistd.h>
#define VK_LOAD(f) PFN_vk##f f = (PFN_vk##f)get(instance, "vk" #f); if (!f) { fprintf(stderr, "Missing vk%s\n", #f); return 10; }
#define VK_TRY(op) do { VkResult r = (op); if (r != VK_SUCCESS) { fprintf(stderr, "%s: %d\n", #op, r); goto done; } } while (0)

static int sync_probe(PFN_vkGetInstanceProcAddr get, VkInstance instance, VkPhysicalDevice gpu) {
    VK_LOAD(GetPhysicalDeviceProperties)
    VK_LOAD(GetPhysicalDeviceExternalSemaphoreProperties)
    VK_LOAD(GetPhysicalDeviceQueueFamilyProperties)
    VK_LOAD(EnumerateDeviceExtensionProperties)
    VK_LOAD(CreateDevice)
    VK_LOAD(GetDeviceProcAddr)
    VK_LOAD(DestroyDevice)
#ifndef TEST_RENDERENGINE
    VK_LOAD(GetDeviceQueue)
#endif
    VK_LOAD(CreateSemaphore)
    VK_LOAD(DestroySemaphore)
    VK_LOAD(CreateFence)
    VK_LOAD(DestroyFence)
    VK_LOAD(QueueSubmit)
    VK_LOAD(WaitForFences)
    VkPhysicalDeviceProperties props;
    GetPhysicalDeviceProperties(gpu, &props);
    const VkExternalSemaphoreHandleTypeFlagBits type = VK_EXTERNAL_SEMAPHORE_HANDLE_TYPE_SYNC_FD_BIT;
    const uint32_t needed = VK_EXTERNAL_SEMAPHORE_FEATURE_EXPORTABLE_BIT |
                            VK_EXTERNAL_SEMAPHORE_FEATURE_IMPORTABLE_BIT;
    VkPhysicalDeviceExternalSemaphoreInfo query = {
        .sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_EXTERNAL_SEMAPHORE_INFO, .handleType = type};
    VkExternalSemaphoreProperties caps = {.sType = VK_STRUCTURE_TYPE_EXTERNAL_SEMAPHORE_PROPERTIES};
    GetPhysicalDeviceExternalSemaphoreProperties(gpu, &query, &caps);
    VkExtensionProperties extensions[512];
    uint32_t n = 512;
    if (EnumerateDeviceExtensionProperties(gpu, NULL, &n, extensions) != VK_SUCCESS) return 11;
    const char *extension = VK_KHR_EXTERNAL_SEMAPHORE_FD_EXTENSION_NAME;
    uint32_t version = 0;
    for (uint32_t i = 0; i < n; ++i)
        if (!strcmp(extensions[i].extensionName, extension)) version = extensions[i].specVersion;
    fprintf(stderr, "API %u.%u semaphore_fd v%u exportFromImported=%#x compatible=%#x features=%#x\n",
        VK_VERSION_MAJOR(props.apiVersion), VK_VERSION_MINOR(props.apiVersion), version,
        caps.exportFromImportedHandleTypes, caps.compatibleHandleTypes, caps.externalSemaphoreFeatures);
    if (props.apiVersion < VK_API_VERSION_1_1 || !version ||
        !(caps.exportFromImportedHandleTypes & type) || !(caps.compatibleHandleTypes & type) ||
        (caps.externalSemaphoreFeatures & needed) != needed) return 12;
#ifdef TEST_RENDERENGINE
    // Exercise the non-protected Android 16 VulkanInterface device setup.
    VK_LOAD(GetPhysicalDeviceFeatures2)
    VK_LOAD(GetPhysicalDeviceQueueFamilyProperties2)
    VK_LOAD(GetPhysicalDeviceProperties2)
    VkPhysicalDeviceProperties2 properties = {.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_PROPERTIES_2};
    GetPhysicalDeviceProperties2(gpu, &properties);
    if (properties.properties.apiVersion != props.apiVersion) return 31;
    const char *names[512];
    uint32_t global = 0, fault = 0, ahb = 0;
    for (uint32_t i = 0; i < n; ++i) {
        names[i] = extensions[i].extensionName;
        if (!strcmp(names[i], VK_EXT_GLOBAL_PRIORITY_EXTENSION_NAME)) global = extensions[i].specVersion;
        if (!strcmp(names[i], VK_EXT_DEVICE_FAULT_EXTENSION_NAME)) fault = extensions[i].specVersion;
        if (!strcmp(names[i], "VK_ANDROID_external_memory_android_hardware_buffer"))
            ahb = extensions[i].specVersion;
    }
    VkQueueFamilyProperties2 queues[32] = {0};
    VkQueueFamilyGlobalPriorityPropertiesEXT priorities[32] = {0};
    uint32_t families = 0;
    GetPhysicalDeviceQueueFamilyProperties2(gpu, &families, NULL);
    if (!families || families > 32) return 32;
    for (uint32_t i = 0; i < families; ++i) {
        queues[i].sType = VK_STRUCTURE_TYPE_QUEUE_FAMILY_PROPERTIES_2;
        priorities[i].sType = VK_STRUCTURE_TYPE_QUEUE_FAMILY_GLOBAL_PRIORITY_PROPERTIES_EXT;
        queues[i].pNext = &priorities[i];
    }
    GetPhysicalDeviceQueueFamilyProperties2(gpu, &families, queues);
    uint32_t family = 0;
    while (family < families && !(queues[family].queueFamilyProperties.queueFlags & VK_QUEUE_GRAPHICS_BIT))
        ++family;
    if (family == families) return 13;
    VkDeviceQueueGlobalPriorityCreateInfoEXT high = {
        .sType = VK_STRUCTURE_TYPE_DEVICE_QUEUE_GLOBAL_PRIORITY_CREATE_INFO_EXT,
        .globalPriority = VK_QUEUE_GLOBAL_PRIORITY_MEDIUM_KHR};
    if (priorities[family].priorityCount > VK_MAX_GLOBAL_PRIORITY_SIZE_KHR) return 33;
    for (uint32_t i = 0; i < priorities[family].priorityCount; ++i)
        if (priorities[family].priorities[i] > high.globalPriority)
            high.globalPriority = priorities[family].priorities[i];
    VkPhysicalDeviceFaultFeaturesEXT faults = {.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_FAULT_FEATURES_EXT};
    VkPhysicalDeviceSamplerYcbcrConversionFeatures yuv = {
        .sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_SAMPLER_YCBCR_CONVERSION_FEATURES,
        .pNext = fault ? &faults : NULL};
    VkPhysicalDeviceFeatures2 features = {
        .sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_FEATURES_2, .pNext = &yuv};
    GetPhysicalDeviceFeatures2(gpu, &features);
    features.features.robustBufferAccess = VK_FALSE;
    fprintf(stderr, "Device extensions %u AHB v%u YCbCr %u fault v%u priority v%u family %u\n",
        n, ahb, yuv.samplerYcbcrConversion, fault, global, family);
    VK_LOAD(GetPhysicalDeviceImageFormatProperties2)
    for (int i = 0; i < 2; ++i) {
        VkPhysicalDeviceExternalImageFormatInfo external = {
            .sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_EXTERNAL_IMAGE_FORMAT_INFO,
            .handleType = VK_EXTERNAL_MEMORY_HANDLE_TYPE_DMA_BUF_BIT_EXT};
        VkPhysicalDeviceImageFormatInfo2 query2 = {
            .sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_IMAGE_FORMAT_INFO_2,
            .pNext = &external, .format = i ? VK_FORMAT_B8G8R8A8_UNORM : VK_FORMAT_R8G8B8A8_UNORM,
            .type = VK_IMAGE_TYPE_2D, .tiling = VK_IMAGE_TILING_LINEAR,
            .usage = VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT | VK_IMAGE_USAGE_SAMPLED_BIT |
                     VK_IMAGE_USAGE_TRANSFER_SRC_BIT | VK_IMAGE_USAGE_TRANSFER_DST_BIT};
        VkExternalImageFormatProperties extProps = {.sType = VK_STRUCTURE_TYPE_EXTERNAL_IMAGE_FORMAT_PROPERTIES};
        VkImageFormatProperties2 imageProps = {
            .sType = VK_STRUCTURE_TYPE_IMAGE_FORMAT_PROPERTIES_2, .pNext = &extProps};
        VkResult result = GetPhysicalDeviceImageFormatProperties2(gpu, &query2, &imageProps);
        fprintf(stderr, "Linear DMA-BUF %s result %d features %#x max %ux%u\n",
            i ? "BGRA" : "RGBA", result, extProps.externalMemoryProperties.externalMemoryFeatures,
            imageProps.imageFormatProperties.maxExtent.width, imageProps.imageFormatProperties.maxExtent.height);
    }
    const float priority = 0.0f;
    VkDeviceQueueCreateInfo qi = {.sType = VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO,
        .pNext = global >= 2 ? &high : NULL, .queueFamilyIndex = family,
        .queueCount = 1, .pQueuePriorities = &priority};
    VkDeviceCreateInfo di = {.sType = VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO,
        .pNext = &features, .queueCreateInfoCount = 1, .pQueueCreateInfos = &qi,
        .enabledExtensionCount = n, .ppEnabledExtensionNames = names};
#else
    VkQueueFamilyProperties queues[32];
    n = 32;
    GetPhysicalDeviceQueueFamilyProperties(gpu, &n, queues);
    uint32_t family = 0;
    while (family < n && !(queues[family].queueFlags & VK_QUEUE_GRAPHICS_BIT)) ++family;
    if (family == n) return 13;
    const float priority = 0.5f;
    VkDeviceQueueCreateInfo qi = {.sType = VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO,
        .queueFamilyIndex = family, .queueCount = 1, .pQueuePriorities = &priority};
    VkDeviceCreateInfo di = {.sType = VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO,
        .queueCreateInfoCount = 1, .pQueueCreateInfos = &qi, .enabledExtensionCount = 1,
        .ppEnabledExtensionNames = &extension};
#endif
    VkDevice device = VK_NULL_HANDLE;
    VkSemaphore source = VK_NULL_HANDLE, dest = VK_NULL_HANDLE;
    VkFence fence = VK_NULL_HANDLE;
    VkQueue queue;
    int fd = -1, status = 14;
    VK_TRY(CreateDevice(gpu, &di, NULL, &device));
    PFN_vkGetSemaphoreFdKHR export_fd = (PFN_vkGetSemaphoreFdKHR)GetDeviceProcAddr(device, "vkGetSemaphoreFdKHR");
    PFN_vkImportSemaphoreFdKHR import_fd = (PFN_vkImportSemaphoreFdKHR)GetDeviceProcAddr(device, "vkImportSemaphoreFdKHR");
    if (!export_fd || !import_fd) goto done;
#ifdef TEST_RENDERENGINE
    PFN_vkGetDeviceQueue2 queue2 = (PFN_vkGetDeviceQueue2)GetDeviceProcAddr(device, "vkGetDeviceQueue2");
    if (!queue2 || !GetDeviceProcAddr(device, "vkDeviceWaitIdle") ||
        !GetDeviceProcAddr(device, "vkDestroyDevice") ||
        !GetDeviceProcAddr(device, "vkCreateSemaphore") ||
        !GetDeviceProcAddr(device, "vkDestroySemaphore")) return 34;
    VkDeviceQueueInfo2 q = {.sType = VK_STRUCTURE_TYPE_DEVICE_QUEUE_INFO_2, .queueFamilyIndex = family};
    queue = VK_NULL_HANDLE;
    queue2(device, &q, &queue);
    if (!queue) return 35;
    fprintf(stderr, "Android hardware buffer properties function %s\n",
            GetDeviceProcAddr(device, "vkGetAndroidHardwareBufferPropertiesANDROID") ? "present" : "absent");
    puts("PASS RenderEngine unprotected Vulkan device and queue");
#else
    GetDeviceQueue(device, family, 0, &queue);
#endif
    VkExportSemaphoreCreateInfo ex = {.sType = VK_STRUCTURE_TYPE_EXPORT_SEMAPHORE_CREATE_INFO, .handleTypes = type};
    VkSemaphoreCreateInfo si = {.sType = VK_STRUCTURE_TYPE_SEMAPHORE_CREATE_INFO, .pNext = &ex};
    VK_TRY(CreateSemaphore(device, &si, NULL, &source));
    si.pNext = NULL;
    VK_TRY(CreateSemaphore(device, &si, NULL, &dest));
    VkFenceCreateInfo fi = {.sType = VK_STRUCTURE_TYPE_FENCE_CREATE_INFO};
    VK_TRY(CreateFence(device, &fi, NULL, &fence));
    VkSubmitInfo signal = {.sType = VK_STRUCTURE_TYPE_SUBMIT_INFO, .signalSemaphoreCount = 1,
        .pSignalSemaphores = &source};
    VK_TRY(QueueSubmit(queue, 1, &signal, VK_NULL_HANDLE));
    VkSemaphoreGetFdInfoKHR out = {.sType = VK_STRUCTURE_TYPE_SEMAPHORE_GET_FD_INFO_KHR,
        .semaphore = source, .handleType = type};
    VK_TRY(export_fd(device, &out, &fd));
    if (fd < 0) { fprintf(stderr, "Already signalled sentinel, no descriptor transfer proven\n"); goto done; }
    VkImportSemaphoreFdInfoKHR in = {.sType = VK_STRUCTURE_TYPE_IMPORT_SEMAPHORE_FD_INFO_KHR,
        .semaphore = dest, .handleType = type, .flags = VK_SEMAPHORE_IMPORT_TEMPORARY_BIT, .fd = fd};
    VK_TRY(import_fd(device, &in));
    fd = -1;
    VkPipelineStageFlags stage = VK_PIPELINE_STAGE_ALL_COMMANDS_BIT;
    VkSubmitInfo wait = {.sType = VK_STRUCTURE_TYPE_SUBMIT_INFO, .waitSemaphoreCount = 1,
        .pWaitSemaphores = &dest, .pWaitDstStageMask = &stage};
    VK_TRY(QueueSubmit(queue, 1, &wait, fence));
    VK_TRY(WaitForFences(device, 1, &fence, VK_TRUE, 2000000000ULL));
    status = 0;
    puts("PASS Android Vulkan sync fd export import and queue wait");
done:
    if (fd >= 0) close(fd);
    // Never destroy a semaphore still referenced by an outstanding submission.
    if (status && device) _exit(status);
    if (fence) DestroyFence(device, fence, NULL);
    if (dest) DestroySemaphore(device, dest, NULL);
    if (source) DestroySemaphore(device, source, NULL);
    if (device) DestroyDevice(device, NULL);
    return status;
}
