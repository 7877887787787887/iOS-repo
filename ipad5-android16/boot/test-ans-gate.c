// SPDX-License-Identifier: GPL-2.0-only
// Run generated kernel_kexec and device shutdown dispatch without hardware.
#include <assert.h>
#include <errno.h>
#include <setjmp.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#define EXPORT_SYMBOL_GPL(s)
typedef int atomic_t;
#define ATOMIC_INIT(x) (x)
#define atomic_read(p) (*(p))
#define atomic_set(p,x) (*(p) = (x))
static int atomic_cmpxchg(int *p, int expected, int next) {
    int prev = *p;
    if (prev == expected) *p = next;
    return prev;
}
static bool kexec_in_progress;
#include "j72t-ans-request.inc"
#include "j72t-ans-gate.inc"

struct device_node { const char *name; };
static struct device_node host = {"apple,s8003-pcie"}, mock_dart = {"apple,s5l8960x-dart"};
struct gendisk { int openers, open_mutex; };
struct device {
    struct device *parent;
    struct device_node *of_node;
    unsigned int vendor, device, class;
    struct gendisk disk;
};
struct class_dev_iter { int idx; };
static struct device bridge = {.of_node=&host};
static struct device ep = {.parent=&bridge,.vendor=0x106b,.device=0x2002,.class=0x018002};
static struct device ns[8];
static int count = 7, references;
#define get_device(d) (references++, (d))
#define put_device(d) do { if (d) references--; } while (0)
#define READ_ONCE(x) (x)
static struct gendisk *dead;
#define disk_live(d) (assert((d)->open_mutex), (d) != dead)
#define PCI_VENDOR_ID_APPLE 0x106b
#define of_machine_is_compatible(n) true
#define of_find_node_by_path(s) (strstr(s,"pcie") ? &host : &mock_dart)
#define of_device_is_available(d) true
#define of_device_is_compatible(n,s) (!strcmp((n)->name,s))
#define j72t_ans_flag(n,s) true
#define of_node_put(n) ((void)(n))
#define class_dev_iter_init(it,c,d,t) ((it)->idx=0)
#define class_dev_iter_next(it) ((it)->idx < count ? &ns[(it)->idx++] : NULL)
#define class_dev_iter_exit(it) ((void)(it))
#define dev_to_disk(d) (&(d)->disk)
#define dev_is_pci(d) ((d)->vendor)
#define to_pci_dev(d) (d)
#define mutex_lock(p) do { assert(!*(p)); *(p)=1; } while (0)
#define mutex_unlock(p) do { assert(*(p)); *(p)=0; } while (0)
#define disk_openers(d) (assert((d)->open_mutex), (d)->openers)
struct path { struct mock_dentry *dentry; };
struct mock_sb { unsigned long s_magic; };
struct mock_dentry { struct mock_sb *d_sb; };
static struct mock_sb sb;
static struct mock_dentry entry = {&sb};
static struct { int pid; } task = {1};
static const char *loaded;
#define current (&task)
#define get_fs_root(fs, path) ((path)->dentry = &entry)
#define path_put(path) ((void)(path))
#define TMPFS_MAGIC 0x01021994
#define RAMFS_MAGIC 0x858458f6
#define rcu_read_lock() ((void)0)
#define rcu_read_unlock() ((void)0)
#define find_module(name) (loaded && !strcmp(loaded, name))

enum scenario { GOOD, NO_CHILD, NO_HOST, REVERSED, REPEAT, STOP_FAIL, HOST_FAIL,
                SHARED_POWER, SECONDARY_STUCK, LOST_CLOCK, END };
static enum scenario mode;
static int cold, restarted, transferred;
static int nvme_pci_apple_ans_ops;
struct nvme_dev { int *dma_ops; };
struct pci_dev { struct nvme_dev dev; };
static struct pci_dev disk = {{&nvme_pci_apple_ans_ops}};
#define pci_get_drvdata(d) (&(d)->dev)
#define nvme_disable_prepare_reset(d,s) (cold++)
#define j72t_ans_controller_handoff(d) (mode == STOP_FAIL ? -EIO : 0)
#include "gate-nvme.h"

struct platform_device { int dev; };
struct hardware { int setup_ports; };
struct apple_h9p_pcie {
    struct hardware *hw;
    unsigned int num_ports, enabled_ports, pwrctrl_ports;
    bool pwrctrl_powered;
    struct { bool ready, ans_stopped; } nvmmu;
    void *base_config;
};
static struct hardware hw = {1};
static char config[4];
static struct apple_h9p_pcie mock_pcie = {.hw=&hw,.num_ports=3,.enabled_ports=7,.base_config=config};
static bool no_host;
#define apple_ans_endpoint_host(d) (no_host ? NULL : &mock_pcie)
static unsigned int powered;
static bool cancelled;
static struct platform_device platform;
#define apple_h9p_pcie_lookup(d) ((void)(d), &mock_pcie)
#define apple_s8003_setup_ports 1
#define apple_h9p_pcie_cancel_late_ports(p) (cancelled=true)
#define cancel_delayed_work_sync(w) (cold++)
#define __iomem
#define H9P_CFG_PORT_STRIDE 1
#define BIT(n) (1U << (n))
#define apple_s8003_port_is_on(p,i) (powered & BIT(i))
#define writew(v,p) ((void)cfg)
#define h9p_rmw(...) ((void)0)
static void apple_s8003_port_down(struct apple_h9p_pcie *p, unsigned int port) {
    assert(p && (port || !j72t_ans_sending()));
    if (mode != SECONDARY_STUCK) powered &= ~BIT(port);
}
static int j72t_ans_isolate(struct apple_h9p_pcie *p) {
    assert(p && cancelled);
    return mode == HOST_FAIL || j72t_gate != J72T_WAIT_HOST ? -EIO : 0;
}
static int j72t_ans_port_state(struct apple_h9p_pcie *p, bool isolated) {
    assert(p && isolated && powered == 1);
    return mode == LOST_CLOCK ? -EIO : 0;
}
#define apple_h9p_pcie_pwrctrl_power_off(...) ((void)0)
#define dev_info(...) ((void)0)
#include "j72t-ans-send.inc"
#include "gate-host.h"

static struct image {
    bool file_mode, preserve_context;
    struct { bool j72t_ans; } arch;
} trial = {true,false,{true}}, *kexec_image = &trial;
static jmp_buf halted;
static void kernel_restart_prepare(const char *arg) {
    assert(!strcmp(arg,"kexec reboot"));
    restarted++;
    if (mode == SHARED_POWER) mock_pcie.pwrctrl_ports = 1;
    if (mode == REVERSED) apple_h9p_pcie_shutdown(&platform);
    if (mode != NO_CHILD) nvme_shutdown(&disk);
    if (mode == REPEAT) nvme_shutdown(&disk);
    if (mode != NO_HOST) apple_h9p_pcie_shutdown(&platform);
}
#define kexec_trylock() true
#define kexec_unlock() ((void)0)
#define liveupdate_reboot() 0
#define pr_emerg(...) ((void)0)
#define machine_halt() longjmp(halted,1)
#define cpu_relax() assert(0)
#define migrate_to_reboot_cpu() ((void)0)
#define syscore_shutdown() ((void)0)
#define cpu_hotplug_enable() ((void)0)
#define pr_notice(...) ((void)0)
#define machine_shutdown() ((void)0)
#define kmsg_dump(...) ((void)0)
#define machine_kexec(i) (transferred++)
#include "gate-core.h"

int main(void) {
    bool requested;
    for (int i=0; i<8; i++) ns[i].parent = &ep;
    mock_pcie.nvmmu.ready = true;
    for (count=0; count<=8; count++) {
        if (count == 7) continue;
        assert(kernel_kexec() == -ENODEV && !restarted && !references);
    }
    count = 7;
    struct device other = ep;
    ns[6].parent = &other;
    assert(kernel_kexec() == -ENODEV && !restarted && !references);
    ns[6].parent = &ep;
    dead = &ns[6].disk;
    assert(kernel_kexec() == -EBUSY && !restarted && !references);
    dead = NULL;
    no_host = true;
    assert(kernel_kexec() == -EBUSY && !restarted && !references);
    no_host = false;
    mock_pcie.nvmmu.ready = false;
    assert(kernel_kexec() == -EBUSY && !restarted && !references);
    mock_pcie.nvmmu.ready = true;
    mock_pcie.nvmmu.ans_stopped = true;
    assert(kernel_kexec() == -EBUSY && !restarted && !references);
    mock_pcie.nvmmu.ans_stopped = false;
    mock_pcie.pwrctrl_powered = true;
    assert(kernel_kexec() == -EBUSY && !restarted && !references);
    mock_pcie.pwrctrl_powered = false;
    mock_pcie.pwrctrl_ports = 1;
    assert(kernel_kexec() == -EBUSY && !restarted && !references);
    mock_pcie.pwrctrl_ports = 0;
    puts("PASS early refusal of wrong namespace count, split controller, dead disk, unavailable host, stopped translations and shared power");
    assert(!j72t_ans_request(NULL,&requested) && !requested);
    assert(!j72t_ans_request("rootwait",&requested) && !requested);
    assert(j72t_ans_request("j72t.ans=receive-v1x rootwait",&requested) == -EINVAL);
    assert(j72t_ans_request("j72t.ans=receive-v1 j72t.ans=receive-v1",&requested) == -EINVAL);
    assert(!j72t_ans_request("j72t.ans=receive-v1 rootwait",&requested) && requested);
    ns[1].disk.openers = 1;
    assert(kernel_kexec() == -EBUSY && !restarted && !kexec_in_progress);
    ns[1].disk.openers = 0;
    ep.class = 0x010802;
    assert(kernel_kexec() == -ENODEV && !restarted);
    ep.class = 0x018002;
    sb.s_magic = 0xef53;
    assert(kernel_kexec() == -EBUSY && !restarted);
    sb.s_magic = TMPFS_MAGIC;
    task.pid = 2;
    assert(kernel_kexec() == -EPERM && !restarted);
    task.pid = 1;
    const char *drivers[] = {"powervr", "apple_vxd", "apple_aop"};
    for (int i=0; i<3; i++) {
        loaded = drivers[i];
        assert(kernel_kexec() == -EBUSY && !restarted);
    }
    loaded = NULL;
    assert(!j72t_ans_preflight());
    sb.s_magic = RAMFS_MAGIC;
    for (mode = GOOD; mode < END; mode++) {
        powered = 7;
        cancelled = false;
        mock_pcie.pwrctrl_ports = 0;
        kexec_in_progress = false;
        restarted = transferred = j72t_gate = 0;
        if (!setjmp(halted)) {
            assert(!kernel_kexec());
            assert(mode == GOOD && transferred == 1);
        } else {
            assert(mode != GOOD && !transferred);
        }
        assert(!cold && restarted == 1);
    }
    mode = GOOD;
    trial.arch.j72t_ans = kexec_in_progress = false;
    j72t_gate = transferred = 0;
    assert(!kernel_kexec() && cold == 2 && transferred == 1);
    puts("PASS file request, open namespace refusal, callback order, nine blocked transfers and ordinary kexec");
}
