// Included only in the offscreen test. The caller owns the Vulkan instance.
#include <stdlib.h>
#ifdef TEST_ALLOCATOR
#include <drv_priv.h>
extern const struct backend backend_j72_trial;
#endif
#ifdef TEST_SHARED
#include <drv.h>
#ifdef TEST_ADBE_FB
#include <drm_mode.h>
#endif
#include <fcntl.h>
#include <sys/ioctl.h>
#if defined(TEST_EXPORT) || defined(TEST_PVR_BO)
#define TEST_PRIME_MAP
#endif
#ifdef TEST_PVR_BO
#include "../j72t-ui-product/android-stage/j72-pvr-fd.h"
#endif
#include <linux/dma-buf.h>
#include <sys/mman.h>
#endif
#ifdef TEST_SHADER
#include "vert.h"
#include "frag.h"
#endif
#define LOAD(name) PFN_vk##name name = (PFN_vk##name)get(instance, "vk" #name); \
    if (!name) { fprintf(stderr, "Missing vk%s\n", #name); return 8; }
#define CHECK(call) do { VkResult r = (call); if (r != VK_SUCCESS) { \
    fprintf(stderr, "%s returned %d\n", #call, r); goto cleanup; } } while (0)

static int offscreen(PFN_vkGetInstanceProcAddr get, VkInstance instance, VkPhysicalDevice gpu) {
    LOAD(GetPhysicalDeviceQueueFamilyProperties)
    LOAD(GetPhysicalDeviceMemoryProperties)
    LOAD(GetPhysicalDeviceFormatProperties)
    LOAD(CreateDevice)
    LOAD(DestroyDevice)
    LOAD(GetDeviceQueue)
    LOAD(CreateImage)
    LOAD(DestroyImage)
    LOAD(CreateImageView)
    LOAD(DestroyImageView)
    LOAD(GetImageMemoryRequirements)
    LOAD(BindImageMemory)
    LOAD(CreateBuffer)
    LOAD(DestroyBuffer)
    LOAD(GetBufferMemoryRequirements)
    LOAD(BindBufferMemory)
    LOAD(AllocateMemory)
    LOAD(FreeMemory)
    LOAD(MapMemory)
    LOAD(UnmapMemory)
    LOAD(CreateRenderPass)
    LOAD(DestroyRenderPass)
    LOAD(CreateFramebuffer)
    LOAD(DestroyFramebuffer)
    LOAD(CreateCommandPool)
    LOAD(DestroyCommandPool)
    LOAD(AllocateCommandBuffers)
    LOAD(BeginCommandBuffer)
    LOAD(EndCommandBuffer)
    LOAD(CmdBeginRenderPass)
#ifdef TEST_SHADER
    LOAD(CreateShaderModule)
    LOAD(DestroyShaderModule)
    LOAD(CreatePipelineLayout)
    LOAD(DestroyPipelineLayout)
    LOAD(CreateGraphicsPipelines)
    LOAD(DestroyPipeline)
    LOAD(CmdBindPipeline)
    LOAD(CmdDraw)
    VkPipelineLayout layout = VK_NULL_HANDLE;
    VkPipeline pipeline = VK_NULL_HANDLE;
    VkShaderModule shaders[2] = {0};
#else
    LOAD(CmdClearAttachments)
#endif
    LOAD(CmdEndRenderPass)
    LOAD(CmdCopyImageToBuffer)
    LOAD(CmdPipelineBarrier)
    LOAD(CreateFence)
    LOAD(DestroyFence)
    LOAD(QueueSubmit)
    LOAD(WaitForFences)

#ifdef TEST_PANEL_SIZE
    enum { width = 1536, height = 2048, size = width * height * 4 };
#else
    enum { width = 64, height = 64, size = width * height * 4 };
#endif
#ifdef TEST_LINEAR_SCANOUT
    const VkFormat format = VK_FORMAT_B8G8R8A8_UNORM;
#else
    const VkFormat format = VK_FORMAT_R8G8B8A8_UNORM;
#endif
    VkFormatProperties formats;
    GetPhysicalDeviceFormatProperties(gpu, format, &formats);
    if (!(formats.optimalTilingFeatures & VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT)) return 9;
    uint32_t count = 16, family = 0;
    VkQueueFamilyProperties queues[16];
    GetPhysicalDeviceQueueFamilyProperties(gpu, &count, queues);
    while (family < count && !(queues[family].queueFlags & VK_QUEUE_GRAPHICS_BIT)) ++family;
    if (family == count) return 10;
    VkPhysicalDeviceMemoryProperties memory;
    GetPhysicalDeviceMemoryProperties(gpu, &memory);
    const float priority = 0.5f;
    VkDeviceQueueCreateInfo queueInfo = {.sType = VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO,
        .queueFamilyIndex = family, .queueCount = 1, .pQueuePriorities = &priority};
    VkDeviceCreateInfo deviceInfo = {.sType = VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO,
        .queueCreateInfoCount = 1, .pQueueCreateInfos = &queueInfo};
#ifdef TEST_SHARED
    LOAD(GetPhysicalDeviceExternalBufferProperties)
    LOAD(CmdCopyBuffer)
    VkBuffer control = VK_NULL_HANDLE;
    VkDeviceMemory control_mem = VK_NULL_HANDLE;
    LOAD(GetDeviceProcAddr)
    const VkExternalMemoryHandleTypeFlagBits handle = VK_EXTERNAL_MEMORY_HANDLE_TYPE_DMA_BUF_BIT_EXT;
    VkPhysicalDeviceExternalBufferInfo check = {.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_EXTERNAL_BUFFER_INFO,
        .usage = VK_BUFFER_USAGE_TRANSFER_DST_BIT | VK_BUFFER_USAGE_TRANSFER_SRC_BIT, .handleType = handle};
    VkExternalBufferProperties caps = {.sType = VK_STRUCTURE_TYPE_EXTERNAL_BUFFER_PROPERTIES};
    GetPhysicalDeviceExternalBufferProperties(gpu, &check, &caps);
    fprintf(stderr, "DMA-BUF features %#x\n", caps.externalMemoryProperties.externalMemoryFeatures);
#ifdef TEST_EXPORT
    if (!(caps.externalMemoryProperties.externalMemoryFeatures & VK_EXTERNAL_MEMORY_FEATURE_EXPORTABLE_BIT))
#else
    if (!(caps.externalMemoryProperties.externalMemoryFeatures & VK_EXTERNAL_MEMORY_FEATURE_IMPORTABLE_BIT))
#endif
        return 15;
    const char *extensions[] = {VK_KHR_EXTERNAL_MEMORY_FD_EXTENSION_NAME, VK_EXT_EXTERNAL_MEMORY_DMA_BUF_EXTENSION_NAME};
    deviceInfo.enabledExtensionCount = 2;
    deviceInfo.ppEnabledExtensionNames = extensions;
    int display = -1, fd = -1, cpu_fd = -1;
    void *direct;
    struct driver *drv = NULL;
    struct bo *bo = NULL;
#endif
    VkDevice device = VK_NULL_HANDLE;
    VkImage image = VK_NULL_HANDLE;
    VkImageView view = VK_NULL_HANDLE;
    VkRenderPass pass = VK_NULL_HANDLE;
    VkFramebuffer fb = VK_NULL_HANDLE;
    VkBuffer buffer = VK_NULL_HANDLE;
    VkDeviceMemory allocations[2] = {0};
    VkCommandPool pool = VK_NULL_HANDLE;
    VkFence fence = VK_NULL_HANDLE;
    VkQueue queue;
    int status = 11;
    CHECK(CreateDevice(gpu, &deviceInfo, NULL, &device));
    GetDeviceQueue(device, family, 0, &queue);
    VkImageCreateInfo imageInfo = {.sType = VK_STRUCTURE_TYPE_IMAGE_CREATE_INFO,
        .imageType = VK_IMAGE_TYPE_2D, .format = format, .extent = {width, height, 1},
        .mipLevels = 1, .arrayLayers = 1, .samples = VK_SAMPLE_COUNT_1_BIT,
        .tiling = VK_IMAGE_TILING_OPTIMAL,
        .usage = VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT | VK_IMAGE_USAGE_TRANSFER_SRC_BIT};
#ifdef TEST_LINEAR_IMAGE
    LOAD(GetPhysicalDeviceImageFormatProperties2)
    LOAD(GetImageSubresourceLayout)
    VkExternalMemoryImageCreateInfo externalImage = {
        .sType = VK_STRUCTURE_TYPE_EXTERNAL_MEMORY_IMAGE_CREATE_INFO, .handleTypes = handle};
    imageInfo.pNext = &externalImage;
    imageInfo.tiling = VK_IMAGE_TILING_LINEAR;
    imageInfo.usage |= VK_IMAGE_USAGE_SAMPLED_BIT | VK_IMAGE_USAGE_TRANSFER_DST_BIT;
    VkPhysicalDeviceExternalImageFormatInfo externalQuery = {
        .sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_EXTERNAL_IMAGE_FORMAT_INFO, .handleType = handle};
    VkPhysicalDeviceImageFormatInfo2 query = {
        .sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_IMAGE_FORMAT_INFO_2,
        .pNext = &externalQuery, .format = format, .type = imageInfo.imageType,
        .tiling = imageInfo.tiling, .usage = imageInfo.usage};
    VkExternalImageFormatProperties externalProps = {.sType = VK_STRUCTURE_TYPE_EXTERNAL_IMAGE_FORMAT_PROPERTIES};
    VkImageFormatProperties2 props = {.sType = VK_STRUCTURE_TYPE_IMAGE_FORMAT_PROPERTIES_2, .pNext = &externalProps};
    CHECK(GetPhysicalDeviceImageFormatProperties2(gpu, &query, &props));
    if (!(externalProps.externalMemoryProperties.externalMemoryFeatures &
          VK_EXTERNAL_MEMORY_FEATURE_IMPORTABLE_BIT)) goto cleanup;
#endif
    CHECK(CreateImage(device, &imageInfo, NULL, &image));
    VkBufferCreateInfo bufferInfo = {.sType = VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO,
        .size = size, .usage = VK_BUFFER_USAGE_TRANSFER_DST_BIT};
#ifdef TEST_SHARED
    VkExternalMemoryBufferCreateInfo ext = {.sType = VK_STRUCTURE_TYPE_EXTERNAL_MEMORY_BUFFER_CREATE_INFO,
        .handleTypes = handle};
    bufferInfo.pNext = &ext;
#ifdef TEST_LINEAR_IMAGE
    bufferInfo.pNext = NULL;
#endif
    bufferInfo.usage = check.usage;
#endif
    CHECK(CreateBuffer(device, &bufferInfo, NULL, &buffer));
    VkMemoryRequirements req[2];
    GetImageMemoryRequirements(device, image, &req[0]);
    GetBufferMemoryRequirements(device, buffer, &req[1]);
#ifdef TEST_LINEAR_IMAGE
    VkImageSubresource plane = {.aspectMask = VK_IMAGE_ASPECT_COLOR_BIT};
    VkSubresourceLayout planeLayout;
    GetImageSubresourceLayout(device, image, &plane, &planeLayout);
    fprintf(stderr, "Linear image offset %llu pitch %llu required %llu\n",
        (unsigned long long)planeLayout.offset, (unsigned long long)planeLayout.rowPitch,
        (unsigned long long)req[0].size);
    if (planeLayout.offset || planeLayout.rowPitch != width * 4 || req[0].size < size) goto cleanup;
#endif
#ifdef TEST_SHARED
    display = open("/dev/dri/card1", O_RDWR | O_CLOEXEC);
    if (display < 0 || !(drv = drv_create(display)) || strcmp(drv_get_name(drv), "adbe")) {
        fprintf(stderr, "No minigbm ADBE driver\n");
        goto cleanup;
    }
#ifdef TEST_ALLOCATOR
    // This driver instance belongs only to this offscreen probe.
    drv->backend = &backend_j72_trial;
#endif
    // The Vulkan transfer buffer may need more backing than the visible
    // pixel count. Reserve whole rows but copy and map only the grid.
#ifdef TEST_PANEL_SIZE
    if (req[1].size < size || req[1].size > size + 16384) goto cleanup;
    // The allocation includes Vulkan padding outside the logical image.
    unsigned rows = height;
#else
    if (req[1].size < size || req[1].size > 1024 * 1024) goto cleanup;
    unsigned rows = (req[1].size + width * 4 - 1) / (width * 4);
#endif
#ifdef TEST_EXPORT
    VkMemoryDedicatedAllocateInfo dedicated = {.sType = VK_STRUCTURE_TYPE_MEMORY_DEDICATED_ALLOCATE_INFO,
        .buffer = buffer};
    VkExportMemoryAllocateInfo export_info = {.sType = VK_STRUCTURE_TYPE_EXPORT_MEMORY_ALLOCATE_INFO,
        .pNext = &dedicated, .handleTypes = handle};
    PFN_vkGetMemoryFdKHR get_fd = (PFN_vkGetMemoryFdKHR)GetDeviceProcAddr(device, "vkGetMemoryFdKHR");
    if (!get_fd || rows * width * 4 != req[1].size) goto cleanup;
#else
#ifdef TEST_PVR_BO
    int backing = new_pvr_fd(req[1].size);
    if (backing < 0) { perror("PowerVR backing"); goto cleanup; }
    struct drv_import_fd_data data = {.fds = {backing}, .strides = {width * 4},
        .width = width, .height = rows,
#ifdef TEST_LINEAR_SCANOUT
        .format = DRM_FORMAT_ARGB8888,
#else
        .format = DRM_FORMAT_ABGR8888,
#endif
        .format_modifier = DRM_FORMAT_MOD_LINEAR, .use_flags = BO_USE_TEXTURE | BO_USE_SW_READ_OFTEN};
    bo = drv_bo_import(drv, &data);
    close(backing);
#elif defined(TEST_LINEAR_SCANOUT)
#ifdef TEST_PADDED_SCANOUT
    // Keep the logical Vulkan extent unchanged while reserving a spare page.
    rows += (16384 + width * 4 - 1) / (width * 4);
#endif
#ifdef J72_PVR_OPAQUE_SCANOUT
    bo = drv_bo_create(drv, width, rows, DRM_FORMAT_XRGB8888,
#else
    bo = drv_bo_create(drv, width, rows, DRM_FORMAT_ARGB8888,
#endif
                       BO_USE_SCANOUT | BO_USE_RENDERING | BO_USE_TEXTURE | BO_USE_SW_READ_OFTEN);
#else
    bo = drv_bo_create(drv, width, rows, DRM_FORMAT_ABGR8888,
                       BO_USE_RENDERING | BO_USE_TEXTURE | BO_USE_SW_READ_OFTEN);
#endif
#ifdef TEST_LINEAR_IMAGE
    const VkDeviceSize required = req[0].size;
#else
#define required req[1].size
#endif
    if (bo) fprintf(stderr, "ADBE backing %zu bytes, stride %u, required %llu bytes\n",
                    drv_bo_get_total_size(bo), drv_bo_get_plane_stride(bo, 0), (unsigned long long)required);
    if (!bo || drv_bo_get_num_planes(bo) != 1 || drv_bo_get_plane_offset(bo, 0) ||
        drv_bo_get_plane_stride(bo, 0) != width * 4 || drv_bo_get_total_size(bo) < required) {
        fprintf(stderr, "Incompatible minigbm allocation, required %llu bytes\n", (unsigned long long)required);
        goto cleanup;
    }
    fd = drv_bo_get_plane_fd(bo, 0);
    if (fd < 0 || (cpu_fd = dup(fd)) < 0) goto cleanup;
    // Prime this private allocation so untouched bytes are distinguishable
    // from an all-zero transfer. Never map the active display surface.
    direct = mmap(NULL, size, PROT_READ | PROT_WRITE, MAP_SHARED, cpu_fd, 0);
    if (direct == MAP_FAILED) { perror("DMA map"); goto cleanup; }
    struct dma_buf_sync write_sync = {.flags = DMA_BUF_SYNC_WRITE | DMA_BUF_SYNC_START};
    if (ioctl(cpu_fd, DMA_BUF_IOCTL_SYNC, &write_sync)) {
        munmap(direct, size);
        goto cleanup;
    }
    memset(direct, 0x5a, size);
    write_sync.flags = DMA_BUF_SYNC_WRITE | DMA_BUF_SYNC_END;
    int end_write = ioctl(cpu_fd, DMA_BUF_IOCTL_SYNC, &write_sync);
    if (munmap(direct, size) || end_write) goto cleanup;
    PFN_vkGetMemoryFdPropertiesKHR fd_props = (PFN_vkGetMemoryFdPropertiesKHR)
        GetDeviceProcAddr(device, "vkGetMemoryFdPropertiesKHR");
    if (fd < 0 || !fd_props) goto cleanup;
    VkMemoryFdPropertiesKHR imported = {.sType = VK_STRUCTURE_TYPE_MEMORY_FD_PROPERTIES_KHR};
    CHECK(fd_props(device, handle, fd, &imported));
#ifdef TEST_LINEAR_IMAGE
    const unsigned importedIndex = 0;
    VkMemoryDedicatedAllocateInfo dedicated = {.sType = VK_STRUCTURE_TYPE_MEMORY_DEDICATED_ALLOCATE_INFO,
        .image = image};
#else
#undef required
    req[1].memoryTypeBits &= imported.memoryTypeBits;
    VkMemoryDedicatedAllocateInfo dedicated = {.sType = VK_STRUCTURE_TYPE_MEMORY_DEDICATED_ALLOCATE_INFO,
        .buffer = buffer};
#endif
#ifdef TEST_LINEAR_IMAGE
    req[importedIndex].memoryTypeBits &= imported.memoryTypeBits;
#endif
    VkImportMemoryFdInfoKHR import = {.sType = VK_STRUCTURE_TYPE_IMPORT_MEMORY_FD_INFO_KHR,
        .pNext = &dedicated, .handleType = handle, .fd = fd};
#endif
#endif
    for (unsigned n = 0; n < 2; n++) {
        VkMemoryPropertyFlags flags = n ? VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT |
            VK_MEMORY_PROPERTY_HOST_COHERENT_BIT : 0;
#ifdef TEST_SHARED
        flags = 0;  // CPU access goes through the original minigbm allocation.
#endif
        uint32_t type = 0;
        for (; type < memory.memoryTypeCount; type++)
            if ((req[n].memoryTypeBits & (1u << type)) &&
                (memory.memoryTypes[type].propertyFlags & flags) == flags) break;
        if (type == memory.memoryTypeCount) { fprintf(stderr, "No memory type %u\n", n); goto cleanup; }
        VkMemoryAllocateInfo alloc = {.sType = VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO,
            .allocationSize = req[n].size, .memoryTypeIndex = type};
#ifdef TEST_SHARED
#ifdef TEST_EXPORT
        if (n) {
            alloc.pNext = &export_info;
#else
#ifdef TEST_LINEAR_IMAGE
        if (n == importedIndex) {
#else
        if (n) {
#endif
            alloc.pNext = &import;
            alloc.allocationSize = drv_bo_get_total_size(bo);
#endif
        }
#endif
        CHECK(AllocateMemory(device, &alloc, NULL, &allocations[n]));
#if defined(TEST_SHARED) && !defined(TEST_EXPORT)
#ifdef TEST_LINEAR_IMAGE
        if (n == importedIndex) fd = -1;
#else
        if (n) fd = -1;
#endif
#endif
    }
    CHECK(BindImageMemory(device, image, allocations[0], 0));
    CHECK(BindBufferMemory(device, buffer, allocations[1], 0));
#ifdef TEST_SHARED
    // Compare the render and a GPU re-read of the imported buffer in one submission.
    VkBufferCreateInfo local = {.sType = VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO,
        .size = 2 * size, .usage = VK_BUFFER_USAGE_TRANSFER_DST_BIT};
    CHECK(CreateBuffer(device, &local, NULL, &control));
    VkMemoryRequirements need;
    GetBufferMemoryRequirements(device, control, &need);
    VkMemoryPropertyFlags coherent = VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT;
    uint32_t index = 0;
    while (index < memory.memoryTypeCount && (!(need.memoryTypeBits & (1u << index)) ||
           (memory.memoryTypes[index].propertyFlags & coherent) != coherent)) ++index;
    if (index == memory.memoryTypeCount) goto cleanup;
    VkMemoryAllocateInfo host = {.sType = VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO,
        .allocationSize = need.size, .memoryTypeIndex = index};
    CHECK(AllocateMemory(device, &host, NULL, &control_mem));
    CHECK(BindBufferMemory(device, control, control_mem, 0));
#endif
    VkImageViewCreateInfo viewInfo = {.sType = VK_STRUCTURE_TYPE_IMAGE_VIEW_CREATE_INFO,
        .image = image, .viewType = VK_IMAGE_VIEW_TYPE_2D, .format = format,
        .subresourceRange = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 1}};
    CHECK(CreateImageView(device, &viewInfo, NULL, &view));
    VkAttachmentDescription color = {.format = format, .samples = VK_SAMPLE_COUNT_1_BIT,
        .loadOp = VK_ATTACHMENT_LOAD_OP_CLEAR, .storeOp = VK_ATTACHMENT_STORE_OP_STORE,
        .stencilLoadOp = VK_ATTACHMENT_LOAD_OP_DONT_CARE, .stencilStoreOp = VK_ATTACHMENT_STORE_OP_DONT_CARE,
        .initialLayout = VK_IMAGE_LAYOUT_UNDEFINED, .finalLayout = VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL};
    VkAttachmentReference ref = {0, VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL};
    VkSubpassDescription subpass = {.pipelineBindPoint = VK_PIPELINE_BIND_POINT_GRAPHICS,
        .colorAttachmentCount = 1, .pColorAttachments = &ref};
    VkSubpassDependency dep = {0, VK_SUBPASS_EXTERNAL, VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT,
        VK_PIPELINE_STAGE_TRANSFER_BIT, VK_ACCESS_COLOR_ATTACHMENT_WRITE_BIT, VK_ACCESS_TRANSFER_READ_BIT, 0};
    VkRenderPassCreateInfo passInfo = {.sType = VK_STRUCTURE_TYPE_RENDER_PASS_CREATE_INFO,
        .attachmentCount = 1, .pAttachments = &color, .subpassCount = 1, .pSubpasses = &subpass,
        .dependencyCount = 1, .pDependencies = &dep};
    CHECK(CreateRenderPass(device, &passInfo, NULL, &pass));
    VkFramebufferCreateInfo fbInfo = {.sType = VK_STRUCTURE_TYPE_FRAMEBUFFER_CREATE_INFO,
        .renderPass = pass, .attachmentCount = 1, .pAttachments = &view,
        .width = width, .height = height, .layers = 1};
    CHECK(CreateFramebuffer(device, &fbInfo, NULL, &fb));
#ifdef TEST_SHADER
    VkPipelineShaderStageCreateInfo stages[2] = {0};
    for (unsigned i = 0; i < 2; ++i) {
        VkShaderModuleCreateInfo shader = {.sType = VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO,
            .codeSize = i ? sizeof(code_frag) : sizeof(code_vert), .pCode = i ? code_frag : code_vert};
        CHECK(CreateShaderModule(device, &shader, NULL, &shaders[i]));
        stages[i].sType = VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO;
        stages[i].stage = i ? VK_SHADER_STAGE_FRAGMENT_BIT : VK_SHADER_STAGE_VERTEX_BIT;
        stages[i].module = shaders[i];
        stages[i].pName = "main";
    }
    VkPipelineLayoutCreateInfo layoutInfo = {.sType = VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO};
    CHECK(CreatePipelineLayout(device, &layoutInfo, NULL, &layout));
    VkPipelineVertexInputStateCreateInfo inputs = {.sType = VK_STRUCTURE_TYPE_PIPELINE_VERTEX_INPUT_STATE_CREATE_INFO};
    VkPipelineInputAssemblyStateCreateInfo assembly = {
        .sType = VK_STRUCTURE_TYPE_PIPELINE_INPUT_ASSEMBLY_STATE_CREATE_INFO,
        .topology = VK_PRIMITIVE_TOPOLOGY_TRIANGLE_LIST};
    VkViewport viewport = {0, 0, width, height, 0, 1};
#ifdef TEST_PANEL_SIZE
    VkRect2D clip = {{0, 0}, {width, height}};
#else
    VkRect2D clip = {{7, 13}, {31, 23}};
#endif
    VkPipelineViewportStateCreateInfo area = {.sType = VK_STRUCTURE_TYPE_PIPELINE_VIEWPORT_STATE_CREATE_INFO,
        .viewportCount = 1, .pViewports = &viewport, .scissorCount = 1, .pScissors = &clip};
    VkPipelineRasterizationStateCreateInfo raster = {.sType = VK_STRUCTURE_TYPE_PIPELINE_RASTERIZATION_STATE_CREATE_INFO,
        .polygonMode = VK_POLYGON_MODE_FILL, .lineWidth = 1};
    VkPipelineMultisampleStateCreateInfo samples = {.sType = VK_STRUCTURE_TYPE_PIPELINE_MULTISAMPLE_STATE_CREATE_INFO,
        .rasterizationSamples = VK_SAMPLE_COUNT_1_BIT};
    VkPipelineColorBlendAttachmentState output = {.colorWriteMask = 15};
    VkPipelineColorBlendStateCreateInfo blend = {.sType = VK_STRUCTURE_TYPE_PIPELINE_COLOR_BLEND_STATE_CREATE_INFO,
        .attachmentCount = 1, .pAttachments = &output};
    VkGraphicsPipelineCreateInfo graphics = {.sType = VK_STRUCTURE_TYPE_GRAPHICS_PIPELINE_CREATE_INFO,
        .stageCount = 2, .pStages = stages, .pVertexInputState = &inputs, .pInputAssemblyState = &assembly,
        .pViewportState = &area, .pRasterizationState = &raster, .pMultisampleState = &samples,
        .pColorBlendState = &blend, .layout = layout, .renderPass = pass};
    CHECK(CreateGraphicsPipelines(device, VK_NULL_HANDLE, 1, &graphics, NULL, &pipeline));
#endif
    VkCommandPoolCreateInfo poolInfo = {.sType = VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO,
        .queueFamilyIndex = family};
    CHECK(CreateCommandPool(device, &poolInfo, NULL, &pool));
    VkCommandBufferAllocateInfo cmdInfo = {.sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO,
        .commandPool = pool, .level = VK_COMMAND_BUFFER_LEVEL_PRIMARY, .commandBufferCount = 1};
    VkCommandBuffer cmd;
    CHECK(AllocateCommandBuffers(device, &cmdInfo, &cmd));
    VkCommandBufferBeginInfo begin = {.sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO,
        .flags = VK_COMMAND_BUFFER_USAGE_ONE_TIME_SUBMIT_BIT};
    CHECK(BeginCommandBuffer(cmd, &begin));
    VkClearValue blue = {.color.float32 = {0, 0, 1, 1}};
    VkRenderPassBeginInfo render = {.sType = VK_STRUCTURE_TYPE_RENDER_PASS_BEGIN_INFO,
        .renderPass = pass, .framebuffer = fb, .renderArea.extent = {width, height},
        .clearValueCount = 1, .pClearValues = &blue};
    CmdBeginRenderPass(cmd, &render, VK_SUBPASS_CONTENTS_INLINE);
#ifdef TEST_SHADER
    CmdBindPipeline(cmd, VK_PIPELINE_BIND_POINT_GRAPHICS, pipeline);
    CmdDraw(cmd, 3, 1, 0, 0);
#else
    VkClearAttachment yellow = {.aspectMask = VK_IMAGE_ASPECT_COLOR_BIT,
        .clearValue.color.float32 = {1, 1, 0, 1}};
    VkClearRect rect = {.rect = {{7, 13}, {31, 23}}, .layerCount = 1};
    CmdClearAttachments(cmd, 1, &yellow, 1, &rect);
#endif
    CmdEndRenderPass(cmd);
#if defined(TEST_SHARED) && !defined(TEST_LINEAR_IMAGE)
    VkBufferMemoryBarrier ownership = {.sType = VK_STRUCTURE_TYPE_BUFFER_MEMORY_BARRIER,
        .buffer = buffer, .size = VK_WHOLE_SIZE, .srcQueueFamilyIndex = VK_QUEUE_FAMILY_EXTERNAL,
        .dstQueueFamilyIndex = family, .dstAccessMask = VK_ACCESS_TRANSFER_WRITE_BIT};
#ifndef TEST_EXPORT
    CmdPipelineBarrier(cmd, VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT, VK_PIPELINE_STAGE_TRANSFER_BIT,
                       0, 0, NULL, 1, &ownership, 0, NULL);
#endif
#endif
    VkBufferImageCopy copy = {.imageSubresource = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1},
        .imageExtent = {width, height, 1}};
    CmdCopyImageToBuffer(cmd, image, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL, buffer, 1, &copy);
#ifdef TEST_SHARED
    CmdCopyImageToBuffer(cmd, image, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL, control, 1, &copy);
    VkMemoryBarrier ready = {.sType = VK_STRUCTURE_TYPE_MEMORY_BARRIER,
        .srcAccessMask = VK_ACCESS_TRANSFER_WRITE_BIT, .dstAccessMask = VK_ACCESS_TRANSFER_READ_BIT};
    CmdPipelineBarrier(cmd, VK_PIPELINE_STAGE_TRANSFER_BIT, VK_PIPELINE_STAGE_TRANSFER_BIT,
                       0, 1, &ready, 0, NULL, 0, NULL);
    VkBufferCopy second = {.dstOffset = size, .size = size};
    CmdCopyBuffer(cmd, buffer, control, 1, &second);
#endif
    VkMemoryBarrier barrier = {.sType = VK_STRUCTURE_TYPE_MEMORY_BARRIER,
        .srcAccessMask = VK_ACCESS_TRANSFER_WRITE_BIT, .dstAccessMask = VK_ACCESS_HOST_READ_BIT};
    CmdPipelineBarrier(cmd, VK_PIPELINE_STAGE_TRANSFER_BIT, VK_PIPELINE_STAGE_HOST_BIT,
                       0, 1, &barrier, 0, NULL, 0, NULL);
#ifdef TEST_LINEAR_IMAGE
    VkImageMemoryBarrier release = {.sType = VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER,
        .srcAccessMask = VK_ACCESS_COLOR_ATTACHMENT_WRITE_BIT | VK_ACCESS_TRANSFER_READ_BIT,
        .oldLayout = VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL, .newLayout = VK_IMAGE_LAYOUT_GENERAL,
        .srcQueueFamilyIndex = family, .dstQueueFamilyIndex = VK_QUEUE_FAMILY_EXTERNAL,
        .image = image, .subresourceRange = viewInfo.subresourceRange};
    CmdPipelineBarrier(cmd, VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT | VK_PIPELINE_STAGE_TRANSFER_BIT,
                       VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT, 0, 0, NULL, 0, NULL, 1, &release);
#elif defined(TEST_SHARED)
    ownership.srcQueueFamilyIndex = family;
    ownership.dstQueueFamilyIndex = VK_QUEUE_FAMILY_EXTERNAL;
    ownership.srcAccessMask = VK_ACCESS_TRANSFER_WRITE_BIT | VK_ACCESS_TRANSFER_READ_BIT;
    ownership.dstAccessMask = 0;
    CmdPipelineBarrier(cmd, VK_PIPELINE_STAGE_TRANSFER_BIT, VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT,
                       0, 0, NULL, 1, &ownership, 0, NULL);
#endif
    CHECK(EndCommandBuffer(cmd));
    VkFenceCreateInfo fenceInfo = {.sType = VK_STRUCTURE_TYPE_FENCE_CREATE_INFO};
    CHECK(CreateFence(device, &fenceInfo, NULL, &fence));
    VkSubmitInfo submit = {.sType = VK_STRUCTURE_TYPE_SUBMIT_INFO,
        .commandBufferCount = 1, .pCommandBuffers = &cmd};
    CHECK(QueueSubmit(queue, 1, &submit, fence));
    VkResult waited = WaitForFences(device, 1, &fence, VK_TRUE, 2000000000ULL);
    if (waited != VK_SUCCESS) {
        fprintf(stderr, "Fence failed %d\n", waited);
        // Never destroy in-flight resources. End the isolated probe.
        _Exit(12);
    }
    void *mapped;
#ifdef TEST_SHARED
#ifdef TEST_PANEL_SIZE
    static unsigned char snapshot[2 * size];
#else
    unsigned char snapshot[2 * size];
#endif
    CHECK(MapMemory(device, control_mem, 0, sizeof(snapshot), 0, &mapped));
    memcpy(snapshot, mapped, sizeof(snapshot));
    UnmapMemory(device, control_mem);
    int gpu_same = !memcmp(snapshot, snapshot + size, size);
    fprintf(stderr, "GPU direct %u %u %u %u, GPU shared %u %u %u %u, all bytes equal=%d\n",
            snapshot[0], snapshot[1], snapshot[2], snapshot[3], snapshot[size], snapshot[size+1],
            snapshot[size+2], snapshot[size+3], gpu_same);
#ifdef TEST_EXPORT
    VkMemoryGetFdInfoKHR info = {.sType = VK_STRUCTURE_TYPE_MEMORY_GET_FD_INFO_KHR,
        .memory = allocations[1], .handleType = handle};
    CHECK(get_fd(device, &info, &cpu_fd));
    struct drv_import_fd_data data = {.fds = {cpu_fd}, .strides = {width * 4},
        .width = width, .height = rows, .format = DRM_FORMAT_ABGR8888,
        .format_modifier = DRM_FORMAT_MOD_LINEAR, .use_flags = BO_USE_TEXTURE | BO_USE_SW_READ_OFTEN};
    bo = drv_bo_import(drv, &data);
    if (!bo || drv_bo_get_num_planes(bo) != 1 || drv_bo_get_plane_offset(bo, 0) ||
        drv_bo_get_plane_stride(bo, 0) != width * 4 || drv_bo_get_total_size(bo) < req[1].size) {
        fprintf(stderr, "ADBE import failed or layout changed\n");
        goto cleanup;
    }
#elif !defined(TEST_LINEAR_IMAGE)
    // Release the completed import before reading the allocator's own BO.
    DestroyBuffer(device, buffer, NULL);
    buffer = VK_NULL_HANDLE;
    FreeMemory(device, allocations[1], NULL);
    allocations[1] = VK_NULL_HANDLE;
#endif
#ifdef TEST_PRIME_MAP
    // ADBE dumb-map cannot map an imported GEM handle. Use its PRIME FD.
    fd = drv_bo_get_plane_fd(bo, 0);
    if (fd < 0) { perror("ADBE re-export"); goto cleanup; }
#else
    struct mapping *mapping = NULL;
    struct rectangle bounds = {0, 0, width, height};
#endif
    struct dma_buf_sync sync = {.flags = DMA_BUF_SYNC_READ | DMA_BUF_SYNC_START};
    if (ioctl(cpu_fd, DMA_BUF_IOCTL_SYNC, &sync)) { perror("DMA read begin"); goto cleanup; }
#ifdef TEST_PRIME_MAP
    mapped = mmap(NULL, size, PROT_READ, MAP_SHARED, fd, 0);
#else
    mapped = drv_bo_map(bo, &bounds, BO_MAP_READ, &mapping, 0);
#endif
    if (mapped == MAP_FAILED || !mapped) {
        sync.flags = DMA_BUF_SYNC_READ | DMA_BUF_SYNC_END;
        ioctl(cpu_fd, DMA_BUF_IOCTL_SYNC, &sync);
        fprintf(stderr, "minigbm read map failed\n");
        goto cleanup;
    }
#else
    CHECK(MapMemory(device, allocations[1], 0, size, 0, &mapped));
#endif
    const unsigned char *pixels = mapped;
#ifdef TEST_SHARED
    direct = mmap(NULL, size, PROT_READ, MAP_SHARED, cpu_fd, 0);
    int same = direct != MAP_FAILED && !memcmp(direct, mapped, size);
    int cpu_matches_gpu = !memcmp(snapshot + size, mapped, size);
    fprintf(stderr, "CPU matches GPU shared=%d\n", cpu_matches_gpu);
    if (direct != MAP_FAILED) {
        const unsigned char *d = direct;
        fprintf(stderr, "DMA first pixel %u %u %u %u, matches minigbm=%d\n", d[0], d[1], d[2], d[3], same);
        if (munmap(direct, size)) same = 0;
    }
#endif
    unsigned bad = 0;
    for (unsigned y = 0; y < height; y++) for (unsigned x = 0; x < width; x++) {
        const unsigned char *p = pixels + 4 * (y * width + x);
#ifdef TEST_PANEL_SIZE
        unsigned v = 255;
#else
        unsigned v = (x >= 7 && x < 38 && y >= 13 && y < 36) ? 255 : 0;
#endif
#ifdef TEST_SHADER
        unsigned green = ((x / 8) ^ (y / 8)) & 1;
#ifdef TEST_LINEAR_SCANOUT
        if (p[2] != (green ? 0 : v) || p[1] != (green ? v : 0) || p[0] != 255 - v || p[3] != 255) {
#else
        if (p[0] != (green ? 0 : v) || p[1] != (green ? v : 0) || p[2] != 255 - v || p[3] != 255) {
#endif
#else
        if (p[0] != v || p[1] != v || p[2] != 255 - v || p[3] != 255) {
#endif
            if (!bad) fprintf(stderr, "First mismatch %u,%u RGBA %u %u %u %u\n",
                              x, y, p[0], p[1], p[2], p[3]);
            bad++;
        }
    }
#ifdef TEST_SHARED
#ifdef TEST_PRIME_MAP
    int unmap_status = munmap(mapped, size);
#else
    int unmap_status = drv_bo_unmap(bo, mapping);
#endif
    sync.flags = DMA_BUF_SYNC_READ | DMA_BUF_SYNC_END;
    if (ioctl(cpu_fd, DMA_BUF_IOCTL_SYNC, &sync) || unmap_status || !same) goto cleanup;
    if (!gpu_same || !cpu_matches_gpu) goto cleanup;
#ifdef TEST_ADBE_FB
    // Only register this private frame. Never attach it to a plane or CRTC.
    if (bad) goto cleanup;
    struct drm_mode_fb_cmd2 drm_fb = {
        .width = width, .height = height, .pixel_format = DRM_FORMAT_XRGB8888,
        .handles = {drv_bo_get_plane_handle(bo, 0).u32},
        .pitches = {drv_bo_get_plane_stride(bo, 0)},
    };
    if (ioctl(display, DRM_IOCTL_MODE_ADDFB2, &drm_fb) || !drm_fb.fb_id) {
        perror("ADBE ADDFB2");
        goto cleanup;
    }
    if (ioctl(display, DRM_IOCTL_MODE_RMFB, &drm_fb.fb_id)) {
        perror("ADBE RMFB");
        goto cleanup;
    }
    puts("PASS ADBE registered and released PowerVR framebuffer");
#endif
#ifdef TEST_LINEAR_IMAGE
    if (!bad) puts("PASS rendered directly into minigbm linear Vulkan image");
#endif
    if (!bad) puts("PASS Android minigbm ADBE DMA-BUF Vulkan readback");
#else
    UnmapMemory(device, allocations[1]);
#endif
    if (bad) fprintf(stderr, "%u pixel mismatches\n", bad);
#ifdef TEST_PANEL_SIZE
    else { puts("PASS full grid 1536x2048 3145728 pixels"); status = 0; }
#elif defined(TEST_SHADER)
    else { puts("PASS vertex and fragment shaders clipped grid 4096 pixels"); status = 0; }
#else
    else { puts("PASS offscreen RGBA 4096 pixels"); status = 0; }
#endif
cleanup:
    if (device) {
        if (fence) DestroyFence(device, fence, NULL);
        if (pool) DestroyCommandPool(device, pool, NULL);
#ifdef TEST_SHARED
        if (control) DestroyBuffer(device, control, NULL);
        if (control_mem) FreeMemory(device, control_mem, NULL);
#endif
#ifdef TEST_SHADER
        if (pipeline) DestroyPipeline(device, pipeline, NULL);
        if (layout) DestroyPipelineLayout(device, layout, NULL);
        for (unsigned i = 0; i < 2; ++i)
            if (shaders[i]) DestroyShaderModule(device, shaders[i], NULL);
#endif
        if (fb) DestroyFramebuffer(device, fb, NULL);
        if (pass) DestroyRenderPass(device, pass, NULL);
        if (view) DestroyImageView(device, view, NULL);
        if (buffer) DestroyBuffer(device, buffer, NULL);
        if (image) DestroyImage(device, image, NULL);
        for (unsigned i = 0; i < 2; i++)
            if (allocations[i]) FreeMemory(device, allocations[i], NULL);
        DestroyDevice(device, NULL);
    }
#ifdef TEST_SHARED
    if (fd >= 0) close(fd);
    if (cpu_fd >= 0) close(cpu_fd);
    if (bo) drv_bo_destroy(bo);
    if (drv) drv_destroy(drv);
    if (display >= 0) close(display);
#endif
    return status;
}
#undef LOAD
#undef CHECK
