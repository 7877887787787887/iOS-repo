#include <drm/drm_fourcc.h>
#include <unistd.h>
#include <linux/dma-buf.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <fcntl.h>
#include <drm/drm.h>
#include <hardware/hwvulkan.h>
#include <stdio.h>
#include <dlfcn.h>
#include <string.h>
#include <assert.h>
int main(int argc,char **argv){
 setbuf(stdout,NULL);
 assert(argc==2);
 void *lib=dlopen(argv[1],RTLD_NOW|RTLD_LOCAL);
 if(!lib){puts(dlerror());return 1;}
 hw_module_t *m=dlsym(lib,HAL_MODULE_INFO_SYM_AS_STR);
 assert(m && !strcmp(m->id,HWVULKAN_HARDWARE_MODULE_ID));
 printf("HAL %s %s\n",m->name,m->author);
 hw_device_t *base=NULL;
 int rc=m->methods->open(m,HWVULKAN_DEVICE_0,&base);
 printf("open %d\n",rc);if(rc || !base)return 2;
 hwvulkan_device_t *d=(hwvulkan_device_t*)base;
 VkApplicationInfo app={.sType=VK_STRUCTURE_TYPE_APPLICATION_INFO,.pApplicationName="j72t-probe",.apiVersion=VK_API_VERSION_1_1};
 VkInstanceCreateInfo ci={.sType=VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO,.pApplicationInfo=&app};
 VkInstance inst;
 VkResult r=d->CreateInstance(&ci,NULL,&inst);
 printf("create %d\n",r);if(r!=VK_SUCCESS)return 3;
 #define GET(x) PFN_vk##x x=(PFN_vk##x)d->GetInstanceProcAddr(inst,"vk"#x);assert(x)
 GET(EnumeratePhysicalDevices);GET(GetPhysicalDeviceProperties);GET(DestroyInstance);
 uint32_t count=0;r=EnumeratePhysicalDevices(inst,&count,NULL);
 printf("enum %d devices %u\n",r,count);
 if(r || count!=1)return 4;
 VkPhysicalDevice gpu;
 if(EnumeratePhysicalDevices(inst,&count,&gpu)!=VK_SUCCESS || count!=1)return 5;
 VkPhysicalDeviceProperties p;
 GetPhysicalDeviceProperties(gpu,&p);
 printf("GPU %s vendor %x type %d api %u.%u\n",p.deviceName,p.vendorID,p.deviceType,VK_VERSION_MAJOR(p.apiVersion),VK_VERSION_MINOR(p.apiVersion));
#if defined(TEST_EXPORT)
#include "reverse.inc"
#elif defined(TEST_FILL)
#include "fill.inc"
#elif defined(TEST_EXT)
#include "ext.inc"
#else
#error Select a GPU test
#endif
 DestroyInstance(inst,NULL);
 if(base->close)base->close(base);
 return p.deviceType==VK_PHYSICAL_DEVICE_TYPE_CPU?6:0;
}
