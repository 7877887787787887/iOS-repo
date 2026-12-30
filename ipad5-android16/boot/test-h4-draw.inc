// Included by the offline two-queue test after its semaphore checks.
// Exercise generated vertex, triangle setup and pixel routines, including
// a shared edge, interpolated attributes, clear pixels and repeated draws.
{
    VK(CreateImage); VK(BindImageMemory); VK(GetImageMemoryRequirements);
    VK(CreateImageView); VK(CreateShaderModule); VK(CreateRenderPass);
    VK(CreateFramebuffer); VK(CreatePipelineLayout); VK(CreateGraphicsPipelines);
    VK(CmdBeginRenderPass); VK(CmdBindPipeline); VK(CmdDraw); VK(CmdEndRenderPass);
    VK(CmdCopyImageToBuffer); VK(DestroyImage); VK(DestroyImageView);
    VK(DestroyShaderModule); VK(DestroyPipeline); VK(DestroyPipelineLayout);
    VK(DestroyFramebuffer); VK(DestroyRenderPass);
    enum { SIDE = 128 };
    REQUIRE(length == SIDE * SIDE * sizeof(uint32_t));
    VkImageCreateInfo desc = {.sType=VK_STRUCTURE_TYPE_IMAGE_CREATE_INFO,
        .imageType=VK_IMAGE_TYPE_2D, .format=VK_FORMAT_R8G8B8A8_UNORM,
        .extent={SIDE,SIDE,1}, .mipLevels=1, .arrayLayers=1, .samples=VK_SAMPLE_COUNT_1_BIT,
        .tiling=VK_IMAGE_TILING_OPTIMAL,
        .usage=VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT | VK_IMAGE_USAGE_TRANSFER_SRC_BIT};
    VkImage target;
    OK(CreateImage(device, &desc, NULL, &target));
    VkMemoryRequirements req;
    GetImageMemoryRequirements(device, target, &req);
    uint32_t type = 0;
    while (type < mp.memoryTypeCount && !(req.memoryTypeBits & (1u << type))) ++type;
    REQUIRE(type < mp.memoryTypeCount);
    VkMemoryAllocateInfo mi = {.sType=VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO,
        .allocationSize=req.size, .memoryTypeIndex=type};
    VkDeviceMemory pixels;
    OK(AllocateMemory(device, &mi, NULL, &pixels));
    OK(BindImageMemory(device, target, pixels, 0));
    VkImageViewCreateInfo vi = {.sType=VK_STRUCTURE_TYPE_IMAGE_VIEW_CREATE_INFO,
        .image=target, .viewType=VK_IMAGE_VIEW_TYPE_2D, .format=desc.format,
        .subresourceRange={VK_IMAGE_ASPECT_COLOR_BIT,0,1,0,1}};
    VkImageView view;
    OK(CreateImageView(device, &vi, NULL, &view));

    VkAttachmentDescription color = {.format=desc.format, .samples=desc.samples,
        .loadOp=VK_ATTACHMENT_LOAD_OP_CLEAR, .storeOp=VK_ATTACHMENT_STORE_OP_STORE,
        .stencilLoadOp=VK_ATTACHMENT_LOAD_OP_DONT_CARE, .stencilStoreOp=VK_ATTACHMENT_STORE_OP_DONT_CARE,
        .initialLayout=VK_IMAGE_LAYOUT_UNDEFINED, .finalLayout=VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL};
    VkAttachmentReference ref = {0,VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL};
    VkSubpassDescription sub = {.pipelineBindPoint=VK_PIPELINE_BIND_POINT_GRAPHICS,
        .colorAttachmentCount=1, .pColorAttachments=&ref};
    VkSubpassDependency dep = {.srcSubpass=0, .dstSubpass=VK_SUBPASS_EXTERNAL,
        .srcStageMask=VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT, .dstStageMask=VK_PIPELINE_STAGE_TRANSFER_BIT,
        .srcAccessMask=VK_ACCESS_COLOR_ATTACHMENT_WRITE_BIT, .dstAccessMask=VK_ACCESS_TRANSFER_READ_BIT};
    VkRenderPassCreateInfo ri = {.sType=VK_STRUCTURE_TYPE_RENDER_PASS_CREATE_INFO,
        .attachmentCount=1, .pAttachments=&color, .subpassCount=1, .pSubpasses=&sub,
        .dependencyCount=1, .pDependencies=&dep};
    VkRenderPass pass;
    OK(CreateRenderPass(device, &ri, NULL, &pass));
    VkFramebufferCreateInfo fi = {.sType=VK_STRUCTURE_TYPE_FRAMEBUFFER_CREATE_INFO,
        .renderPass=pass, .attachmentCount=1, .pAttachments=&view, .width=SIDE, .height=SIDE, .layers=1};
    VkFramebuffer fb;
    OK(CreateFramebuffer(device, &fi, NULL, &fb));
    VkPipelineLayoutCreateInfo li = {.sType=VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO};
    VkPipelineLayout layout;
    OK(CreatePipelineLayout(device, &li, NULL, &layout));
    VkPipelineShaderStageCreateInfo shaders[2] = {};
    for (int i=0; i<2; ++i) {
        VkShaderModuleCreateInfo sm = {.sType=VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO,
            .codeSize=i ? sizeof(h4_frag) : sizeof(h4_vert), .pCode=i ? h4_frag : h4_vert};
        shaders[i].sType=VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO;
        shaders[i].stage=i ? VK_SHADER_STAGE_FRAGMENT_BIT : VK_SHADER_STAGE_VERTEX_BIT;
        shaders[i].pName="main";
        OK(CreateShaderModule(device, &sm, NULL, &shaders[i].module));
    }
    VkPipelineVertexInputStateCreateInfo vertices = {.sType=VK_STRUCTURE_TYPE_PIPELINE_VERTEX_INPUT_STATE_CREATE_INFO};
    VkPipelineInputAssemblyStateCreateInfo assembly = {.sType=VK_STRUCTURE_TYPE_PIPELINE_INPUT_ASSEMBLY_STATE_CREATE_INFO,
        .topology=VK_PRIMITIVE_TOPOLOGY_TRIANGLE_LIST};
    VkRect2D area = {{0,0},{SIDE,SIDE}};
    VkViewport viewport = {0,0,SIDE,SIDE,0,1};
    VkPipelineViewportStateCreateInfo vp = {.sType=VK_STRUCTURE_TYPE_PIPELINE_VIEWPORT_STATE_CREATE_INFO,
        .viewportCount=1, .pViewports=&viewport, .scissorCount=1, .pScissors=&area};
    VkPipelineRasterizationStateCreateInfo raster = {.sType=VK_STRUCTURE_TYPE_PIPELINE_RASTERIZATION_STATE_CREATE_INFO,
        .polygonMode=VK_POLYGON_MODE_FILL, .cullMode=VK_CULL_MODE_NONE, .lineWidth=1};
    VkPipelineMultisampleStateCreateInfo ms = {.sType=VK_STRUCTURE_TYPE_PIPELINE_MULTISAMPLE_STATE_CREATE_INFO,
        .rasterizationSamples=desc.samples};
    VkPipelineColorBlendAttachmentState mask = {.colorWriteMask=15};
    VkPipelineColorBlendStateCreateInfo blend = {.sType=VK_STRUCTURE_TYPE_PIPELINE_COLOR_BLEND_STATE_CREATE_INFO,
        .attachmentCount=1, .pAttachments=&mask};
    VkGraphicsPipelineCreateInfo gp = {.sType=VK_STRUCTURE_TYPE_GRAPHICS_PIPELINE_CREATE_INFO,
        .stageCount=2, .pStages=shaders, .pVertexInputState=&vertices, .pInputAssemblyState=&assembly,
        .pViewportState=&vp, .pRasterizationState=&raster, .pMultisampleState=&ms,
        .pColorBlendState=&blend, .layout=layout, .renderPass=pass};
    VkPipeline pipeline;
    OK(CreateGraphicsPipelines(device, VK_NULL_HANDLE, 1, &gp, NULL, &pipeline));

    VkCommandBuffer cmd;
    alloc.commandBufferCount=1;
    OK(AllocateCommandBuffers(device, &alloc, &cmd));
    VkCommandBufferBeginInfo start = {.sType=VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};
    OK(BeginCommandBuffer(cmd, &start));
    VkClearValue clear = {.color={.float32={0,0,0,1}}};
    VkRenderPassBeginInfo rp = {.sType=VK_STRUCTURE_TYPE_RENDER_PASS_BEGIN_INFO,
        .renderPass=pass, .framebuffer=fb, .renderArea=area, .clearValueCount=1, .pClearValues=&clear};
    CmdBeginRenderPass(cmd, &rp, VK_SUBPASS_CONTENTS_INLINE);
    CmdBindPipeline(cmd, VK_PIPELINE_BIND_POINT_GRAPHICS, pipeline);
    CmdDraw(cmd, 6, 1, 0, 0);
    CmdEndRenderPass(cmd);
    VkBufferImageCopy copy = {.imageSubresource={VK_IMAGE_ASPECT_COLOR_BIT,0,0,1}, .imageExtent={SIDE,SIDE,1}};
    CmdCopyImageToBuffer(cmd, target, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL, buffers[0], 1, &copy);
    VkMemoryBarrier host = {.sType=VK_STRUCTURE_TYPE_MEMORY_BARRIER,
        .srcAccessMask=VK_ACCESS_TRANSFER_WRITE_BIT, .dstAccessMask=VK_ACCESS_HOST_READ_BIT};
    CmdPipelineBarrier(cmd, VK_PIPELINE_STAGE_TRANSFER_BIT, VK_PIPELINE_STAGE_HOST_BIT, 0,
                       1, &host, 0, NULL, 0, NULL);
    OK(EndCommandBuffer(cmd));
    VkSubmitInfo info = {.sType=VK_STRUCTURE_TYPE_SUBMIT_INFO, .commandBufferCount=1, .pCommandBuffers=&cmd};
    for (unsigned trial=0; trial<3; ++trial) {
        void *mapped;
        OK(MapMemory(device, memory[0], 0, length, 0, &mapped));
        memset(mapped, 0x55, length);
        struct timespec before, after;
        REQUIRE(clock_gettime(CLOCK_MONOTONIC, &before)==0);
        OK(QueueSubmit(queues[0], 1, &info, VK_NULL_HANDLE));
        OK(DeviceWaitIdle(device));
        REQUIRE(clock_gettime(CLOCK_MONOTONIC, &after)==0);
        unsigned mismatches=0;
        for (unsigned y=0; y<SIDE; ++y) for (unsigned x=0; x<SIDE; ++x) {
            uint32_t expected=0xff000000u;
            if (x>=16 && x<96 && y>=32 && y<112)
                expected |= 0xff0000u | (y>=64 ? 0xff00u : 0) | (x>=64 ? 0xffu : 0);
            mismatches += ((const uint32_t *)mapped)[y*SIDE+x] != expected;
        }
        UnmapMemory(device, memory[0]);
        printf("Draw %u submit to idle %.3f ms, mismatched pixels %u\n", trial,
               (after.tv_sec-before.tv_sec)*1000.0 + (after.tv_nsec-before.tv_nsec)/1e6, mismatches);
        REQUIRE(!mismatches);
    }
#ifdef J72T_EXTENTS
#include "test-h4-extents.inc"
#endif
    DestroyPipeline(device, pipeline, NULL);
    for (int i=0; i<2; ++i) DestroyShaderModule(device, shaders[i].module, NULL);
    DestroyPipelineLayout(device, layout, NULL);
    DestroyFramebuffer(device, fb, NULL);
    DestroyRenderPass(device, pass, NULL);
    DestroyImageView(device, view, NULL);
    DestroyImage(device, target, NULL);
    FreeMemory(device, pixels, NULL);
    puts("PASS cold and repeated triangle coverage, interpolation and clear pixels");
}
