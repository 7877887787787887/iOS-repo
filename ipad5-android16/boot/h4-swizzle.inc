	// Full 2D copies only. Let the generic routine handle transforms,
	// partial regions, filters, layers, depth, sRGB and multisampling.
	auto whole = [](const VkOffset3D (&offset)[2], VkExtent3D extent) {
		return offset[0].x == 0 && offset[0].y == 0 && offset[0].z == 0 &&
		       offset[1].x == static_cast<int32_t>(extent.width) &&
		       offset[1].y == static_cast<int32_t>(extent.height) && offset[1].z == 1;
	};
	if(filter == VK_FILTER_NEAREST && srcAspect == VK_IMAGE_ASPECT_COLOR_BIT &&
	   dstAspect == VK_IMAGE_ASPECT_COLOR_BIT &&
	   src->getImageType() == VK_IMAGE_TYPE_2D && dst->getImageType() == VK_IMAGE_TYPE_2D &&
	   src->getSampleCount() == 1 && dst->getSampleCount() == 1 &&
	   region.srcSubresource.layerCount == 1 && region.dstSubresource.layerCount == 1 &&
	   ((srcFormat == VK_FORMAT_R8G8B8A8_UNORM && dstFormat == VK_FORMAT_B8G8R8A8_UNORM) ||
	    (srcFormat == VK_FORMAT_B8G8R8A8_UNORM && dstFormat == VK_FORMAT_R8G8B8A8_UNORM)) &&
	   whole(region.srcOffsets, srcExtent) && whole(region.dstOffsets, srcExtent) &&
	   whole(region.dstOffsets, dst->getMipLevelExtent(dstAspect, region.dstSubresource.mipLevel)))
	{
		VkImageSubresource from = { srcAspect, region.srcSubresource.mipLevel, region.srcSubresource.baseArrayLayer };
		VkImageSubresource to = { dstAspect, region.dstSubresource.mipLevel, region.dstSubresource.baseArrayLayer };
		auto in = static_cast<const uint8_t *>(src->getTexelPointer({ 0, 0, 0 }, from));
		auto out = static_cast<uint8_t *>(dst->getTexelPointer({ 0, 0, 0 }, to));
		const size_t inputPitch = src->rowPitchBytes(srcAspect, from.mipLevel);
		const size_t outputPitch = dst->rowPitchBytes(dstAspect, to.mipLevel);
		using Bytes = uint8_t __attribute__((vector_size(16)));
		for(uint32_t y = 0; y < srcExtent.height; y++)
		{
			const auto *s = in + y * inputPitch;
			auto *d = out + y * outputPitch;
			uint32_t x = 0;
			for(; x + 4 <= srcExtent.width; x += 4)
			{
				Bytes v;
				__builtin_memcpy(&v, s + x * 4, sizeof(v));
				v = __builtin_shufflevector(v, v, 2,1,0,3, 6,5,4,7, 10,9,8,11, 14,13,12,15);
				__builtin_memcpy(d + x * 4, &v, sizeof(v));
			}
			for(; x < srcExtent.width; x++)
			{
				d[4*x] = s[4*x+2];
				d[4*x+1] = s[4*x+1];
				d[4*x+2] = s[4*x];
				d[4*x+3] = s[4*x+3];
			}
		}
		dst->contentsChanged({ dstAspect, to.mipLevel, 1, to.arrayLayer, 1 });
		return;
	}
