/* Host fixture. The build script inserts the actual prototype functions. */
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdlib.h>
#include <unistd.h>
#include <fcntl.h>
#include <errno.h>
#include <inttypes.h>
#include <limits.h>
#include <dlfcn.h>
#include <string.h>
#define DRM_FORMAT_MOD_INVALID UINT64_C(0x00ffffffffffffff)

typedef int VkResult;
typedef int VkFormat;
typedef uint32_t VkImageUsageFlags;
typedef uint32_t VkImageCreateFlags;
typedef uint64_t VkDeviceSize;
typedef void *VkDevice;
typedef void *VkDeviceMemory;
typedef struct { int unused; } VkAllocationCallbacks;
typedef struct Base { int sType; const struct Base *pNext; } Base;
typedef struct { int sType; const void *pNext; uint64_t allocationSize; uint32_t memoryTypeIndex; } VkMemoryAllocateInfo;
typedef struct { int sType; const void *pNext; VkDeviceMemory memory; } VkMemoryGetAndroidHardwareBufferInfoANDROID;
typedef struct { int sType; const void *pNext; int handleType; int fd; } VkImportMemoryFdInfoKHR;
typedef struct { int sType; const void *pNext; uint32_t handleTypes; } VkExportMemoryAllocateInfo;
typedef struct AHardwareBuffer { int refs; int fd; int fds; uint32_t format; uint64_t usage; uint32_t width, height, layers, stride; } AHardwareBuffer;
typedef struct { uint32_t format; uint64_t usage; uint32_t width, height, layers, stride; } AHardwareBuffer_Desc;
struct pvr_image { struct { struct { uint32_t width, height; } extent; uint32_t array_layers; VkFormat format; VkImageUsageFlags usage; VkImageCreateFlags create_flags; uint32_t mip_levels, samples; } vk;
                   uint64_t size, alignment, dev_addr; void *vma; int memlayout;
                   struct { uint32_t pitch, offset; } mip_levels[1]; };
typedef struct { int sType; const void *pNext; void *image; void *buffer; } VkMemoryDedicatedAllocateInfo;
typedef struct { int sType; const void *pNext; AHardwareBuffer *buffer; } VkImportAndroidHardwareBufferInfoANDROID;
typedef struct { int numFds; int data[1]; } native_handle_t;
enum { VK_SUCCESS=0, VK_ERROR_OUT_OF_HOST_MEMORY=-1, VK_ERROR_OUT_OF_DEVICE_MEMORY=-2,
       VK_ERROR_INVALID_EXTERNAL_HANDLE=-3, VK_ERROR_FEATURE_NOT_PRESENT=-8, VK_ERROR_FORMAT_NOT_SUPPORTED=-11, VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO=1,
       VK_STRUCTURE_TYPE_WSI_MEMORY_ALLOCATE_INFO_MESA=2, VK_STRUCTURE_TYPE_IMPORT_MEMORY_FD_INFO_KHR=3,
       VK_STRUCTURE_TYPE_EXPORT_MEMORY_ALLOCATE_INFO=4, VK_STRUCTURE_TYPE_IMPORT_ANDROID_HARDWARE_BUFFER_INFO_ANDROID=5,
       VK_EXTERNAL_MEMORY_HANDLE_TYPE_OPAQUE_FD_BIT=1, VK_EXTERNAL_MEMORY_HANDLE_TYPE_DMA_BUF_BIT_EXT=2,
       VK_EXTERNAL_MEMORY_HANDLE_TYPE_ANDROID_HARDWARE_BUFFER_BIT_ANDROID=4,
       VK_OBJECT_TYPE_DEVICE_MEMORY=1, PVR_WINSYS_BO_FLAG_CPU_ACCESS=1,
       VK_STRUCTURE_TYPE_MEMORY_DEDICATED_ALLOCATE_INFO=6,
       AHARDWAREBUFFER_FORMAT_BLOB=0x21, AHARDWAREBUFFER_FORMAT_R8G8B8A8_UNORM=1,
       AHARDWAREBUFFER_FORMAT_R8G8B8X8_UNORM=2, AHARDWAREBUFFER_FORMAT_B8G8R8A8_UNORM=5,
       AHARDWAREBUFFER_USAGE_GPU_DATA_BUFFER=1<<24,
       AHARDWAREBUFFER_USAGE_GPU_SAMPLED_IMAGE=1<<8, AHARDWAREBUFFER_USAGE_GPU_FRAMEBUFFER=1<<9,
       VK_FORMAT_UNDEFINED=0, VK_FORMAT_RGBA=37, VK_FORMAT_BGRA=44,
       VK_IMAGE_USAGE_SAMPLED_BIT=1<<2, VK_IMAGE_USAGE_INPUT_ATTACHMENT_BIT=1<<7,
       VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT=1<<4, VK_IMAGE_USAGE_DEPTH_STENCIL_ATTACHMENT_BIT=1<<5,
       VK_IMAGE_USAGE_STORAGE_BIT=1<<3, VK_IMAGE_CREATE_CUBE_COMPATIBLE_BIT=1<<4,
       VK_IMAGE_CREATE_PROTECTED_BIT=1<<11, AHARDWAREBUFFER_USAGE_GPU_CUBE_MAP=1<<25,
       AHARDWAREBUFFER_USAGE_PROTECTED_CONTENT=1<<14, VK_SAMPLE_COUNT_1_BIT=1,
       PVR_MEMLAYOUT_LINEAR=1, DRM_FORMAT_ABGR8888=11, DRM_FORMAT_XBGR8888=12,
       DRM_FORMAT_ARGB8888=13, DRM_FORMAT_MOD_LINEAR=0, U_GRALLOC_TYPE_AUTO=0 };
#define VK_NULL_HANDLE NULL
enum pvr_winsys_bo_type { PVR_WINSYS_BO_TYPE_GPU, PVR_WINSYS_BO_TYPE_DISPLAY };
struct pvr_winsys_bo { uint64_t size; void *map; };
struct pvr_winsys;
struct ops { VkResult (*buffer_create_from_fd)(struct pvr_winsys *, int, struct pvr_winsys_bo **);
             VkResult (*buffer_create)(struct pvr_winsys *, uint64_t, uint64_t, int, int, struct pvr_winsys_bo **);
             void (*buffer_destroy)(struct pvr_winsys_bo *); void (*buffer_unmap)(struct pvr_winsys_bo *); };
struct pvr_winsys { int display_fd; uint64_t page_size; struct ops *ops; };
struct pvr_device_memory { int base; struct pvr_winsys_bo *bo; AHardwareBuffer *ahb;
                           struct pvr_image *ahb_image; bool ahb_exportable, ahb_image_bound; };
struct pvr_device { int vk; struct pvr_winsys *ws; struct { struct { uint64_t page_size; } *general_heap; } heaps;
                    struct { uint64_t heap_used; struct { uint32_t memoryTypeCount; struct { uint64_t size; } memoryHeaps[1]; } memory; } *pdevice; };
static int fail_import, destroy_count, close_count, import_count, allocate_count;
static AHardwareBuffer *next_allocation;
static AHardwareBuffer *vk_alloc_ahardware_buffer(const VkMemoryAllocateInfo *info) {
    (void)info; allocate_count++;
    if (next_allocation) next_allocation->refs=1;
    return next_allocation;
}
static uint64_t mock_size = 16384;
static native_handle_t handle;
static const native_handle_t *AHardwareBuffer_getNativeHandle(AHardwareBuffer *a) {
    handle.numFds=a->fds; handle.data[0]=a->fd; return &handle;
}
static void AHardwareBuffer_describe(AHardwareBuffer *a, AHardwareBuffer_Desc *desc) {
    desc->format=a->format; desc->usage=a->usage;
    desc->width=a->width; desc->height=a->height; desc->layers=a->layers; desc->stride=a->stride;
}
static VkFormat vk_ahb_format_to_image_format(uint32_t format) {
    return format==1 ? VK_FORMAT_RGBA : format==5 ? VK_FORMAT_BGRA : VK_FORMAT_UNDEFINED;
}
static uint64_t vk_image_usage_to_ahb_usage(VkImageCreateFlags create, VkImageUsageFlags usage) {
    uint64_t out=0;
    if (usage & (VK_IMAGE_USAGE_SAMPLED_BIT | VK_IMAGE_USAGE_INPUT_ATTACHMENT_BIT))
        out |= AHARDWAREBUFFER_USAGE_GPU_SAMPLED_IMAGE;
    if (usage & (VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT | VK_IMAGE_USAGE_DEPTH_STENCIL_ATTACHMENT_BIT))
        out |= AHARDWAREBUFFER_USAGE_GPU_FRAMEBUFFER;
    if (usage & VK_IMAGE_USAGE_STORAGE_BIT) out |= AHARDWAREBUFFER_USAGE_GPU_DATA_BUFFER;
    if (create & VK_IMAGE_CREATE_CUBE_COMPATIBLE_BIT) out |= AHARDWAREBUFFER_USAGE_GPU_CUBE_MAP;
    if (create & VK_IMAGE_CREATE_PROTECTED_BIT) out |= AHARDWAREBUFFER_USAGE_PROTECTED_CONTENT;
    return out ? out : AHARDWAREBUFFER_USAGE_GPU_SAMPLED_IMAGE;
}
struct u_gralloc { int unused; };
struct u_gralloc_buffer_handle { const native_handle_t *handle; int hal_format, pixel_stride; };
struct u_gralloc_buffer_basic_info { uint32_t drm_fourcc; uint64_t modifier; int num_planes, fds[4], offsets[4], strides[4]; };
static int layout_case, gralloc_destroy_count;
static struct u_gralloc fake_gralloc;
static struct u_gralloc *u_gralloc_create(int type) {
    assert(type==U_GRALLOC_TYPE_AUTO); return layout_case==1 ? NULL : &fake_gralloc;
}
static int u_gralloc_get_buffer_basic_info(struct u_gralloc *g, struct u_gralloc_buffer_handle *h,
                                           struct u_gralloc_buffer_basic_info *out) {
    assert(g==&fake_gralloc && h->handle);
    if (layout_case==2) return -1;
    out->num_planes=layout_case==3 ? 2 : 1;
    out->modifier=layout_case==4 ? 7 : (layout_case==8 || layout_case==10) ? DRM_FORMAT_MOD_INVALID : DRM_FORMAT_MOD_LINEAR;
    out->drm_fourcc=layout_case==5 ? 99 : h->hal_format==1 ? DRM_FORMAT_ABGR8888 :
                    h->hal_format==2 ? DRM_FORMAT_XBGR8888 : DRM_FORMAT_ARGB8888;
    out->offsets[0]=layout_case==6 ? 4 : 0;
    out->strides[0]=h->pixel_stride*4 + (layout_case==7 ? 4 : 0);
    out->fds[0]=h->handle->data[0] + ((layout_case==9 || layout_case==10) ? 1 : 0);
    return 0;
}
static void u_gralloc_destroy(struct u_gralloc **g) {
    assert(*g==&fake_gralloc); *g=NULL; gralloc_destroy_count++;
}
static void AHardwareBuffer_acquire(AHardwareBuffer *a) { a->refs++; }
static void AHardwareBuffer_release(AHardwareBuffer *a) { a->refs--; }
static VkResult import_bo(struct pvr_winsys *ws, int fd, struct pvr_winsys_bo **out) {
    (void)ws; assert(fd>=0); import_count++; if (fail_import) return VK_ERROR_INVALID_EXTERNAL_HANDLE;
    *out=calloc(1,sizeof(**out)); assert(*out); (*out)->size=mock_size; return VK_SUCCESS;
}
static VkResult create_bo(struct pvr_winsys *w,uint64_t s,uint64_t a,int t,int f,struct pvr_winsys_bo **o) {
    (void)w;(void)s;(void)a;(void)t;(void)f;(void)o; assert(0); return -1;
}
static void destroy_bo(struct pvr_winsys_bo *bo) { destroy_count++; free(bo); }
static void unmap_bo(struct pvr_winsys_bo *bo) { (void)bo; assert(0); }
static int fake_close(int fd) { close_count++; return close(fd); }
#define close fake_close
#define __ANDROID__ 1
#define PVR_FROM_HANDLE(type,name,value) struct type *name=(value)
#define vk_foreach_struct_const(var,start) for (const Base *var=(start);var;var=var->pNext)
#define vk_object_alloc(v,a,s,t) calloc(1,(s))
#define vk_object_free(v,a,p) free(p)
#define vk_error(d,e) (e)
#define vk_errorf(d,e,...) (e)
#define vk_debug_ignored_stype(x) ((void)(x))
#define ALIGN_POT(v,a) (((v)+(a)-1)&~((a)-1))
#define p_atomic_add_return(p,v) (*(p)+=(v))
#define p_atomic_add(p,v) (*(p)+=(v))
#define pvr_device_memory_to_handle(p) ((VkDeviceMemory)(p))
static int provider_available, provider_accept, provider_calls, provider_closes;
static int fake_query(const native_handle_t *h, uint32_t fourcc, uint32_t w, uint32_t hgt, uint64_t pitch) {
    assert(h == &handle && fourcc == DRM_FORMAT_ABGR8888 && w == 128 &&
           (hgt == 32 || hgt == 64) && pitch == 512);
    provider_calls++; return provider_accept;
}
static void *fake_dlopen(const char *name, int flags) {
    assert(!strcmp(name,"libj72t_mapper5.so") && flags==(RTLD_NOW | RTLD_LOCAL | RTLD_NODELETE));
    return provider_available ? &handle : NULL;
}
static void *fake_dlsym(void *lib, const char *name) {
    assert(lib == &handle && !strcmp(name,"j72_pvr_mapper5_query")); return (void *)fake_query;
}
static int fake_dlclose(void *lib) { assert(lib == &handle); provider_closes++; return 0; }
#define dlopen fake_dlopen
#define dlsym fake_dlsym
#define dlclose fake_dlclose
#include "pvr-ahb-functions.inc"
typedef struct { void *image; void *memory; uint64_t memoryOffset; } VkBindImageMemoryInfo;
static int bind_calls, fail_bind_at, unbind_calls;
static VkResult pvr_bind_memory(struct pvr_device *d, struct pvr_device_memory *mem, uint64_t offset,
                                uint64_t size, uint64_t alignment, void **vma, uint64_t *addr)
{
    (void)d;(void)mem;(void)offset;(void)size;(void)alignment;
    bind_calls++;
    if (bind_calls==fail_bind_at) return VK_ERROR_OUT_OF_DEVICE_MEMORY;
    *vma=(void *)1; *addr=1; return VK_SUCCESS;
}
static void pvr_unbind_memory(struct pvr_device *d, void *vma)
{ (void)d;(void)vma; unbind_calls++; }
#include "pvr-image-bind.inc"
#undef close

int main(void) {
    struct ops ops={import_bo,create_bo,destroy_bo,unmap_bo};
    struct pvr_winsys ws={-1,4096,&ops};
    struct pvr_device d={0};
    __typeof__(*d.pdevice) pd={0};
    __typeof__(*d.heaps.general_heap) heap={4096};
    d.ws=&ws; d.pdevice=&pd; d.heaps.general_heap=&heap;
    pd.memory.memoryTypeCount=1; pd.memory.memoryHeaps[0].size=32768;
    char path[]="/tmp/pvr-ahb-fixture-XXXXXX";
    int fds[2]; fds[0]=mkstemp(path); assert(fds[0]>=0 && unlink(path)==0);
    assert(ftruncate(fds[0],16384)==0); fds[1]=dup(fds[0]); assert(fds[1]>=0);
    AHardwareBuffer ahb={0,fds[0],1,AHARDWAREBUFFER_FORMAT_BLOB,AHARDWAREBUFFER_USAGE_GPU_DATA_BUFFER,128,64,1,128};
    VkImportAndroidHardwareBufferInfoANDROID ai={5,NULL,&ahb};
    VkMemoryAllocateInfo info={1,&ai,16384,0}; VkDeviceMemory out=NULL;
    VkExportMemoryAllocateInfo ex={4,NULL,4};
    assert(pvr_AllocateMemory(&d,&info,NULL,&out)==VK_SUCCESS && out && ahb.refs==1);
    assert(close_count==0 && fcntl(fds[0],F_GETFD)>=0);
    VkMemoryGetAndroidHardwareBufferInfoANDROID get={0,NULL,out};
    AHardwareBuffer *returned=NULL;
    assert(pvr_GetMemoryAndroidHardwareBufferANDROID(&d,&get,&returned)==VK_ERROR_INVALID_EXTERNAL_HANDLE);
    assert(returned==NULL && ahb.refs==1);
    assert(pvr_GetMemoryAndroidHardwareBufferANDROID(&d,NULL,&returned)==VK_ERROR_INVALID_EXTERNAL_HANDLE);
    assert(pvr_GetMemoryAndroidHardwareBufferANDROID(&d,&get,NULL)==VK_ERROR_INVALID_EXTERNAL_HANDLE);
    get.memory=NULL; returned=&ahb;
    assert(pvr_GetMemoryAndroidHardwareBufferANDROID(&d,&get,&returned)==VK_ERROR_INVALID_EXTERNAL_HANDLE);
    assert(returned==NULL);
    free_memory(&d,out,NULL); assert(ahb.refs==0 && destroy_count==1 && pd.heap_used==0);
    fail_import=1; out=NULL;
    assert(pvr_AllocateMemory(&d,&info,NULL,&out)==VK_ERROR_INVALID_EXTERNAL_HANDLE && !out && ahb.refs==0);
    fail_import=0; mock_size=1;
    assert(pvr_AllocateMemory(&d,&info,NULL,&out)==VK_ERROR_INVALID_EXTERNAL_HANDLE && ahb.refs==0);
    mock_size=16384; pd.memory.memoryHeaps[0].size=1;
    assert(pvr_AllocateMemory(&d,&info,NULL,&out)==VK_ERROR_OUT_OF_DEVICE_MEMORY && ahb.refs==0 && pd.heap_used==0);
    pd.memory.memoryHeaps[0].size=32768; ahb.fds=0;
    assert(pvr_AllocateMemory(&d,&info,NULL,&out)==VK_ERROR_INVALID_EXTERNAL_HANDLE);
    ahb.fds=1; ai.buffer=NULL;
    assert(pvr_AllocateMemory(&d,&info,NULL,&out)==VK_ERROR_INVALID_EXTERNAL_HANDLE);
    ai.buffer=&ahb;
    int before=import_count;
    ahb.format=1;
    assert(pvr_AllocateMemory(&d,&info,NULL,&out)==VK_ERROR_INVALID_EXTERNAL_HANDLE);
    ahb.format=AHARDWAREBUFFER_FORMAT_BLOB; ahb.usage=0;
    assert(pvr_AllocateMemory(&d,&info,NULL,&out)==VK_ERROR_INVALID_EXTERNAL_HANDLE);
    assert(import_count==before && ahb.refs==0 && close_count==0);
    ahb.usage=AHARDWAREBUFFER_USAGE_GPU_DATA_BUFFER;
    struct pvr_image image={.vk={.extent={128,32},.array_layers=1,.format=VK_FORMAT_RGBA,.mip_levels=1,.samples=1},
                            .size=16384,.memlayout=PVR_MEMLAYOUT_LINEAR,.mip_levels={{.pitch=512}}};
    VkMemoryDedicatedAllocateInfo dedicated={6,NULL,&image,NULL};
    VkMemoryDedicatedAllocateInfo duplicate={6,NULL,&image,NULL};
    ai.pNext=&dedicated; dedicated.pNext=&duplicate;
    assert(pvr_AllocateMemory(&d,&info,NULL,&out)==VK_ERROR_INVALID_EXTERNAL_HANDLE);
    dedicated.pNext=&ex; ahb.format=1; ahb.usage=0; out=NULL;
    assert(pvr_AllocateMemory(&d,&info,NULL,&out)==VK_ERROR_INVALID_EXTERNAL_HANDLE);
    ahb.usage=AHARDWAREBUFFER_USAGE_GPU_SAMPLED_IMAGE;
    ahb.width=129; assert(pvr_AllocateMemory(&d,&info,NULL,&out)==VK_ERROR_INVALID_EXTERNAL_HANDLE);
    ahb.width=128; ahb.height=33;
    assert(pvr_AllocateMemory(&d,&info,NULL,&out)==VK_ERROR_INVALID_EXTERNAL_HANDLE);
    ahb.height=32; ahb.layers=2;
    assert(pvr_AllocateMemory(&d,&info,NULL,&out)==VK_ERROR_INVALID_EXTERNAL_HANDLE);
    ahb.layers=1; image.vk.format=VK_FORMAT_BGRA;
    assert(pvr_AllocateMemory(&d,&info,NULL,&out)==VK_ERROR_INVALID_EXTERNAL_HANDLE);
    image.vk.format=VK_FORMAT_RGBA;
    image.vk.usage=VK_IMAGE_USAGE_SAMPLED_BIT | VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT;
    assert(pvr_AllocateMemory(&d,&info,NULL,&out)==VK_ERROR_INVALID_EXTERNAL_HANDLE);
    ahb.usage |= AHARDWAREBUFFER_USAGE_GPU_FRAMEBUFFER;
    image.vk.create_flags=VK_IMAGE_CREATE_CUBE_COMPATIBLE_BIT | VK_IMAGE_CREATE_PROTECTED_BIT;
    assert(pvr_AllocateMemory(&d,&info,NULL,&out)==VK_ERROR_INVALID_EXTERNAL_HANDLE);
    ahb.usage |= AHARDWAREBUFFER_USAGE_GPU_CUBE_MAP | AHARDWAREBUFFER_USAGE_PROTECTED_CONTENT;
    assert(pvr_AllocateMemory(&d,&info,NULL,&out)==VK_SUCCESS && out && ahb.refs==1);
    get.memory=out; returned=&ahb;
    assert(pvr_GetMemoryAndroidHardwareBufferANDROID(&d,&get,&returned)==VK_ERROR_INVALID_EXTERNAL_HANDLE);
    assert(returned==NULL && ahb.refs==1);
    struct pvr_image wrong_image=image;
    VkBindImageMemoryInfo binding={&wrong_image,out,0};
    assert(pvr_BindImageMemory2(&d,1,&binding)==VK_ERROR_INVALID_EXTERNAL_HANDLE && bind_calls==0);
    binding.image=&image; binding.memoryOffset=1;
    assert(pvr_BindImageMemory2(&d,1,&binding)==VK_ERROR_INVALID_EXTERNAL_HANDLE && bind_calls==0);
    binding.memoryOffset=0;
    assert(pvr_BindImageMemory2(&d,1,&binding)==VK_SUCCESS);
    assert(pvr_GetMemoryAndroidHardwareBufferANDROID(&d,&get,&returned)==VK_SUCCESS);
    assert(returned==&ahb && ahb.refs==2);
    AHardwareBuffer_release(returned); free_memory(&d,out,NULL); out=NULL; assert(ahb.refs==0);
    struct pvr_image image2=image;
    VkDeviceMemory first=NULL, second_memory=NULL;
    dedicated.image=&image;
    assert(pvr_AllocateMemory(&d,&info,NULL,&first)==VK_SUCCESS);
    dedicated.image=&image2;
    assert(pvr_AllocateMemory(&d,&info,NULL,&second_memory)==VK_SUCCESS);
    VkBindImageMemoryInfo batch[2]={{&image,first,0},{&image2,second_memory,0}};
    fail_bind_at=bind_calls+2;
    assert(pvr_BindImageMemory2(&d,2,batch)==VK_ERROR_OUT_OF_DEVICE_MEMORY);
    assert(unbind_calls==1);
    get.memory=first; returned=&ahb;
    assert(pvr_GetMemoryAndroidHardwareBufferANDROID(&d,&get,&returned)==VK_ERROR_INVALID_EXTERNAL_HANDLE);
    get.memory=second_memory;
    assert(pvr_GetMemoryAndroidHardwareBufferANDROID(&d,&get,&returned)==VK_ERROR_INVALID_EXTERNAL_HANDLE);
    free_memory(&d,first,NULL); free_memory(&d,second_memory,NULL);
    assert(ahb.refs==0); fail_bind_at=0; dedicated.image=&image;
    image.vk.usage=0; image.vk.create_flags=0;
    image.vk.format=VK_FORMAT_BGRA; ahb.format=5;
    assert(pvr_AllocateMemory(&d,&info,NULL,&out)==VK_SUCCESS && out && ahb.refs==1);
    free_memory(&d,out,NULL); out=NULL; assert(ahb.refs==0);
    /* The former fixture accepted a 128x64 32-bit image backed by 16 KiB.
     * Check row bounds separately from the driver's own image size. */
    image.vk.extent.height=64; ahb.height=64; image.size=16384;
    before=import_count;
    assert(pvr_AllocateMemory(&d,&info,NULL,&out)==VK_ERROR_INVALID_EXTERNAL_HANDLE);
    assert(import_count==before && ahb.refs==0 && close_count==0);
    image.vk.extent.height=32; ahb.height=32; image.size=32768;
    assert(pvr_AllocateMemory(&d,&info,NULL,&out)==VK_ERROR_INVALID_EXTERNAL_HANDLE);
    image.size=16384; image.vk.extent.width=129; ahb.width=129;
    assert(pvr_AllocateMemory(&d,&info,NULL,&out)==VK_ERROR_INVALID_EXTERNAL_HANDLE);
    image.vk.extent.width=128; ahb.width=128; image.vk.extent.height=0; ahb.height=0;
    assert(pvr_AllocateMemory(&d,&info,NULL,&out)==VK_ERROR_INVALID_EXTERNAL_HANDLE);
    assert(import_count==before && ahb.refs==0 && close_count==0);
    image.vk.extent.height=32; ahb.height=32;
    image.vk.format=VK_FORMAT_RGBA;
    assert(pvr_AllocateMemory(&d,&info,NULL,&out)==VK_ERROR_INVALID_EXTERNAL_HANDLE);
    ahb.format=1; image.vk.format=VK_FORMAT_UNDEFINED;
    assert(pvr_AllocateMemory(&d,&info,NULL,&out)==VK_SUCCESS && out && ahb.refs==1);
    free_memory(&d,out,NULL); out=NULL; assert(ahb.refs==0);
    image.vk.format=VK_FORMAT_RGBA; ahb.format=999;
    assert(pvr_AllocateMemory(&d,&info,NULL,&out)==VK_ERROR_FORMAT_NOT_SUPPORTED);
    ahb.format=1;
    int before_layout=import_count;
    for (layout_case=1;layout_case<=7;layout_case++) {
        assert(pvr_AllocateMemory(&d,&info,NULL,&out)==VK_ERROR_INVALID_EXTERNAL_HANDLE);
        assert(import_count==before_layout && ahb.refs==0);
    }
    provider_available=1; provider_accept=1; layout_case=9; out=NULL;
    assert(pvr_AllocateMemory(&d,&info,NULL,&out)==VK_ERROR_INVALID_EXTERNAL_HANDLE);
    assert(import_count==before_layout && provider_calls==0 && ahb.refs==0);
    layout_case=10;
    assert(pvr_AllocateMemory(&d,&info,NULL,&out)==VK_ERROR_INVALID_EXTERNAL_HANDLE);
    assert(import_count==before_layout && provider_calls==0 && ahb.refs==0);
    for (layout_case=1; layout_case<=2; ++layout_case) {
        assert(pvr_AllocateMemory(&d,&info,NULL,&out)==VK_ERROR_INVALID_EXTERNAL_HANDLE);
        assert(import_count==before_layout && provider_calls==0 && ahb.refs==0);
    }
    layout_case=8;
    assert(pvr_AllocateMemory(&d,&info,NULL,&out)==VK_SUCCESS && out && ahb.refs==1);
    assert(provider_calls==1 && provider_closes==1);
    free_memory(&d,out,NULL); out=NULL;
    /* A provider accepting layout metadata cannot waive backing bounds. */
    image.vk.extent.height=64; ahb.height=64;
    before=import_count;
    assert(pvr_AllocateMemory(&d,&info,NULL,&out)==VK_ERROR_INVALID_EXTERNAL_HANDLE);
    assert(provider_calls==2 && provider_closes==2 && import_count==before && ahb.refs==0);
    image.vk.extent.height=32; ahb.height=32;
    layout_case=4;
    assert(pvr_AllocateMemory(&d,&info,NULL,&out)==VK_ERROR_INVALID_EXTERNAL_HANDLE);
    assert(provider_calls==2 && provider_closes==2);
    layout_case=8; provider_accept=0;
    assert(pvr_AllocateMemory(&d,&info,NULL,&out)==VK_ERROR_INVALID_EXTERNAL_HANDLE);
    assert(provider_calls==3 && provider_closes==3 && ahb.refs==0);
    provider_available=0; provider_accept=0;
    layout_case=0; image.memlayout=2;
    assert(pvr_AllocateMemory(&d,&info,NULL,&out)==VK_ERROR_FORMAT_NOT_SUPPORTED);
    image.memlayout=PVR_MEMLAYOUT_LINEAR;
    image.vk.mip_levels=2;
    assert(pvr_AllocateMemory(&d,&info,NULL,&out)==VK_ERROR_FORMAT_NOT_SUPPORTED);
    image.vk.mip_levels=1; image.vk.samples=2;
    assert(pvr_AllocateMemory(&d,&info,NULL,&out)==VK_ERROR_FORMAT_NOT_SUPPORTED);
    image.vk.samples=1; image.mip_levels[0].offset=4;
    assert(pvr_AllocateMemory(&d,&info,NULL,&out)==VK_ERROR_FORMAT_NOT_SUPPORTED);
    image.mip_levels[0].offset=0; ahb.stride=UINT32_MAX;
    assert(pvr_AllocateMemory(&d,&info,NULL,&out)==VK_ERROR_FORMAT_NOT_SUPPORTED);
    ahb.stride=128;
    ai.pNext=NULL; ahb.format=AHARDWAREBUFFER_FORMAT_BLOB;
    before=import_count; info.memoryTypeIndex=1;
    assert(pvr_AllocateMemory(&d,&info,NULL,&out)==VK_ERROR_INVALID_EXTERNAL_HANDLE);
    info.memoryTypeIndex=UINT32_MAX;
    assert(pvr_AllocateMemory(&d,&info,NULL,&out)==VK_ERROR_INVALID_EXTERNAL_HANDLE);
    assert(import_count==before && ahb.refs==0 && close_count==0);
    info.memoryTypeIndex=0; info.allocationSize=8192;
    assert(pvr_AllocateMemory(&d,&info,NULL,&out)==VK_ERROR_INVALID_EXTERNAL_HANDLE);
    info.allocationSize=32768;
    assert(pvr_AllocateMemory(&d,&info,NULL,&out)==VK_ERROR_INVALID_EXTERNAL_HANDLE);
    assert(import_count==before && ahb.refs==0 && close_count==0);
    int unseekable[2]; assert(pipe(unseekable)==0);
    ahb.fd=unseekable[0]; info.allocationSize=16384;
    assert(pvr_AllocateMemory(&d,&info,NULL,&out)==VK_ERROR_INVALID_EXTERNAL_HANDLE);
    assert(import_count==before && ahb.refs==0 && close_count==0);
    assert(close(unseekable[0])==0 && close(unseekable[1])==0);
    ahb.fd=fds[0]; info.allocationSize=UINT64_MAX;
    assert(pvr_AllocateMemory(&d,&info,NULL,&out)==VK_ERROR_INVALID_EXTERNAL_HANDLE);
    assert(import_count==before && ahb.refs==0 && close_count==0);
    info.allocationSize=16384;
    VkImportAndroidHardwareBufferInfoANDROID second={5,NULL,&ahb}; ai.pNext=&second;
    assert(pvr_AllocateMemory(&d,&info,NULL,&out)==VK_ERROR_INVALID_EXTERNAL_HANDLE);
    assert(import_count==before && ahb.refs==0 && close_count==0);
    VkImportMemoryFdInfoKHR fi={3,NULL,2,fds[0]}; ai.pNext=&fi;
    assert(pvr_AllocateMemory(&d,&info,NULL,&out)==VK_ERROR_INVALID_EXTERNAL_HANDLE);
    assert(close_count==0 && fcntl(fds[0],F_GETFD)>=0);
    ai.pNext=NULL;
    AHardwareBuffer created={0,fds[0],1,AHARDWAREBUFFER_FORMAT_BLOB,AHARDWAREBUFFER_USAGE_GPU_DATA_BUFFER,16384,1,1,16384};
    next_allocation=&created; info.pNext=&ex; info.allocationSize=4096; out=NULL;
    assert(pvr_AllocateMemory(&d,&info,NULL,&out)==VK_SUCCESS && out && created.refs==1);
    get.memory=out; returned=NULL;
    assert(pvr_GetMemoryAndroidHardwareBufferANDROID(&d,&get,&returned)==VK_SUCCESS);
    assert(returned==&created && created.refs==2);
    AHardwareBuffer_release(returned); free_memory(&d,out,NULL);
    assert(created.refs==0 && close_count==0 && pd.heap_used==0);
    fail_import=1; out=NULL;
    assert(pvr_AllocateMemory(&d,&info,NULL,&out)==VK_ERROR_INVALID_EXTERNAL_HANDLE);
    assert(created.refs==0 && close_count==0); fail_import=0;
    mock_size=1;
    assert(pvr_AllocateMemory(&d,&info,NULL,&out)==VK_ERROR_INVALID_EXTERNAL_HANDLE);
    assert(created.refs==0 && close_count==0); mock_size=16384;
    pd.memory.memoryHeaps[0].size=1;
    assert(pvr_AllocateMemory(&d,&info,NULL,&out)==VK_ERROR_OUT_OF_DEVICE_MEMORY);
    assert(created.refs==0 && close_count==0 && pd.heap_used==0);
    pd.memory.memoryHeaps[0].size=32768;
    next_allocation=NULL;
    assert(pvr_AllocateMemory(&d,&info,NULL,&out)==VK_ERROR_OUT_OF_HOST_MEMORY);
    next_allocation=&created;
    int allocs=allocate_count; info.allocationSize=(uint64_t)UINT32_MAX+1;
    assert(pvr_AllocateMemory(&d,&info,NULL,&out)==VK_ERROR_FEATURE_NOT_PRESENT && allocate_count==allocs);
    info.allocationSize=0;
    assert(pvr_AllocateMemory(&d,&info,NULL,&out)==VK_ERROR_FEATURE_NOT_PRESENT && allocate_count==allocs);
    info.allocationSize=16384; dedicated.pNext=NULL; ex.pNext=&dedicated;
    assert(pvr_AllocateMemory(&d,&info,NULL,&out)==VK_ERROR_FEATURE_NOT_PRESENT && allocate_count==allocs);
    info.allocationSize=0; image.size=16384; image.alignment=4096;
    image.vk.format=VK_FORMAT_BGRA; created.format=5;
    created.usage=AHARDWAREBUFFER_USAGE_GPU_FRAMEBUFFER;
    created.width=128; created.height=32; created.layers=1; created.stride=128; out=NULL;
    assert(pvr_AllocateMemory(&d,&info,NULL,&out)==VK_SUCCESS && out && created.refs==1);
    get.memory=out; returned=&created;
    assert(pvr_GetMemoryAndroidHardwareBufferANDROID(&d,&get,&returned)==VK_ERROR_INVALID_EXTERNAL_HANDLE);
    assert(returned==NULL && created.refs==1);
    VkBindImageMemoryInfo exported_binding={&image,out,0};
    assert(pvr_BindImageMemory2(&d,1,&exported_binding)==VK_SUCCESS);
    assert(pvr_GetMemoryAndroidHardwareBufferANDROID(&d,&get,&returned)==VK_SUCCESS);
    assert(returned==&created && created.refs==2);
    AHardwareBuffer_release(returned); free_memory(&d,out,NULL); out=NULL; assert(created.refs==0);
    mock_size=8192;
    assert(pvr_AllocateMemory(&d,&info,NULL,&out)==VK_ERROR_INVALID_EXTERNAL_HANDLE);
    assert(created.refs==0 && close_count==0); mock_size=16384;
    image.size=0; allocs=allocate_count;
    assert(pvr_AllocateMemory(&d,&info,NULL,&out)==VK_ERROR_INVALID_EXTERNAL_HANDLE && allocate_count==allocs);
    image.size=16384; info.allocationSize=16384;
    VkExportMemoryAllocateInfo duplicate_export={4,NULL,4}; ex.pNext=&duplicate_export;
    assert(pvr_AllocateMemory(&d,&info,NULL,&out)==VK_ERROR_INVALID_EXTERNAL_HANDLE && allocate_count==allocs);
    ex.pNext=&fi;
    assert(pvr_AllocateMemory(&d,&info,NULL,&out)==VK_ERROR_FEATURE_NOT_PRESENT && allocate_count==allocs);
    ex.pNext=NULL; ai.pNext=&ex; info.pNext=&ai; out=NULL;
    ahb.usage=AHARDWAREBUFFER_USAGE_GPU_DATA_BUFFER;
    assert(pvr_AllocateMemory(&d,&info,NULL,&out)==VK_SUCCESS && ahb.refs==1);
    get.memory=out; returned=NULL;
    assert(pvr_GetMemoryAndroidHardwareBufferANDROID(&d,&get,&returned)==VK_SUCCESS);
    assert(returned==&ahb && ahb.refs==2);
    AHardwareBuffer_release(returned);
    free_memory(&d,out,NULL); assert(ahb.refs==0);
    ai.pNext=NULL; info.pNext=&fi; out=NULL;
    before=import_count; info.allocationSize=UINT64_MAX;
    assert(pvr_AllocateMemory(&d,&info,NULL,&out)==VK_ERROR_INVALID_EXTERNAL_HANDLE);
    assert(import_count==before && close_count==0);
    info.allocationSize=16384;
    assert(pvr_AllocateMemory(&d,&info,NULL,&out)==VK_SUCCESS && out);
    assert(close_count==1 && fcntl(fds[0],F_GETFD)==-1 && errno==EBADF);
    get.memory=out; returned=&ahb;
    assert(pvr_GetMemoryAndroidHardwareBufferANDROID(&d,&get,&returned)==VK_ERROR_INVALID_EXTERNAL_HANDLE);
    assert(returned==NULL);
    free_memory(&d,out,NULL);
    assert(pd.heap_used==0 && ahb.refs==0);
    assert(close(fds[1])==0);
    return 0;
}
