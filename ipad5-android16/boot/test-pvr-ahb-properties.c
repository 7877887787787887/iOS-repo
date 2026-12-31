/* Host fixture for Mesa's actual patched AHB properties entry point. */
#define VK_USE_PLATFORM_ANDROID_KHR 1
#include <vulkan/vulkan.h>
#include <assert.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

typedef struct { int numFds; int data[1]; } native_handle_t;
struct AHardwareBuffer { int exists, fds, fd; };
static native_handle_t handle;
static const native_handle_t *AHardwareBuffer_getNativeHandle(const struct AHardwareBuffer *buffer)
{
    if (!buffer->exists) return NULL;
    handle.numFds=buffer->fds; handle.data[0]=buffer->fd; return &handle;
}
struct vk_physical_device { struct { void (*GetPhysicalDeviceMemoryProperties)(VkPhysicalDevice, VkPhysicalDeviceMemoryProperties *); } dispatch_table; };
struct vk_device { struct vk_physical_device *physical; };
static uint32_t count;
static int fail_format;
static void properties(VkPhysicalDevice ignored, VkPhysicalDeviceMemoryProperties *p)
{ (void)ignored; memset(p,0,sizeof(*p)); p->memoryTypeCount=count; }
static VkResult get_ahb_buffer_format_properties2(struct vk_device *d, const struct AHardwareBuffer *b,
                                                    VkAndroidHardwareBufferFormatProperties2ANDROID *p)
{
    (void)d;(void)b;
    if (fail_format) return VK_ERROR_FORMAT_NOT_SUPPORTED;
    p->format=VK_FORMAT_B8G8R8A8_UNORM;
    p->externalFormat=5;
    p->formatFeatures=VK_FORMAT_FEATURE_2_SAMPLED_IMAGE_BIT;
    return VK_SUCCESS;
}
static VkFormatFeatureFlags vk_format_features2_to_features(VkFormatFeatureFlags2 flags)
{ return (VkFormatFeatureFlags)flags; }
#define VK_FROM_HANDLE(type,name,value) struct type *name=(void *)(value)
static void *find_property(void *chain, VkStructureType type)
{
    for (VkBaseOutStructure *p=chain; p; p=p->pNext)
        if (p->sType==type) return p;
    return NULL;
}
#define vk_find_struct(chain,type) find_property((chain), VK_STRUCTURE_TYPE_##type)
#include "pvr-ahb-properties.inc"

int main(void)
{
    char path[]="/tmp/pvr-properties-XXXXXX";
    int fd=mkstemp(path); assert(fd>=0 && unlink(path)==0 && ftruncate(fd,16384)==0);
    struct vk_physical_device physical={{properties}};
    struct vk_device device={&physical};
    struct AHardwareBuffer buffer={1,1,fd};
    VkAndroidHardwareBufferPropertiesANDROID out={.sType=VK_STRUCTURE_TYPE_ANDROID_HARDWARE_BUFFER_PROPERTIES_ANDROID};
    count=1;
    assert(vk_common_GetAndroidHardwareBufferPropertiesANDROID((VkDevice)&device,&buffer,&out)==VK_SUCCESS);
    assert(out.allocationSize==16384 && out.memoryTypeBits==1);
    VkAndroidHardwareBufferFormatPropertiesANDROID fmt={.sType=VK_STRUCTURE_TYPE_ANDROID_HARDWARE_BUFFER_FORMAT_PROPERTIES_ANDROID};
    out.pNext=&fmt;
    assert(vk_common_GetAndroidHardwareBufferPropertiesANDROID((VkDevice)&device,&buffer,&out)==VK_SUCCESS);
    assert(fmt.format==VK_FORMAT_B8G8R8A8_UNORM && fmt.externalFormat==5 &&
           fmt.formatFeatures==VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT);
    VkAndroidHardwareBufferFormatProperties2ANDROID fmt2={.sType=VK_STRUCTURE_TYPE_ANDROID_HARDWARE_BUFFER_FORMAT_PROPERTIES_2_ANDROID};
    out.pNext=&fmt2;
    assert(vk_common_GetAndroidHardwareBufferPropertiesANDROID((VkDevice)&device,&buffer,&out)==VK_SUCCESS);
    assert(fmt2.format==VK_FORMAT_B8G8R8A8_UNORM && fmt2.externalFormat==5);
    fail_format=1;
    assert(vk_common_GetAndroidHardwareBufferPropertiesANDROID((VkDevice)&device,&buffer,&out)==VK_ERROR_FORMAT_NOT_SUPPORTED);
    fail_format=0; out.pNext=NULL;
    count=32;
    assert(vk_common_GetAndroidHardwareBufferPropertiesANDROID((VkDevice)&device,&buffer,&out)==VK_SUCCESS);
    assert(out.memoryTypeBits==UINT32_MAX);
    count=33;
    assert(vk_common_GetAndroidHardwareBufferPropertiesANDROID((VkDevice)&device,&buffer,&out)==VK_ERROR_INVALID_EXTERNAL_HANDLE);
    count=0;
    assert(vk_common_GetAndroidHardwareBufferPropertiesANDROID((VkDevice)&device,&buffer,&out)==VK_ERROR_INVALID_EXTERNAL_HANDLE);
    count=1; buffer.fds=0;
    assert(vk_common_GetAndroidHardwareBufferPropertiesANDROID((VkDevice)&device,&buffer,&out)==VK_ERROR_INVALID_EXTERNAL_HANDLE);
    buffer.fds=1; buffer.exists=0;
    assert(vk_common_GetAndroidHardwareBufferPropertiesANDROID((VkDevice)&device,&buffer,&out)==VK_ERROR_INVALID_EXTERNAL_HANDLE);
    buffer.exists=1; buffer.fd=-1;
    assert(vk_common_GetAndroidHardwareBufferPropertiesANDROID((VkDevice)&device,&buffer,&out)==VK_ERROR_INVALID_EXTERNAL_HANDLE);
    buffer.fd=fd;
    assert(ftruncate(fd,0)==0);
    assert(vk_common_GetAndroidHardwareBufferPropertiesANDROID((VkDevice)&device,&buffer,&out)==VK_ERROR_INVALID_EXTERNAL_HANDLE);
    assert(ftruncate(fd,16384)==0);
    assert(vk_common_GetAndroidHardwareBufferPropertiesANDROID((VkDevice)&device,NULL,&out)==VK_ERROR_INVALID_EXTERNAL_HANDLE);
    assert(vk_common_GetAndroidHardwareBufferPropertiesANDROID((VkDevice)&device,&buffer,NULL)==VK_ERROR_INVALID_EXTERNAL_HANDLE);
    int pipefd[2]; assert(pipe(pipefd)==0); buffer.fd=pipefd[0];
    assert(vk_common_GetAndroidHardwareBufferPropertiesANDROID((VkDevice)&device,&buffer,&out)==VK_ERROR_INVALID_EXTERNAL_HANDLE);
    assert(close(pipefd[0])==0 && close(pipefd[1])==0 && close(fd)==0);
    return 0;
}
