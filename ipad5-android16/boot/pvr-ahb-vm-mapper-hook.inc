
/* Test-only entry inserted into a disposable VM ICD. Never ship or install. */
__attribute__((visibility("default")))
int j72_pvr_vm_probe_layout(const native_handle_t *handle, uint32_t fourcc,
                            uint32_t width, uint32_t height, uint64_t pitch);
__attribute__((visibility("default")))
int j72_pvr_vm_probe_layout(const native_handle_t *handle, uint32_t fourcc,
                            uint32_t width, uint32_t height, uint64_t pitch)
{
   return pvr_try_mapper5_layout(handle, fourcc, width, height, pitch) ? 1 : 0;
}

/* This fake winsys validates host-side import logic, not GPU execution. */
struct j72_vm_winsys {
   struct pvr_winsys base;
   int expected_fd;
   unsigned imports;
   unsigned destroys;
};

static VkResult
j72_vm_import_fd(struct pvr_winsys *ws, int fd, struct pvr_winsys_bo **out)
{
   struct j72_vm_winsys *fake = (struct j72_vm_winsys *)ws;
   off_t size = lseek(fd, 0, SEEK_END);
   if (fd != fake->expected_fd || size <= 0)
      return VK_ERROR_INVALID_EXTERNAL_HANDLE;
   struct pvr_winsys_bo *bo = calloc(1, sizeof(*bo));
   if (!bo) return VK_ERROR_OUT_OF_HOST_MEMORY;
   bo->ws = ws;
   bo->size = (uint64_t)size;
   bo->is_imported = true;
   fake->imports++;
   *out = bo;
   return VK_SUCCESS;
}

static void
j72_vm_destroy_bo(struct pvr_winsys_bo *bo)
{
   struct j72_vm_winsys *fake = (struct j72_vm_winsys *)bo->ws;
   fake->destroys++;
   free(bo);
}

__attribute__((visibility("default")))
int j72_pvr_vm_probe_import(struct AHardwareBuffer *buffer);
__attribute__((visibility("default")))
int j72_pvr_vm_probe_import(struct AHardwareBuffer *buffer)
{
   if (!buffer) return 1;
   AHardwareBuffer_Desc desc = {0};
   AHardwareBuffer_describe(buffer, &desc);
   const native_handle_t *handle = AHardwareBuffer_getNativeHandle(buffer);
   if (!handle || handle->numFds < 1 || handle->data[0] < 0 ||
       desc.format != AHARDWAREBUFFER_FORMAT_R8G8B8A8_UNORM ||
       !desc.width || !desc.height || desc.stride > UINT32_MAX / 4) return 2;
   off_t size = lseek(handle->data[0], 0, SEEK_END);
   if (size <= 0 || (uint64_t)size < (uint64_t)desc.stride * 4 * desc.height) return 3;
   static const struct pvr_winsys_ops ops = {
      .buffer_create_from_fd = j72_vm_import_fd,
      .buffer_destroy = j72_vm_destroy_bo,
   };
   struct j72_vm_winsys ws = { .base = { .page_size = 16384, .render_fd = -1,
                                          .display_fd = -1, .ops = &ops },
                               .expected_fd = handle->data[0] };
   struct pvr_physical_device physical = {0};
   physical.memory.memoryTypeCount = 1;
   physical.memory.memoryHeapCount = 1;
   physical.memory.memoryHeaps[0].size = UINT64_C(1) << 40;
   struct pvr_device device = {0};
   device.vk.base.type = VK_OBJECT_TYPE_DEVICE;
   device.vk.alloc = *vk_default_allocator();
   device.pdevice = &physical;
   device.ws = &ws.base;
   struct pvr_image image = {0};
   image.vk.base.type = VK_OBJECT_TYPE_IMAGE;
   image.vk.base.device = &device.vk;
   image.vk.extent.width = desc.width;
   image.vk.extent.height = desc.height;
   image.vk.extent.depth = 1;
   image.vk.array_layers = 1;
   image.vk.mip_levels = 1;
   image.vk.samples = VK_SAMPLE_COUNT_1_BIT;
   image.vk.format = VK_FORMAT_R8G8B8A8_UNORM;
   image.vk.usage = VK_IMAGE_USAGE_SAMPLED_BIT | VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT;
   image.memlayout = PVR_MEMLAYOUT_LINEAR;
   image.mip_levels[0].pitch = desc.stride * 4;
   image.size = (uint64_t)desc.stride * 4 * desc.height;
   VkMemoryDedicatedAllocateInfo dedicated = {
      .sType = VK_STRUCTURE_TYPE_MEMORY_DEDICATED_ALLOCATE_INFO,
      .image = pvr_image_to_handle(&image),
   };
   VkImportAndroidHardwareBufferInfoANDROID import = {
      .sType = VK_STRUCTURE_TYPE_IMPORT_ANDROID_HARDWARE_BUFFER_INFO_ANDROID,
      .pNext = &dedicated,
      .buffer = buffer,
   };
   VkMemoryAllocateInfo info = { .sType = VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO,
                                  .pNext = &import, .allocationSize = (uint64_t)size,
                                  .memoryTypeIndex = 0 };
   VkDeviceMemory memory = VK_NULL_HANDLE;
   VkResult status = pvr_AllocateMemory(pvr_device_to_handle(&device), &info, NULL, &memory);
   if (status != VK_SUCCESS || memory == VK_NULL_HANDLE || ws.imports != 1) return 4;
   PVR_FROM_HANDLE(pvr_device_memory, allocated, memory);
   free_memory(&device, allocated, NULL);
   if (ws.destroys != 1 || physical.heap_used != 0 || fcntl(handle->data[0], F_GETFD) < 0) return 5;
   image.mip_levels[0].pitch += 4;
   memory = VK_NULL_HANDLE;
   status = pvr_AllocateMemory(pvr_device_to_handle(&device), &info, NULL, &memory);
   if (status != VK_ERROR_INVALID_EXTERNAL_HANDLE || memory != VK_NULL_HANDLE || ws.imports != 1) return 6;
   image.mip_levels[0].pitch -= 4;
   info.allocationSize--;
   status = pvr_AllocateMemory(pvr_device_to_handle(&device), &info, NULL, &memory);
   if (status != VK_ERROR_INVALID_EXTERNAL_HANDLE || memory != VK_NULL_HANDLE || ws.imports != 1) return 7;
   return 0;
}
