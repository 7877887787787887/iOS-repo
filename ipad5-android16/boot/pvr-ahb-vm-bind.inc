/* Disposable VM only. Exercise the real Mesa bind and export paths. Keep
 * both simulated VMAs in scope until destruction so that the control can
 * count repeated cleanup calls without accessing released storage. */
struct j72_vm_maps {
   struct pvr_winsys_heap heap;
   struct pvr_winsys_vma slot[2];
   uint64_t bytes;
   unsigned allocated, attempts, unmapped, freed;
   bool fail_second, invalid;
};

static VkResult
j72_vm_heap_alloc(struct pvr_winsys_heap *heap, uint64_t size, uint64_t alignment,
                  struct pvr_winsys_vma **out)
{
   struct j72_vm_maps *m = (struct j72_vm_maps *)heap;
   if (m->allocated >= 2 || size != m->bytes || alignment != 4096) {
      m->invalid = true;
      return VK_ERROR_OUT_OF_DEVICE_MEMORY;
   }
   struct pvr_winsys_vma *v = &m->slot[m->allocated++];
   v->heap = heap;
   v->size = ALIGN_POT(size, heap->page_size);
   v->dev_addr = PVR_DEV_ADDR((uint64_t)m->allocated << 28);
   *out = v;
   return VK_SUCCESS;
}

static VkResult
j72_vm_map(struct pvr_winsys_vma *v, struct pvr_winsys_bo *bo,
           uint64_t offset, uint64_t size, pvr_dev_addr_t *out)
{
   struct j72_vm_maps *m = (struct j72_vm_maps *)v->heap;
   if (!bo || !bo->is_imported || bo->ws != m->heap.ws || v->bo || offset ||
       size != m->bytes || size > bo->size || size > v->size) {
      m->invalid = true;
      return VK_ERROR_MEMORY_MAP_FAILED;
   }
   if (++m->attempts == 2 && m->fail_second)
      return VK_ERROR_OUT_OF_DEVICE_MEMORY;
   v->bo = bo;
   v->mapped_size = size;
   *out = v->dev_addr;
   return VK_SUCCESS;
}

static void j72_vm_unmap(struct pvr_winsys_vma *v)
{
   struct j72_vm_maps *m = (struct j72_vm_maps *)v->heap;
   if (!v->bo || v->mapped_size != m->bytes)
      m->invalid = true;
   v->bo = NULL;
   v->mapped_size = 0;
   m->unmapped++;
}

static void j72_vm_heap_free(struct pvr_winsys_vma *v)
{
   struct j72_vm_maps *m = (struct j72_vm_maps *)v->heap;
   if (v->bo || !v->size)
      m->invalid = true;
   v->size = 0;
   m->freed++;
}

static bool j72_vm_export(VkDevice dev, VkDeviceMemory mem, AHardwareBuffer *expected)
{
   VkMemoryGetAndroidHardwareBufferInfoANDROID info = {
      .sType = VK_STRUCTURE_TYPE_MEMORY_GET_ANDROID_HARDWARE_BUFFER_INFO_ANDROID,
      .memory = mem,
   };
   AHardwareBuffer *out = NULL;
   VkResult result = pvr_GetMemoryAndroidHardwareBufferANDROID(dev, &info, &out);
   bool ok = out == expected &&
             result == (expected ? VK_SUCCESS : VK_ERROR_INVALID_EXTERNAL_HANDLE);
   if (out)
      AHardwareBuffer_release(out);
   return ok;
}

static int
j72_vm_bind_pair(struct pvr_device *device, const VkImageCreateInfo *create,
                 const AHardwareBuffer_Desc *desc, AHardwareBuffer *buffers[2],
                 bool rollback)
{
   struct j72_vm_winsys *ws = (struct j72_vm_winsys *)device->ws;
   const struct pvr_winsys_ops *previous = ws->base.ops;
   struct pvr_winsys_heap *heap = device->heaps.general_heap;
   struct pvr_winsys_ops ops = *previous;
   struct j72_vm_maps m = {
      .heap = { .ws = device->ws, .page_size = ws->base.page_size },
      .bytes = (uint64_t)desc->stride * 4 * desc->height,
      .fail_second = rollback,
   };
   ops.heap_alloc = j72_vm_heap_alloc;
   ops.heap_free = j72_vm_heap_free;
   ops.vma_map = j72_vm_map;
   ops.vma_unmap = j72_vm_unmap;
   ws->base.ops = &ops;
   device->heaps.general_heap = &m.heap;
   const unsigned before = ws->imports;
   const int prior_fd = ws->expected_fd;
   VkDevice dev = pvr_device_to_handle(device);
   VkBindImageMemoryInfo bind[2] = {0};
   int stage = 21;
   for (unsigned i = 0; i < 2; i++) {
      const native_handle_t *native = AHardwareBuffer_getNativeHandle(buffers[i]);
      if (!native || native->numFds < 1 || native->data[0] < 0)
         goto cleanup;
      ws->expected_fd = native->data[0];
      off_t bytes = lseek(ws->expected_fd, 0, SEEK_END);
      bind[i].sType = VK_STRUCTURE_TYPE_BIND_IMAGE_MEMORY_INFO;
      if (bytes <= 0 || pvr_CreateImage(dev, create, NULL, &bind[i].image) != VK_SUCCESS)
         goto cleanup;
      VkExportMemoryAllocateInfo export_info = {
         .sType = VK_STRUCTURE_TYPE_EXPORT_MEMORY_ALLOCATE_INFO,
         .handleTypes = VK_EXTERNAL_MEMORY_HANDLE_TYPE_ANDROID_HARDWARE_BUFFER_BIT_ANDROID,
      };
      VkMemoryDedicatedAllocateInfo dedicated = {
         .sType = VK_STRUCTURE_TYPE_MEMORY_DEDICATED_ALLOCATE_INFO,
         .pNext = &export_info, .image = bind[i].image,
      };
      VkImportAndroidHardwareBufferInfoANDROID import = {
         .sType = VK_STRUCTURE_TYPE_IMPORT_ANDROID_HARDWARE_BUFFER_INFO_ANDROID,
         .pNext = &dedicated, .buffer = buffers[i],
      };
      VkMemoryAllocateInfo info = {
         .sType = VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO, .pNext = &import,
         .allocationSize = (uint64_t)bytes, .memoryTypeIndex = 0,
      };
      if (pvr_AllocateMemory(dev, &info, NULL, &bind[i].memory) != VK_SUCCESS ||
          !j72_vm_export(dev, bind[i].memory, NULL))
         goto cleanup;
   }
   stage = 22;
   VkBindImageMemoryInfo wrong[2] = {bind[0], bind[1]};
   wrong[1].memoryOffset = 4096;
   if (pvr_BindImageMemory2(dev, 2, wrong) != VK_ERROR_INVALID_EXTERNAL_HANDLE)
      goto cleanup;
   wrong[1] = bind[1];
   wrong[1].image = bind[0].image;
   if (pvr_BindImageMemory2(dev, 2, wrong) != VK_ERROR_INVALID_EXTERNAL_HANDLE || m.allocated)
      goto cleanup;

   stage = 23;
   VkResult result = pvr_BindImageMemory2(dev, 2, bind);
   if (result != (rollback ? VK_ERROR_OUT_OF_DEVICE_MEMORY : VK_SUCCESS) ||
       m.attempts != 2 || m.allocated != 2 || m.invalid ||
       m.unmapped != (rollback ? 1 : 0) || m.freed != (rollback ? 2 : 0))
      goto cleanup;
   stage = 24;
   for (unsigned i = 0; i < 2; i++) {
      PVR_FROM_HANDLE(pvr_image, img, bind[i].image);
      PVR_FROM_HANDLE(pvr_device_memory, mem, bind[i].memory);
      if (!j72_vm_export(dev, bind[i].memory, rollback ? NULL : buffers[i]))
         goto cleanup;
      if (rollback) {
         if (img->vma || img->dev_addr.addr)
            goto cleanup;
      } else if (img->vma != &m.slot[i] || img->dev_addr.addr != m.slot[i].dev_addr.addr ||
                 m.slot[i].bo != mem->bo) {
         goto cleanup;
      }
   }
   stage = 0;
cleanup:
   for (unsigned i = 0; i < 2; i++) {
      if (bind[i].image)
         pvr_DestroyImage(dev, bind[i].image, NULL);
      if (bind[i].memory) {
         PVR_FROM_HANDLE(pvr_device_memory, mem, bind[i].memory);
         free_memory(device, mem, NULL);
      }
   }
   ws->base.ops = previous;
   ws->expected_fd = prior_fd;
   device->heaps.general_heap = heap;
   if (!stage && (m.invalid || m.freed != 2 || m.unmapped != (rollback ? 1 : 2) ||
                  ws->imports != before + 2 || ws->destroys != ws->imports ||
                  device->pdevice->heap_used))
      stage = 25;
   __android_log_print(ANDROID_LOG_INFO, "J72PvrBind",
                       "format=%u width=%u height=%u rollback=%d maps=%u unmaps=%u frees=%u stage=%d",
                       desc->format, desc->width, desc->height, rollback, m.attempts,
                       m.unmapped, m.freed, stage);
   return stage;
}

static int
j72_vm_bind_cases(struct pvr_device *device, const VkImageCreateInfo *create,
                  const AHardwareBuffer_Desc *desc, AHardwareBuffer *first)
{
   AHardwareBuffer *buffers[2] = {first, NULL};
   AHardwareBuffer_Desc request = *desc;
   request.stride = 0;
   if (AHardwareBuffer_allocate(&request, &buffers[1]) || !buffers[1])
      return 20;
   int stage = j72_vm_bind_pair(device, create, desc, buffers, false);
   if (!stage)
      stage = j72_vm_bind_pair(device, create, desc, buffers, true);
   AHardwareBuffer_release(buffers[1]);
   return stage;
}
