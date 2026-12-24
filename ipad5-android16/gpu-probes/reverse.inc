 GET(GetPhysicalDeviceQueueFamilyProperties);GET(GetPhysicalDeviceMemoryProperties);GET(CreateDevice);GET(GetDeviceProcAddr);
 uint32_t n=0;GetPhysicalDeviceQueueFamilyProperties(gpu,&n,NULL);assert(n&&n<=64);
 VkQueueFamilyProperties families[64];GetPhysicalDeviceQueueFamilyProperties(gpu,&n,families);
 uint32_t q=0;while(q<n && !(families[q].queueFlags & VK_QUEUE_GRAPHICS_BIT))q++;assert(q<n);
 float priority=1;
 VkDeviceQueueCreateInfo qi={.sType=VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO,.queueFamilyIndex=q,.queueCount=1,.pQueuePriorities=&priority};
const char *names[]={"VK_KHR_external_memory_fd","VK_EXT_external_memory_dma_buf"};
 VkDeviceCreateInfo di={.enabledExtensionCount=2,.ppEnabledExtensionNames=names,.sType=VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO,.queueCreateInfoCount=1,.pQueueCreateInfos=&qi};
 VkDevice dev;
 #define OK(x) do{VkResult res=(x);if(res){printf("%s failed %d\n",#x,res);return 10;}}while(0)
 OK(CreateDevice(gpu,&di,NULL,&dev));puts("device created");
 #define DEV(x) PFN_vk##x x=(PFN_vk##x)GetDeviceProcAddr(dev,"vk"#x);assert(x)
 DEV(GetDeviceQueue);DEV(CreateBuffer);DEV(GetBufferMemoryRequirements);DEV(AllocateMemory);DEV(BindBufferMemory);DEV(MapMemory);DEV(CreateCommandPool);DEV(AllocateCommandBuffers);DEV(BeginCommandBuffer);DEV(CmdFillBuffer);DEV(CmdPipelineBarrier);DEV(EndCommandBuffer);DEV(QueueSubmit);DEV(QueueWaitIdle);DEV(UnmapMemory);DEV(DestroyBuffer);DEV(FreeMemory);DEV(DestroyCommandPool);DEV(DestroyDevice);
 VkQueue queue;GetDeviceQueue(dev,q,0,&queue);
VkExternalMemoryBufferCreateInfo ex={.sType=VK_STRUCTURE_TYPE_EXTERNAL_MEMORY_BUFFER_CREATE_INFO,.handleTypes=VK_EXTERNAL_MEMORY_HANDLE_TYPE_DMA_BUF_BIT_EXT};
 VkBuffer buf;VkBufferCreateInfo bi={.pNext=&ex,.sType=VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO,.size=12582912,.usage=VK_BUFFER_USAGE_TRANSFER_DST_BIT,.sharingMode=VK_SHARING_MODE_EXCLUSIVE};
 OK(CreateBuffer(dev,&bi,NULL,&buf));
 VkMemoryRequirements req;GetBufferMemoryRequirements(dev,buf,&req);
 VkPhysicalDeviceMemoryProperties mem;GetPhysicalDeviceMemoryProperties(gpu,&mem);
 uint32_t i=0,flags=VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT|VK_MEMORY_PROPERTY_HOST_COHERENT_BIT;
 for(;i<mem.memoryTypeCount;i++)if((req.memoryTypeBits&(1u<<i))&&(mem.memoryTypes[i].propertyFlags&flags)==flags)break;
 assert(i<mem.memoryTypeCount);
VkExportMemoryAllocateInfo exp={.sType=VK_STRUCTURE_TYPE_EXPORT_MEMORY_ALLOCATE_INFO,.handleTypes=VK_EXTERNAL_MEMORY_HANDLE_TYPE_DMA_BUF_BIT_EXT};
 VkMemoryAllocateInfo ai={.pNext=&exp,.sType=VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO,.allocationSize=req.size,.memoryTypeIndex=i};
 VkDeviceMemory alloc;OK(AllocateMemory(dev,&ai,NULL,&alloc));OK(BindBufferMemory(dev,buf,alloc,0));
 void *mapped;OK(MapMemory(dev,alloc,0,12582912,0,&mapped));memset(mapped,0,12582912);
 VkCommandPool pool;VkCommandPoolCreateInfo pi={.sType=VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO,.queueFamilyIndex=q};
 OK(CreateCommandPool(dev,&pi,NULL,&pool));
 VkCommandBuffer cmd;VkCommandBufferAllocateInfo ca={.sType=VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO,.commandPool=pool,.level=VK_COMMAND_BUFFER_LEVEL_PRIMARY,.commandBufferCount=1};
 OK(AllocateCommandBuffers(dev,&ca,&cmd));VkCommandBufferBeginInfo begin={.sType=VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};OK(BeginCommandBuffer(cmd,&begin));
ai.pNext=NULL;
#include "native.inc"
 VkMemoryBarrier barrier={.sType=VK_STRUCTURE_TYPE_MEMORY_BARRIER,.srcAccessMask=VK_ACCESS_TRANSFER_WRITE_BIT,.dstAccessMask=VK_ACCESS_HOST_READ_BIT};
 CmdPipelineBarrier(cmd,VK_PIPELINE_STAGE_TRANSFER_BIT,VK_PIPELINE_STAGE_HOST_BIT,0,1,&barrier,0,NULL,0,NULL);
 OK(EndCommandBuffer(cmd));VkSubmitInfo sub={.sType=VK_STRUCTURE_TYPE_SUBMIT_INFO,.commandBufferCount=1,.pCommandBuffers=&cmd};
 OK(QueueSubmit(queue,1,&sub,VK_NULL_HANDLE));OK(QueueWaitIdle(queue));
 for(i=0;i<3145728;i++)assert(((uint32_t*)mapped)[i]==0xffff0000);
 puts("PASS BGRA image 3145728/3145728 words on graphics queue");
#include "export.inc"
DestroyImage(dev,image,NULL);FreeMemory(dev,imem,NULL);
 DestroyCommandPool(dev,pool,NULL);UnmapMemory(dev,alloc);DestroyBuffer(dev,buf,NULL);FreeMemory(dev,alloc,NULL);DestroyDevice(dev,NULL);
