/* Disposable VM only. Use Mesa's real image layout code and Android's real
 * allocator. Only GPU memory registration and destruction use the test winsys. */
#include <android/log.h>
#ifdef J72_VM_BIND
#include "pvr-ahb-vm-bind.inc"
#endif
/* Preserve trial 613's compiled source locations in Mesa diagnostics. */
#line 4
static int
j72_vm_image_case(struct pvr_device *device, uint32_t width, uint32_t height,
                  uint32_t format, VkFormat vk_format)
{
   AHardwareBuffer_Desc desc = {
      .width = width, .height = height, .layers = 1, .format = format,
      .usage = AHARDWAREBUFFER_USAGE_GPU_SAMPLED_IMAGE |
               AHARDWAREBUFFER_USAGE_GPU_FRAMEBUFFER,
   };
   struct AHardwareBuffer *buffer = NULL;
   if (AHardwareBuffer_allocate(&desc, &buffer) || !buffer)
      return 10;
   int stage = 11;
   VkDevice dev = pvr_device_to_handle(device);
   VkImage handle = VK_NULL_HANDLE;
   VkDeviceMemory memory = VK_NULL_HANDLE;
   AHardwareBuffer_describe(buffer, &desc);
   const native_handle_t *native = AHardwareBuffer_getNativeHandle(buffer);
   if (!native || native->numFds < 1 || native->data[0] < 0 ||
       desc.width != width || desc.height != height || desc.format != format ||
       desc.stride < width || desc.stride > UINT32_MAX / 4)
      goto done;
   off_t size = lseek(native->data[0], 0, SEEK_END);
   if (size <= 0 || (uint64_t)size < (uint64_t)desc.stride * 4 * height)
      goto done;
   VkExternalMemoryImageCreateInfo ext = {
      .sType = VK_STRUCTURE_TYPE_EXTERNAL_MEMORY_IMAGE_CREATE_INFO,
      .handleTypes = VK_EXTERNAL_MEMORY_HANDLE_TYPE_ANDROID_HARDWARE_BUFFER_BIT_ANDROID,
   };
   VkImageCreateInfo create = {
      .sType = VK_STRUCTURE_TYPE_IMAGE_CREATE_INFO, .pNext = &ext,
      .imageType = VK_IMAGE_TYPE_2D, .format = vk_format,
      .extent = {width, height, 1}, .arrayLayers = 1, .mipLevels = 1,
      .samples = VK_SAMPLE_COUNT_1_BIT, .tiling = VK_IMAGE_TILING_LINEAR,
      .usage = VK_IMAGE_USAGE_SAMPLED_BIT | VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT,
   };
   stage = 12;
   if (pvr_CreateImage(dev, &create, NULL, &handle) != VK_SUCCESS || !handle)
      goto done;
   PVR_FROM_HANDLE(pvr_image, image, handle);
   VkMemoryDedicatedAllocateInfo dedicated = {
      .sType = VK_STRUCTURE_TYPE_MEMORY_DEDICATED_ALLOCATE_INFO, .image = handle,
   };
   VkImportAndroidHardwareBufferInfoANDROID import = {
      .sType = VK_STRUCTURE_TYPE_IMPORT_ANDROID_HARDWARE_BUFFER_INFO_ANDROID,
      .pNext = &dedicated, .buffer = buffer,
   };
   VkMemoryAllocateInfo info = {
      .sType = VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO, .pNext = &import,
      .allocationSize = (uint64_t)size, .memoryTypeIndex = 0,
   };
   struct j72_vm_winsys *ws = (struct j72_vm_winsys *)device->ws;
   ws->expected_fd = native->data[0];
   const unsigned before = ws->imports;
   const uint32_t pitch = image->mip_levels[0].pitch;
   VkResult result = pvr_AllocateMemory(dev, &info, NULL, &memory);
   stage = 13;
   if (result == VK_SUCCESS && memory && ws->imports == before + 1 &&
       image->vk.extent.width == width && image->vk.extent.height == height &&
       pitch == desc.stride * 4 && image->physical_extent.width == desc.stride &&
       image->size == (uint64_t)pitch * height) {
      PVR_FROM_HANDLE(pvr_device_memory, allocation, memory);
      free_memory(device, allocation, NULL);
      memory = VK_NULL_HANDLE;
      /* A padded import still has to reject a mismatched row stride. */
      image->mip_levels[0].pitch = pitch - 4;
      VkResult bad = pvr_AllocateMemory(dev, &info, NULL, &memory);
      image->mip_levels[0].pitch = pitch;
      stage = bad == VK_ERROR_INVALID_EXTERNAL_HANDLE && !memory &&
              ws->imports == before + 1 && ws->destroys == ws->imports &&
              !device->pdevice->heap_used && fcntl(native->data[0], F_GETFD) >= 0 ? 0 : 14;
   }
#ifdef J72_VM_BIND
   if (!stage)
      stage = j72_vm_bind_cases(device, &create, &desc, buffer);
#endif
#line 76
   __android_log_print(ANDROID_LOG_INFO, "J72PvrPitch",
                       "format=%u width=%u height=%u ahb=%u image=%u result=%d stage=%d",
                       format, width, height, desc.stride * 4, pitch, (int)result, stage);
done:
   if (memory) {
      PVR_FROM_HANDLE(pvr_device_memory, allocation, memory);
      free_memory(device, allocation, NULL);
   }
   if (handle) pvr_DestroyImage(dev, handle, NULL);
   AHardwareBuffer_release(buffer);
   return stage;
}

static int j72_vm_images(struct pvr_device *device)
{
   static const uint32_t sizes[][2] = {{1536,48}, {1233,48}, {1536,2048}};
   int failure = 0;
   for (unsigned i = 0; i < 3; i++) {
      for (unsigned bgra = 0; bgra < 2; bgra++) {
         int result = j72_vm_image_case(device, sizes[i][0], sizes[i][1],
            bgra ? AHARDWAREBUFFER_FORMAT_B8G8R8A8_UNORM : AHARDWAREBUFFER_FORMAT_R8G8B8A8_UNORM,
            bgra ? VK_FORMAT_B8G8R8A8_UNORM : VK_FORMAT_R8G8B8A8_UNORM);
         if (result && !failure) failure = result;
      }
   }
   return failure;
}
