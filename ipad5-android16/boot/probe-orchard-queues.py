"""Read the J72t Linux PowerVR Vulkan queue family counts and check two independent queue handles."""
import ctypes as c
import os
from pathlib import Path


def main():
    icd = Path("/usr/share/vulkan/icd.d/powervr_mesa_icd.json")
    if (os.geteuid() == 0 or c.sizeof(c.c_void_p) != 8 or not icd.is_file() or
            Path("/proc/device-tree/compatible").read_bytes().split(b"\0")[:2]
            != [b"apple,j72t", b"apple,s8003"]):
        raise SystemExit("Run as an unprivileged user on the J72t S8003 Orchard installation")
    os.environ["VK_DRIVER_FILES"] = str(icd)
    lib = c.CDLL("libvulkan.so.1")
    ptr, uint = c.c_void_p, c.c_uint32

    class InstanceInfo(c.Structure):
        _fields_ = [("type", uint), ("next", ptr), ("flags", uint), ("app", ptr),
                    ("layerCount", uint), ("layers", ptr), ("extensionCount", uint), ("extensions", ptr)]

    class Family(c.Structure):
        _fields_ = [("flags", uint), ("count", uint), ("timestampBits", uint), ("granularity", uint * 3)]

    def bind(name, result, *types):
        f = getattr(lib, name)
        f.argtypes, f.restype = types, result
        return f

    def check(result):
        if result:
            raise RuntimeError(f"Vulkan result {result}")

    create = bind("vkCreateInstance", c.c_int, c.POINTER(InstanceInfo), ptr, c.POINTER(ptr))
    destroy = bind("vkDestroyInstance", None, ptr, ptr)
    devices = bind("vkEnumeratePhysicalDevices", c.c_int, ptr, c.POINTER(uint), c.POINTER(ptr))
    families = bind("vkGetPhysicalDeviceQueueFamilyProperties", None, ptr, c.POINTER(uint), c.POINTER(Family))
    properties = bind("vkGetPhysicalDeviceProperties", None, ptr, ptr)
    class QueueInfo(c.Structure):
        _fields_ = [("type", uint), ("next", ptr), ("flags", uint), ("family", uint),
                    ("count", uint), ("priorities", c.POINTER(c.c_float))]

    class DeviceInfo(c.Structure):
        _fields_ = [("type", uint), ("next", ptr), ("flags", uint), ("count", uint),
                    ("queues", c.POINTER(QueueInfo)), ("layers", uint), ("names", ptr),
                    ("extensions", uint), ("extensionNames", ptr), ("features", ptr)]

    create_device = bind("vkCreateDevice", c.c_int, ptr, c.POINTER(DeviceInfo), ptr, c.POINTER(ptr))
    destroy_device = bind("vkDestroyDevice", None, ptr, ptr)
    get_queue = bind("vkGetDeviceQueue", None, ptr, uint, uint, c.POINTER(ptr))
    instance = ptr()
    check(create(c.byref(InstanceInfo(type=1)), None, c.byref(instance)))
    try:
        count = uint()
        check(devices(instance, c.byref(count), None))
        if count.value != 1:
            raise RuntimeError(f"Expected a single PowerVR device, found {count.value}")
        device = ptr()
        check(devices(instance, c.byref(count), c.byref(device)))
        # VkPhysicalDeviceProperties has five 32-bit words before deviceName.
        storage = (c.c_uint64 * 512)()
        properties(device, storage)
        name = bytes(storage)[20:276].split(b"\0")[0].decode()
        if "PowerVR" not in name:
            raise RuntimeError("Unexpected renderer")
        print("Orchard Vulkan device", name)
        families(device, c.byref(count), None)
        if not 1 <= count.value <= 64:
            raise RuntimeError("Unexpected queue family count")
        rows = (Family * count.value)()
        families(device, c.byref(count), rows)
        for index, row in enumerate(rows[:count.value]):
            print("Family", index, "count", row.count, "flags", hex(row.flags))
        family = next((i for i, r in enumerate(rows[:count.value]) if r.flags & 1 and r.count >= 2), None)
        if family is None:
            raise RuntimeError("No two-queue graphics family")
        # No display surface, command submission or DRM master acquisition.
        queue_info = QueueInfo(type=2, family=family, count=2, priorities=(c.c_float * 2)(0.5, 0.5))
        info = DeviceInfo(type=3, count=1, queues=c.pointer(queue_info))
        logical = ptr()
        check(create_device(device, c.byref(info), None, c.byref(logical)))
        try:
            first, second = ptr(), ptr()
            get_queue(logical, family, 0, c.byref(first))
            get_queue(logical, family, 1, c.byref(second))
            if not first.value or not second.value or first.value == second.value:
                raise RuntimeError("Missing or duplicate Vulkan queue")
            print("PASS created two distinct graphics queues")
        finally:
            destroy_device(logical, None)
    finally:
        destroy(instance, None)


if __name__ == "__main__":
    main()
