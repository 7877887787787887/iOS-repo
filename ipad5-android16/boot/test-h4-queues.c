// Use identical offscreen transfers for Android SwiftShader and Orchard PowerVR.
// This is a single-use offline process. It does not access display or input.
#ifdef __ANDROID__
#include <dlfcn.h>
#include <hardware/hwvulkan.h>
#define GET_PROC hal->GetInstanceProcAddr
#else
#include <vulkan/vulkan.h>
#include <stdlib.h>
#include <unistd.h>
#define GET_PROC vkGetInstanceProcAddr
#endif
#include <stdint.h>
#if defined(J72T_BLIT) || defined(J72T_DRAW)
#include <time.h>
#endif
#ifdef J72T_DRAW
#include "h4-vert.h"
#include "h4-frag.h"
#endif
#include <stdio.h>
#include <string.h>

#define REQUIRE(test) do { if (!(test)) { fprintf(stderr, "Failed at %d: %s\n", __LINE__, #test); return 1; } } while (0)
#define VK(fn) PFN_vk##fn fn = (PFN_vk##fn)GET_PROC(instance, "vk" #fn); REQUIRE(fn)
#define OK(call) REQUIRE((call) == VK_SUCCESS)

int main(int argc, char **argv) {
#ifdef __ANDROID__
    REQUIRE(argc == 2 || (argc == 3 && !strcmp(argv[2], "--all-queues")));
    void *lib = dlopen(argv[1], RTLD_NOW | RTLD_LOCAL);
    if (!lib) { fprintf(stderr, "%s\n", dlerror()); return 1; }
    const hw_module_t *mod = dlsym(lib, HAL_MODULE_INFO_SYM_AS_STR);
    REQUIRE(mod && mod->id && !strcmp(mod->id, HWVULKAN_HARDWARE_MODULE_ID));
    hw_device_t *raw = NULL;
    REQUIRE(mod->methods && mod->methods->open && !mod->methods->open(mod, HWVULKAN_DEVICE_0, &raw));
    hwvulkan_device_t *hal = (hwvulkan_device_t *)raw;
    REQUIRE(hal && hal->CreateInstance && hal->GetInstanceProcAddr);
#else
    (void)argv;
    REQUIRE(argc == 1 && geteuid() != 0);
    FILE *board = fopen("/proc/device-tree/compatible", "rb");
    const char expected[] = "apple,j72t\0apple,s8003";
    char data[sizeof(expected)];
    REQUIRE(board && fread(data, 1, sizeof(data), board) == sizeof(data));
    fclose(board);
    REQUIRE(!memcmp(data, expected, sizeof(data)));
    REQUIRE(!setenv("VK_DRIVER_FILES", "/usr/share/vulkan/icd.d/powervr_mesa_icd.json", 1));
#endif
    VkApplicationInfo app = {.sType=VK_STRUCTURE_TYPE_APPLICATION_INFO, .apiVersion=VK_API_VERSION_1_1,
        .pApplicationName="android framework", .pEngineName="android framework"};
    VkInstanceCreateInfo ii = {.sType=VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO, .pApplicationInfo=&app};
    VkInstance instance;
#ifdef __ANDROID__
    OK(hal->CreateInstance(&ii, NULL, &instance));
#else
    app.pApplicationName = app.pEngineName = "Orchard queue check";
    OK(vkCreateInstance(&ii, NULL, &instance));
#endif
    VK(DestroyInstance); VK(EnumeratePhysicalDevices); VK(GetPhysicalDeviceQueueFamilyProperties2);
    VK(GetPhysicalDeviceMemoryProperties); VK(CreateDevice); VK(DestroyDevice);
    VK(GetDeviceQueue); VK(CreateCommandPool); VK(AllocateCommandBuffers); VK(CreateFence);
    VK(CreateBuffer); VK(GetBufferMemoryRequirements); VK(AllocateMemory); VK(BindBufferMemory);
    VK(MapMemory); VK(BeginCommandBuffer); VK(CmdFillBuffer); VK(CmdPipelineBarrier); VK(EndCommandBuffer);
    VK(CreateSemaphore); VK(DestroySemaphore); VK(CmdCopyBuffer); VK(ResetFences);
    VK(QueueSubmit); VK(WaitForFences); VK(DeviceWaitIdle); VK(UnmapMemory);
    VK(DestroyBuffer); VK(FreeMemory); VK(DestroyCommandPool); VK(DestroyFence);

    uint32_t count = 1;
    VkPhysicalDevice gpu;
    OK(EnumeratePhysicalDevices(instance, &count, &gpu));
    REQUIRE(count == 1);
    VkQueueFamilyProperties2 family = {.sType=VK_STRUCTURE_TYPE_QUEUE_FAMILY_PROPERTIES_2};
    GetPhysicalDeviceQueueFamilyProperties2(gpu, &count, &family);
    REQUIRE(count == 1 && (family.queueFamilyProperties.queueFlags & VK_QUEUE_GRAPHICS_BIT));
    printf("Graphics queue count %u\n", family.queueFamilyProperties.queueCount);
    if (family.queueFamilyProperties.queueCount == 1) {
        DestroyInstance(instance, NULL);
        return 2;
    }
    REQUIRE(family.queueFamilyProperties.queueCount == 2);
#ifdef __ANDROID__
    VkInstance angle;
    VkPhysicalDevice gl;
    app.pEngineName = "ANGLE";
    OK(hal->CreateInstance(&ii, NULL, &angle));
    OK(EnumeratePhysicalDevices(angle, &count, &gl));
    REQUIRE(count == 1);
    GetPhysicalDeviceQueueFamilyProperties2(gl, &count, &family);
    REQUIRE(count == 1 && family.queueFamilyProperties.queueCount == (argc == 3 ? 2u : 1u));
    GetPhysicalDeviceQueueFamilyProperties2(gpu, &count, &family);
    REQUIRE(count == 1 && family.queueFamilyProperties.queueCount == 2);
    DestroyInstance(angle, NULL);
    puts("PASS ANGLE and Android framework have expected queue counts");
#else
    VkPhysicalDeviceProperties props;
    vkGetPhysicalDeviceProperties(gpu, &props);
    printf("Renderer %s\n", props.deviceName);
    REQUIRE(!strcmp(props.deviceName, "PowerVR Apple A9"));
#endif
    float priorities[2] = {0, 0};
    VkDeviceQueueCreateInfo qi = {.sType=VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO,
        .queueCount=2, .pQueuePriorities=priorities};
    VkDeviceCreateInfo di = {.sType=VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO,
        .queueCreateInfoCount=1, .pQueueCreateInfos=&qi};
    VkDevice device;
    OK(CreateDevice(gpu, &di, NULL, &device));
    VkQueue queues[2] = {};
    GetDeviceQueue(device, 0, 0, &queues[0]);
    GetDeviceQueue(device, 0, 1, &queues[1]);
    REQUIRE(queues[0] && queues[1] && queues[0] != queues[1]);
    VkCommandPool pool;
    VkCommandPoolCreateInfo pi = {.sType=VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO};
    OK(CreateCommandPool(device, &pi, NULL, &pool));
    VkCommandBuffer commands[2];
    VkCommandBufferAllocateInfo alloc = {.sType=VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO,
        .commandPool=pool, .level=VK_COMMAND_BUFFER_LEVEL_PRIMARY, .commandBufferCount=2};
    OK(AllocateCommandBuffers(device, &alloc, commands));
    VkPhysicalDeviceMemoryProperties mp;
    GetPhysicalDeviceMemoryProperties(gpu, &mp);
    VkBuffer buffers[2];
    VkDeviceMemory memory[2];
    VkFence fences[2];
    const uint32_t pattern[] = {0x11223344, 0x97abcdef};
#ifdef J72T_BLIT
#ifdef J72T_BLIT_ODD
    enum { WIDTH = 1535, HEIGHT = 2047, STRIDE = 1584 };
#else
    enum { WIDTH = 1536, HEIGHT = 2048, STRIDE = 1584 };
#endif
    const VkDeviceSize length = (VkDeviceSize)STRIDE * HEIGHT * 4;
#else
    const VkDeviceSize length = 65536;
#endif
    for (int i = 0; i < 2; ++i) {
        VkBufferCreateInfo bi = {.sType=VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO,
            .size=length, .usage=VK_BUFFER_USAGE_TRANSFER_DST_BIT | VK_BUFFER_USAGE_TRANSFER_SRC_BIT,
            .sharingMode=VK_SHARING_MODE_EXCLUSIVE};
        OK(CreateBuffer(device, &bi, NULL, &buffers[i]));
        VkMemoryRequirements req;
        GetBufferMemoryRequirements(device, buffers[i], &req);
        const uint32_t want = VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT;
        uint32_t index = 0;
        for (; index < mp.memoryTypeCount; ++index) {
            if ((req.memoryTypeBits & (1u << index)) &&
                (mp.memoryTypes[index].propertyFlags & want) == want) break;
        }
        REQUIRE(index < mp.memoryTypeCount);
        VkMemoryAllocateInfo mi = {.sType=VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO,
            .allocationSize=req.size, .memoryTypeIndex=index};
        OK(AllocateMemory(device, &mi, NULL, &memory[i]));
        OK(BindBufferMemory(device, buffers[i], memory[i], 0));
        VkCommandBufferBeginInfo begin = {.sType=VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};
        OK(BeginCommandBuffer(commands[i], &begin));
        CmdFillBuffer(commands[i], buffers[i], 0, length, pattern[i]);
        VkMemoryBarrier host = {.sType=VK_STRUCTURE_TYPE_MEMORY_BARRIER,
            .srcAccessMask=VK_ACCESS_TRANSFER_WRITE_BIT, .dstAccessMask=VK_ACCESS_HOST_READ_BIT};
        CmdPipelineBarrier(commands[i], VK_PIPELINE_STAGE_TRANSFER_BIT,
                           VK_PIPELINE_STAGE_HOST_BIT, 0, 1, &host, 0, NULL, 0, NULL);
        OK(EndCommandBuffer(commands[i]));
        VkFenceCreateInfo fi = {.sType=VK_STRUCTURE_TYPE_FENCE_CREATE_INFO};
        OK(CreateFence(device, &fi, NULL, &fences[i]));
    }
    for (int i = 0; i < 2; ++i) {
        VkSubmitInfo submit = {.sType=VK_STRUCTURE_TYPE_SUBMIT_INFO,
            .commandBufferCount=1, .pCommandBuffers=&commands[i]};
        OK(QueueSubmit(queues[i], 1, &submit, fences[i]));
    }
    OK(WaitForFences(device, 2, fences, VK_TRUE, 5000000000ULL));
    OK(DeviceWaitIdle(device));
    for (int i = 0; i < 2; ++i) {
        void *mapped;
        OK(MapMemory(device, memory[i], 0, length, 0, &mapped));
        unsigned mismatches = 0;
        for (unsigned j = 0; j < length / 4; ++j)
            mismatches += ((uint32_t *)mapped)[j] != pattern[i];
        printf("Queue %d mismatched words %u\n", i, mismatches);
        REQUIRE(!mismatches);
        UnmapMemory(device, memory[i]);
    }

    // Write fresh data on queue 0, copy the first half to buffer 1 on
    // queue 1, then copy its second half back on queue 0. Each semaphore
    // orders the next transfer. No intermediate host waits or idle calls.
    VkCommandBuffer relay[3];
    alloc.commandBufferCount = 3;
    OK(AllocateCommandBuffers(device, &alloc, relay));
    VkSemaphore sem[2];
    VkSemaphoreCreateInfo si = {.sType=VK_STRUCTURE_TYPE_SEMAPHORE_CREATE_INFO};
    for (int i = 0; i < 2; i++) OK(CreateSemaphore(device, &si, NULL, &sem[i]));
    OK(ResetFences(device, 1, &fences[0]));
    const uint32_t fresh[] = {0x54321abc, 0xcafe6789};
    VkPipelineStageFlags stage = VK_PIPELINE_STAGE_TRANSFER_BIT;
    for (int i = 0; i < 3; i++) {
        VkCommandBufferBeginInfo begin = {.sType=VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};
        OK(BeginCommandBuffer(relay[i], &begin));
        if (!i) {
            for (int j = 0; j < 2; j++) CmdFillBuffer(relay[i], buffers[j], 0, length, fresh[j]);
        } else {
            VkDeviceSize offset = (i - 1) * (length / 2);
            VkBufferCopy part = {.srcOffset=offset, .dstOffset=offset, .size=length/2};
            CmdCopyBuffer(relay[i], buffers[i-1], buffers[2-i], 1, &part);
        }
        VkMemoryBarrier host = {.sType=VK_STRUCTURE_TYPE_MEMORY_BARRIER,
            .srcAccessMask=VK_ACCESS_TRANSFER_WRITE_BIT, .dstAccessMask=VK_ACCESS_HOST_READ_BIT};
        CmdPipelineBarrier(relay[i], stage, VK_PIPELINE_STAGE_HOST_BIT, 0, 1, &host, 0, NULL, 0, NULL);
        OK(EndCommandBuffer(relay[i]));
        VkSubmitInfo submit = {.sType=VK_STRUCTURE_TYPE_SUBMIT_INFO,
            .waitSemaphoreCount=i > 0, .pWaitSemaphores=i ? &sem[i-1] : NULL,
            .pWaitDstStageMask=&stage, .commandBufferCount=1, .pCommandBuffers=&relay[i],
            .signalSemaphoreCount=i < 2, .pSignalSemaphores=i < 2 ? &sem[i] : NULL};
        OK(QueueSubmit(queues[i % 2], 1, &submit, i == 2 ? fences[0] : VK_NULL_HANDLE));
    }
    OK(WaitForFences(device, 1, &fences[0], VK_TRUE, 5000000000ULL));
    OK(DeviceWaitIdle(device));

    for (int i = 0; i < 2; ++i) {
        void *mapped;
        OK(MapMemory(device, memory[i], 0, length, 0, &mapped));
        unsigned mismatches = 0;
        for (unsigned j = 0; j < length / 4; ++j)
            mismatches += ((uint32_t *)mapped)[j] != fresh[j >= length / 8];
        printf("Relay buffer %d mismatched words %u\n", i, mismatches);
        REQUIRE(!mismatches);
        UnmapMemory(device, memory[i]);
        DestroySemaphore(device, sem[i], NULL);
        DestroyFence(device, fences[i], NULL);
    }
#ifdef J72T_BLIT
#include "test-h4-blit.inc"
#elif defined(J72T_DRAW)
#include "test-h4-draw.inc"
#else
    puts("PASS two distinct queues, independent fills and bidirectional semaphore relay, 262144 verified bytes");
#endif
    DestroyCommandPool(device, pool, NULL);
    for (int i = 0; i < 2; ++i) {
        DestroyBuffer(device, buffers[i], NULL);
        FreeMemory(device, memory[i], NULL);
    }
    DestroyDevice(device, NULL);
    DestroyInstance(instance, NULL);
    return 0;
}
