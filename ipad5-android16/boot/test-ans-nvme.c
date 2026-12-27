// SPDX-License-Identifier: GPL-2.0-only
// Exercise the generated controller routines without accessing any device.
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#define __used
typedef unsigned int u32;
enum nvme_ctrl_state { NVME_CTRL_LIVE, NVME_CTRL_RESETTING, OTHER };
enum { NVME_CC_ENABLE = 1, NVME_CC_SHN_MASK = 3 << 14,
       NVME_CSTS_RDY = 1, NVME_CSTS_CFS = 2, NVME_CSTS_SHST_MASK = 12,
       NVME_CSTS_SHST_CMPLT = 8, NVME_REG_CSTS = 28, NVME_REG_CC = 20 };
enum fault { OK, OUTSIDE, WRONG_BOARD, WRONG_SOC, PREPARE, BUSY, DEAD,
             RACE, NO_QUEUE, DISABLED, FREEZE, DRAIN, SHUTDOWN, STATUS,
             INCOMPLETE, FATAL, WRITE, STUCK, READBACK, ENABLED, SHN,
             RETIRE, FINAL_DRAIN, DART, CONFIRM, END };
static enum fault fault;
static int locked, reads, drains, sleep_calls, confirmations, reports;
static bool kexec_in_progress;
#define kexec_reboot_in_progress() kexec_in_progress
static char trace[64];
static void mark(char ch) {
    size_t n = strlen(trace);
    assert(n + 1 < sizeof(trace));
    trace[n] = ch;
    trace[n+1] = 0;
}
struct device { int id; };
struct pci_dev { int id; };
struct nvme_ctrl;
struct registers {
    int (*reg_read32)(struct nvme_ctrl *, int, u32 *);
    int (*reg_write32)(struct nvme_ctrl *, int, u32);
};
struct nvme_ctrl {
    enum nvme_ctrl_state state;
    const struct registers *ops;
    u32 ctrl_config, queue_count;
    int admin_q;
};
struct nvme_dev;
struct dma {
    int (*retire)(struct nvme_dev *);
    int (*drain)(struct nvme_dev *);
    int (*stopped)(struct nvme_dev *);
};
struct nvme_dev {
    struct device *dev;
    struct nvme_ctrl ctrl;
    const struct dma *dma_ops;
    unsigned char bar[32];
};
static int read_status(struct nvme_ctrl *c, int reg, u32 *value) {
    assert(reg == NVME_REG_CSTS && locked && c);
    if (++reads == 1) {
        *value = fault == INCOMPLETE ? 0 : NVME_CSTS_SHST_CMPLT;
        if (fault == FATAL) *value |= NVME_CSTS_CFS;
        return fault == STATUS ? -EIO : 0;
    }
    *value = fault == STUCK ? NVME_CSTS_RDY : 0;
    return fault == READBACK ? -EIO : 0;
}
static int write_control(struct nvme_ctrl *c, int reg, u32 value) {
    assert(c && locked && reg == NVME_REG_CC && value == 0);
    mark('W');
    return fault == WRITE ? -EIO : 0;
}
#define read_poll_timeout(fn, err, cond, interval, timeout, before, ...) \
    ((err) = fn(__VA_ARGS__), (cond) ? 0 : -ETIMEDOUT)
#define readl(address) (fault == ENABLED ? NVME_CC_ENABLE : fault == SHN ? NVME_CC_SHN_MASK : 0)
static int retire(struct nvme_dev *dev) {
    assert(dev && locked); mark('R'); return fault == RETIRE ? -EIO : 0;
}
static int drain(struct nvme_dev *dev) {
    assert(dev && locked); mark('D');
    return fault == (++drains == 1 ? DRAIN : FINAL_DRAIN) ? -EBUSY : 0;
}
static int stopped(struct nvme_dev *dev) { assert(dev); sleep_calls++; return 0; }
static const struct dma nvme_pci_apple_ans_ops = {retire, drain, stopped};
static int begin(struct device *dev) {
    assert(dev && !locked); mark('B'); return fault == PREPARE ? -EIO : 0;
}
static int confirm(struct device *dev, int result) {
    assert(dev && !locked);
    reports++;
    if (result) return result;
    assert(!strcmp(trace, "BFQSDNWMRDA"));
    confirmations++; return fault == CONFIRM ? -EIO : 0;
}
static bool of_machine_is_compatible(const char *name) {
    return (!strcmp(name, "apple,j72t") && fault != WRONG_BOARD) ||
           (!strcmp(name, "apple,s8003") && fault != WRONG_SOC);
}
static int apple_ans_dart_stop(struct device *dev) {
    assert(dev && locked); mark('A'); return fault == DART ? -EIO : 0;
}
static struct pci_dev pci;
#define to_pci_dev(dev) (&pci)
#define pci_clear_master(pdev) do { assert((pdev) == &pci); mark('M'); } while (0)
#define nvme_ctrl_state(c) ((c)->state)
#define nvme_pci_ctrl_is_dead(d) (fault == DEAD)
#define pci_is_enabled(p) (fault != DISABLED)
#define mutex_lock(m) do { assert(!locked); locked = 1; } while (0)
#define mutex_unlock(m) do { assert(locked); locked = 0; } while (0)
static bool nvme_change_ctrl_state(struct nvme_ctrl *ctrl, enum nvme_ctrl_state state) {
    if (fault == BUSY) return false;
    ctrl->state = fault == RACE ? OTHER : state;
    return true;
}
#define nvme_start_freeze(c) mark('F')
#define nvme_wait_freeze_timeout(c) (fault != FREEZE)
#define nvme_unfreeze(c) mark('U')
#define nvme_quiesce_io_queues(c) mark('Q')
#define nvme_sync_io_queues(c) mark('S')
#define nvme_delete_io_queues(d) ((void)0)
#define nvme_disable_ctrl(c, shutdown) (mark('N'), fault == SHUTDOWN ? -EIO : 0)
#define nvme_poll_irqdisable(q) ((void)0)
#define nvme_suspend_io_queues(d) ((void)0)
#define nvme_suspend_queue(d, q) ((void)0)
#define pci_free_irq_vectors(p) ((void)(p))
#define pci_disable_device(p) ((void)(p))
#define nvme_reap_pending_cqes(d) ((void)0)
#define nvme_cancel_tagset(c) ((void)0)
#define nvme_cancel_admin_tagset(c) ((void)0)
#define nvme_unquiesce_io_queues(c) ((void)0)
#define blk_queue_dying(q) false
#define nvme_unquiesce_admin_queue(c) ((void)0)
#include "nvme-test-routines.h"
int main(void) {
    const struct registers ops = {read_status, write_control};
    struct device device = {0};
    struct nvme_dev dev = { .dev=&device, .dma_ops=&nvme_pci_apple_ans_ops };
    for (fault = OK; fault < END; fault++) {
        kexec_in_progress = fault != OUTSIDE;
        trace[0] = 0;
        reads = drains = confirmations = reports = 0;
        dev.ctrl = (struct nvme_ctrl){NVME_CTRL_LIVE, &ops, NVME_CC_ENABLE | NVME_CC_SHN_MASK, fault != NO_QUEUE, 0};
        int rc = j72t_ans_prepare(&dev, begin, confirm);
        assert(!locked && !sleep_calls);
        assert((rc == 0) == (fault == OK));
        assert(confirmations == (fault == OK || fault == CONFIRM));
        assert(reports == (fault == OK || fault == BUSY || fault >= RACE));
        if (fault > OK && fault < DART) assert(!strchr(trace, 'A'));
        if (fault == FREEZE) assert(!strcmp(trace, "BFU"));
    }
    fault = OK;
    trace[0] = 0;
    reads = drains = 0;
    dev.ctrl.state = NVME_CTRL_RESETTING;
    assert(!__nvme_dev_disable(&dev, true, true, false));
    assert(sleep_calls == 1 && !strchr(trace, 'A'));
    printf("PASS shutdown order, %d failures and separate sleep callback\n", END-1);
}
