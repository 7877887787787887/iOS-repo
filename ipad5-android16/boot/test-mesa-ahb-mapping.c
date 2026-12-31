/* Tests Mesa's extracted mapping functions against Android NDK constants. */
#include <assert.h>
#include <stdint.h>
#include <vulkan/vulkan.h>
#include "ahb-constants.inc"
#include "mesa-ahb-mapping.inc"

int main(void)
{
    assert(vk_ahb_format_to_image_format(AHARDWAREBUFFER_FORMAT_R8G8B8A8_UNORM) == VK_FORMAT_R8G8B8A8_UNORM);
    assert(vk_ahb_format_to_image_format(AHARDWAREBUFFER_FORMAT_R8G8B8X8_UNORM) == VK_FORMAT_R8G8B8A8_UNORM);
    /* Android's HAL_PIXEL_FORMAT_BGRA_8888 is 5. */
    assert(vk_ahb_format_to_image_format(5) == VK_FORMAT_B8G8R8A8_UNORM);
    assert(vk_image_format_to_ahb_format(VK_FORMAT_B8G8R8A8_UNORM) == 5);
    assert(vk_image_format_to_ahb_format(VK_FORMAT_R8G8B8A8_UNORM) == AHARDWAREBUFFER_FORMAT_R8G8B8A8_UNORM);
    assert(vk_ahb_format_to_image_format(AHARDWAREBUFFER_FORMAT_BLOB) == VK_FORMAT_UNDEFINED);
    assert(vk_ahb_format_to_image_format(UINT32_MAX) == VK_FORMAT_UNDEFINED);
    assert(vk_image_usage_to_ahb_usage(0, VK_IMAGE_USAGE_SAMPLED_BIT) == AHARDWAREBUFFER_USAGE_GPU_SAMPLED_IMAGE);
    assert(vk_image_usage_to_ahb_usage(0, VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT) == AHARDWAREBUFFER_USAGE_GPU_FRAMEBUFFER);
    assert(vk_image_usage_to_ahb_usage(0, VK_IMAGE_USAGE_SAMPLED_BIT | VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT) ==
           (AHARDWAREBUFFER_USAGE_GPU_SAMPLED_IMAGE | AHARDWAREBUFFER_USAGE_GPU_FRAMEBUFFER));
    assert(vk_image_usage_to_ahb_usage(0, VK_IMAGE_USAGE_TRANSFER_SRC_BIT) == AHARDWAREBUFFER_USAGE_GPU_SAMPLED_IMAGE);
    assert(vk_image_usage_to_ahb_usage(VK_IMAGE_CREATE_CUBE_COMPATIBLE_BIT, 0) == AHARDWAREBUFFER_USAGE_GPU_CUBE_MAP);
    return 0;
}
