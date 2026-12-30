// The initial 128x128 draw populated the cache. Keep the same shaders,
// pipeline, viewport and readback. Change only the size of the backing
// image to exercise both sides of each limit, then reuse the small image.
{
    const VkExtent3D sizes[] = {{192,192,1}, {193,192,1}, {192,193,1},
                                {1536,2048,1}, {128,128,1}};
    VK(FreeCommandBuffers);
    for (unsigned i=0; i<sizeof(sizes)/sizeof(sizes[0]); ++i) {
        VkImage image;
        VkImageView image_view;
        VkFramebuffer framebuffer;
        VkDeviceMemory storage;
        desc.extent=sizes[i];
        OK(CreateImage(device, &desc, NULL, &image));
        GetImageMemoryRequirements(device, image, &req);
        REQUIRE(req.memoryTypeBits & (1u << type));
        mi.allocationSize=req.size;
        OK(AllocateMemory(device, &mi, NULL, &storage));
        OK(BindImageMemory(device, image, storage, 0));
        vi.image=image;
        OK(CreateImageView(device, &vi, NULL, &image_view));
        fi.pAttachments=&image_view;
        OK(CreateFramebuffer(device, &fi, NULL, &framebuffer));
        VkCommandBuffer next;
        OK(AllocateCommandBuffers(device, &alloc, &next));
        OK(BeginCommandBuffer(next, &start));
        rp.framebuffer=framebuffer;
        CmdBeginRenderPass(next, &rp, VK_SUBPASS_CONTENTS_INLINE);
        CmdBindPipeline(next, VK_PIPELINE_BIND_POINT_GRAPHICS, pipeline);
        CmdDraw(next, 6, 1, 0, 0);
        CmdEndRenderPass(next);
        CmdCopyImageToBuffer(next, image, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL, buffers[0], 1, &copy);
        CmdPipelineBarrier(next, VK_PIPELINE_STAGE_TRANSFER_BIT, VK_PIPELINE_STAGE_HOST_BIT, 0,
                           1, &host, 0, NULL, 0, NULL);
        OK(EndCommandBuffer(next));
        info.pCommandBuffers=&next;
        void *mapped;
        OK(MapMemory(device, memory[0], 0, length, 0, &mapped));
        memset(mapped, 0x55, length);
        OK(QueueSubmit(queues[0], 1, &info, VK_NULL_HANDLE));
        OK(DeviceWaitIdle(device));
        unsigned mismatches=0;
        for (unsigned y=0; y<SIDE; ++y) for (unsigned x=0; x<SIDE; ++x) {
            uint32_t expected=0xff000000u;
            if (x>=16 && x<96 && y>=32 && y<112)
                expected |= 0xff0000u | (y>=64 ? 0xff00u : 0) | (x>=64 ? 0xffu : 0);
            mismatches += ((const uint32_t *)mapped)[y*SIDE+x] != expected;
        }
        UnmapMemory(device, memory[0]);
        printf("Target %ux%u, mismatched viewport pixels %u\n",
               sizes[i].width, sizes[i].height, mismatches);
        REQUIRE(!mismatches);
        FreeCommandBuffers(device, pool, 1, &next);
        DestroyFramebuffer(device, framebuffer, NULL);
        DestroyImageView(device, image_view, NULL);
        DestroyImage(device, image, NULL);
        FreeMemory(device, storage, NULL);
    }
    puts("PASS small to large to small with one pipeline");
}
