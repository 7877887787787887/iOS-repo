// SPDX-License-Identifier: GPL-2.0
// One producer per open, only in the disposable J72t VKMS guest.
#include <linux/dma-fence.h>
#include <linux/file.h>
#include <linux/miscdevice.h>
#include <linux/module.h>
#include <linux/of.h>
#include <linux/slab.h>
#include <linux/sync_file.h>

struct vm_producer {
    struct dma_fence fence;
    spinlock_t lock;
};

static const char *vm_name(struct dma_fence *f)
{
    return "j72t-vm-producer";
}

// dma_fence's default release frees the allocation with kfree_rcu.
// Keep the fence first and the module resident for any exported files.
static const struct dma_fence_ops vm_ops = {
    .get_driver_name = vm_name,
    .get_timeline_name = vm_name,
};

static int vm_open(struct inode *inode, struct file *file)
{
    struct vm_producer *p = kzalloc(sizeof(*p), GFP_KERNEL);

    if (!p)
        return -ENOMEM;
    spin_lock_init(&p->lock);
    dma_fence_init(&p->fence, &vm_ops, &p->lock, dma_fence_context_alloc(1), 1);
    file->private_data = &p->fence;
    return 0;
}

static long vm_ioctl(struct file *file, unsigned int cmd, unsigned long arg)
{
    struct dma_fence *f = file->private_data;
    struct sync_file *sync;
    int fd;

    if (cmd == _IO('J', 2)) {
        dma_fence_signal(f);
        return 0;
    }
    if (cmd != _IO('J', 1))
        return -ENOTTY;
    fd = get_unused_fd_flags(O_CLOEXEC);
    if (fd < 0)
        return fd;
    sync = sync_file_create(f);
    if (!sync) {
        put_unused_fd(fd);
        return -ENOMEM;
    }
    fd_install(fd, sync->file);
    return fd;
}

static int vm_release(struct inode *inode, struct file *file)
{
    struct dma_fence *f = file->private_data;

    if (!dma_fence_is_signaled(f))
        dma_fence_signal(f);
    dma_fence_put(f);
    return 0;
}

static const struct file_operations vm_files = {
    .owner = THIS_MODULE,
    .open = vm_open,
    .release = vm_release,
    .unlocked_ioctl = vm_ioctl,
};

static struct miscdevice vm_dev = {
    .minor = MISC_DYNAMIC_MINOR,
    .name = "j72t-vm-fence",
    .fops = &vm_files,
    .mode = 0600,
};

static int __init vm_init(void)
{
    if (!of_device_is_compatible(of_root, "linux,dummy-virt") ||
        !of_device_is_compatible(of_root, "apple,j72t") ||
        !of_device_is_compatible(of_root, "j72t,ipc-fence-test"))
        return -ENODEV;
    return misc_register(&vm_dev);
}
module_init(vm_init);
MODULE_DESCRIPTION("J72t virtual display test producer fence");
MODULE_LICENSE("GPL");
