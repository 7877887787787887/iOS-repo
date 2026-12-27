// Full portrait RGBA -> BGRA blit. Reuse the coherent relay buffers.
// All devices under test are little endian. Never acquire a surface.
    VK(GetPhysicalDeviceFormatProperties); VK(CreateImage); VK(DestroyImage);
    VK(GetImageMemoryRequirements); VK(BindImageMemory);
    VK(CmdCopyBufferToImage); VK(CmdBlitImage); VK(CmdCopyImageToBuffer);
    VkImage images[2];
    VkDeviceMemory allocations[2];
#ifdef J72T_BLIT_ODD
    const VkFormat formats[] = {VK_FORMAT_B8G8R8A8_UNORM, VK_FORMAT_R8G8B8A8_UNORM};
    const char *direction = "BGRA to RGBA";
#else
    const VkFormat formats[] = {VK_FORMAT_R8G8B8A8_UNORM, VK_FORMAT_B8G8R8A8_UNORM};
    const char *direction = "RGBA to BGRA";
#endif
    VkImageMemoryBarrier barriers[2];
    VkImageSubresourceLayers layers = {.aspectMask=VK_IMAGE_ASPECT_COLOR_BIT, .layerCount=1};
    for (unsigned i=0; i<2; i++) {
        VkFormatProperties fp;
        GetPhysicalDeviceFormatProperties(gpu, formats[i], &fp);
        VkFormatFeatureFlags need = VK_FORMAT_FEATURE_TRANSFER_SRC_BIT |
            VK_FORMAT_FEATURE_TRANSFER_DST_BIT |
            (i ? VK_FORMAT_FEATURE_BLIT_DST_BIT : VK_FORMAT_FEATURE_BLIT_SRC_BIT);
        printf("Format %d optimal features %#x required %#x\n", formats[i], fp.optimalTilingFeatures, need);
        REQUIRE((fp.optimalTilingFeatures & need) == need);
        VkImageCreateInfo info = {.sType=VK_STRUCTURE_TYPE_IMAGE_CREATE_INFO,
            .imageType=VK_IMAGE_TYPE_2D, .format=formats[i], .extent={WIDTH, HEIGHT, 1},
            .mipLevels=1, .arrayLayers=1, .samples=VK_SAMPLE_COUNT_1_BIT,
            .tiling=VK_IMAGE_TILING_OPTIMAL, .initialLayout=VK_IMAGE_LAYOUT_UNDEFINED,
            .usage=VK_IMAGE_USAGE_TRANSFER_SRC_BIT | VK_IMAGE_USAGE_TRANSFER_DST_BIT};
        OK(CreateImage(device, &info, NULL, &images[i]));
        VkMemoryRequirements req;
        GetImageMemoryRequirements(device, images[i], &req);
        uint32_t index = 0;
        while (index < mp.memoryTypeCount && !(req.memoryTypeBits & (1u << index))) index++;
        REQUIRE(index < mp.memoryTypeCount);
        VkMemoryAllocateInfo mi = {.sType=VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO,
            .allocationSize=req.size, .memoryTypeIndex=index};
        OK(AllocateMemory(device, &mi, NULL, &allocations[i]));
        OK(BindImageMemory(device, images[i], allocations[i], 0));
        barriers[i] = (VkImageMemoryBarrier){.sType=VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER,
            .image=images[i], .subresourceRange={VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 1},
            .srcQueueFamilyIndex=VK_QUEUE_FAMILY_IGNORED, .dstQueueFamilyIndex=VK_QUEUE_FAMILY_IGNORED,
            .oldLayout=VK_IMAGE_LAYOUT_UNDEFINED, .newLayout=VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL,
            .dstAccessMask=VK_ACCESS_TRANSFER_WRITE_BIT};
        void *map;
        OK(MapMemory(device, memory[i], 0, length, 0, &map));
        memset(map, i ? 0x5a : 0xcc, length);
        if (!i) {
            for (unsigned y=0; y<HEIGHT; y++) for (unsigned x=0; x<WIDTH; x++) {
                uint8_t *p = (uint8_t *)map + 4*(y*STRIDE+x);
                p[0] = (uint8_t)(x ^ (y >> 3));
                p[1] = (uint8_t)(y ^ (x >> 4));
                p[2] = (uint8_t)(3*x + 7*y + 17);
                p[3] = (y & 1) ? 255 : (uint8_t)(x+y);
            }
        }
        UnmapMemory(device, memory[i]);
    }
    VkCommandBuffer cmd;
    alloc.commandBufferCount=1;
    OK(AllocateCommandBuffers(device, &alloc, &cmd));
    VkCommandBufferBeginInfo beginBlit = {.sType=VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};
    OK(BeginCommandBuffer(cmd, &beginBlit));
    CmdPipelineBarrier(cmd, VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT, stage, 0, 0, NULL, 0, NULL, 2, barriers);
    VkBufferImageCopy region = {.bufferRowLength=STRIDE, .imageSubresource=layers,
        .imageExtent={WIDTH, HEIGHT, 1}};
    CmdCopyBufferToImage(cmd, buffers[0], images[0], VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, 1, &region);
    for (unsigned i=0; i<2; i++) {
        barriers[i].oldLayout=VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL;
        barriers[i].newLayout=VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL;
        barriers[i].srcAccessMask=VK_ACCESS_TRANSFER_WRITE_BIT;
        barriers[i].dstAccessMask=VK_ACCESS_TRANSFER_READ_BIT;
        CmdPipelineBarrier(cmd, stage, stage, 0, 0, NULL, 0, NULL, 1, &barriers[i]);
        if (i==0) {
            VkImageBlit blit = {.srcSubresource=layers, .dstSubresource=layers,
                .srcOffsets={{0,0,0},{WIDTH,HEIGHT,1}}, .dstOffsets={{0,0,0},{WIDTH,HEIGHT,1}}};
            CmdBlitImage(cmd, images[0], VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL, images[1],
                         VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, 1, &blit, VK_FILTER_NEAREST);
        }
    }
    CmdCopyImageToBuffer(cmd, images[1], VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL, buffers[1], 1, &region);
    VkMemoryBarrier readback = {.sType=VK_STRUCTURE_TYPE_MEMORY_BARRIER,
        .srcAccessMask=VK_ACCESS_TRANSFER_WRITE_BIT, .dstAccessMask=VK_ACCESS_HOST_READ_BIT};
    CmdPipelineBarrier(cmd, stage, VK_PIPELINE_STAGE_HOST_BIT, 0, 1, &readback, 0, NULL, 0, NULL);
    OK(EndCommandBuffer(cmd));
    VkSubmitInfo submitBlit = {.sType=VK_STRUCTURE_TYPE_SUBMIT_INFO,
        .commandBufferCount=1, .pCommandBuffers=&cmd};
    VkFence blitDone;
    VkFenceCreateInfo createDone = {.sType=VK_STRUCTURE_TYPE_FENCE_CREATE_INFO};
    OK(CreateFence(device, &createDone, NULL, &blitDone));
    struct timespec start, stop;
    REQUIRE(clock_gettime(CLOCK_MONOTONIC, &start) == 0);
    OK(QueueSubmit(queues[0], 1, &submitBlit, blitDone));
    OK(WaitForFences(device, 1, &blitDone, VK_TRUE, 5000000000ULL));
    REQUIRE(clock_gettime(CLOCK_MONOTONIC, &stop) == 0);
    printf("Transfer and conversion %.3f ms\n",
           (stop.tv_sec-start.tv_sec)*1000.0 + (stop.tv_nsec-start.tv_nsec)/1000000.0);
    void *pixels;
    OK(MapMemory(device, memory[1], 0, length, 0, &pixels));
    unsigned wrong=0, padding=0;
    for (unsigned y=0; y<HEIGHT; y++) for (unsigned x=0; x<STRIDE; x++) {
        const uint8_t *p = (const uint8_t *)pixels + 4*(y*STRIDE+x);
        if (x >= WIDTH) {
            for (int c=0; c<4; c++) padding += p[c] != 0x5a;
        } else if (p[0] != (uint8_t)(3*x+7*y+17) || p[1] != (uint8_t)(y ^ (x>>4)) ||
                   p[2] != (uint8_t)(x ^ (y>>3)) || p[3] != ((y&1) ? 255 : (uint8_t)(x+y))) {
            if (!wrong) printf("First error (%u,%u) bytes %u %u %u %u\n", x,y,p[0],p[1],p[2],p[3]);
            wrong++;
        }
    }
    UnmapMemory(device, memory[1]);
    DestroyFence(device, blitDone, NULL);
    for (unsigned i=0; i<2; i++) {
        DestroyImage(device, images[i], NULL);
        FreeMemory(device, allocations[i], NULL);
    }
    printf("Mismatched pixels %u, modified padding bytes %u\n", wrong, padding);
    REQUIRE(!wrong && !padding);
    printf("PASS %s %dx%d, %d pixels and %d padding bytes\n",
           direction, WIDTH, HEIGHT, WIDTH*HEIGHT, (STRIDE-WIDTH)*HEIGHT*4);
