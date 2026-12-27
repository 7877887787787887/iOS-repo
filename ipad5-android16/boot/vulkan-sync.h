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
    VK_LOAD(GetDeviceQueue)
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
    VkDevice device = VK_NULL_HANDLE;
    VkSemaphore source = VK_NULL_HANDLE, dest = VK_NULL_HANDLE;
    VkFence fence = VK_NULL_HANDLE;
    VkQueue queue;
    int fd = -1, status = 14;
    VK_TRY(CreateDevice(gpu, &di, NULL, &device));
    PFN_vkGetSemaphoreFdKHR export_fd = (PFN_vkGetSemaphoreFdKHR)GetDeviceProcAddr(device, "vkGetSemaphoreFdKHR");
    PFN_vkImportSemaphoreFdKHR import_fd = (PFN_vkImportSemaphoreFdKHR)GetDeviceProcAddr(device, "vkImportSemaphoreFdKHR");
    if (!export_fd || !import_fd) goto done;
    GetDeviceQueue(device, family, 0, &queue);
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
