// SPDX-License-Identifier: GPL-2.0-only
// Simulated host registers for the exact port isolation routine.
#include <assert.h>
#include <stdbool.h>
#include <stdio.h>
#include <errno.h>
#include <stdint.h>
#include <string.h>
typedef uint32_t u32;
#define __iomem
#define __used
#define READ_ONCE(x) (x)
#define WRITE_ONCE(x, v) ((x) = (v))
#define GENMASK(h,l) ((~0U >> (31 - (h))) & (~0U << (l)))
#define PCI_COMMAND 4
#define PCI_PRIMARY_BUS 24
#define S8003_RC_PORT_PWR(n) 0x114
#define S8003_RC_PORT_PWR_ON 1
#define S8003_RC_PORT_PWR_REFCLK_NOGATE 256
#define S8003_PERST_TO_REFCLK_US 60
#define H9P_NVMMU_SART_CTRL 32
#define H9P_PORT_LTSSMCTL 128
#define H9P_PORT_LTSSM_ENABLE 1
#define APPLE_ANS_NVMMU_MAX_REQS 36
#define bitmap_empty(mask, bits) (!(mask))
#define EXPORT_SYMBOL_GPL(name)

enum failure { GOOD, PRECHECK, BUS_INVALID, POWER_INVALID, COMMAND, ROUTE, CLOCK,
               RESET, LINK, SART, LINK_RESTART, FINAL, END };
static enum failure fault;
static u32 cfg[16], rc[128], mmu[16], port[64];
static char trace[32];
static int gpio;
struct hw { bool nvmmu_inv_fifo; int link_settle_ms; };
static const struct hw hardware = {true, 100};
struct apple_h9p_pcie {
    void *base_config, *base_rc, *base_port[1];
    int *perst[1];
    struct { void *base; bool ready, ans_stopped; uint64_t mapped; u32 j72t_phase; } nvmmu;
    const struct hw *hw;
};
struct device { struct apple_h9p_pcie *host; int dart_error, drain_error; };
static struct apple_h9p_pcie *apple_ans_endpoint_host(struct device *d) { return d->host; }
static int apple_ans_dart_can_stop(struct device *d) { return d->dart_error; }
static int apple_ans_nvmmu_drain(struct device *d) { return d->drain_error; }
static int j72t_ans_port_check(struct apple_h9p_pcie *, bool);
static u32 cmpxchg(u32 *p, u32 old, u32 newval) {
    u32 v = *p;
    if (v == old) *p = newval;
    return v;
}
#include "phase-test.h"
static void mark(char x) {
    assert(strlen(trace) < sizeof(trace)-1);
    trace[strlen(trace)] = x;
}
static u32 readl(void *p) { return *(u32 *)p; }
static u32 readw(void *p) { return readl(p) & 0xffff; }
static void writew(u32 v, void *p) {
    assert(p == cfg + 1 && !v);
    mark('C');
    if (fault != COMMAND) cfg[1] &= 0xffff0000;
}
static void writel(u32 v, void *p) {
    if (p == cfg + 6) {
        mark('R');
        assert(v == 0xab000012);
        if (fault != ROUTE) cfg[6] = v;
    } else if (p == rc + 69) {
        mark('P');
        assert(v == 0x501);
        if (fault != CLOCK) rc[69] = v;
    } else {
        mark('S');
        assert(p == mmu + 8 && !v);
        if (fault != SART) mmu[8] = v;
    }
}
static int gpiod_direction_output(int *g, int v) {
    assert(g == &gpio && v == 1);
    mark('G');
    if (fault == RESET) return -EIO;
    *g = v;
    return 0;
}
static int apple_s8003_port_stop(struct apple_h9p_pcie *p, int n) {
    assert(p && !n && gpio == 1);
    mark('L');
    if (fault == LINK) return -ETIMEDOUT;
    if (fault != LINK_RESTART) port[32] = 0;
    return 0;
}
static void fsleep(int n) { assert(n >= 60); mark('W'); }
static int j72t_ans_port_check(struct apple_h9p_pcie *p, bool isolated) {
    if (!p) return -ENODEV;
    if (!isolated) return fault == PRECHECK ? -ENODEV : 0;
    assert(p->nvmmu.j72t_phase == J72T_ISOLATING);
    assert(!p->nvmmu.ready && gpio && !port[32] && !mmu[8] && rc[69] == 0x501);
    mark('V');
    return fault == FINAL ? -EIO : 0;
}
#include "j72t-ans-isolate.inc"

static bool kexec_in_progress;
static int training;
static int j72t_ans_port_state(struct apple_h9p_pcie *p, bool isolated) {
    assert(p && rc[69] == 0x501);
    return gpio == (int)isolated ? 0 : -EIO;
}
static int apple_s8003_start_link(struct apple_h9p_pcie *p, int n) {
    assert(p && n == 0 && gpio && !port[32] && !mmu[8]);
    mark('T');
    port[32] = 1;
    gpio = training == 2;
    return training == 1 ? -ETIMEDOUT : 0;
}
static void msleep(int ms) { assert(ms == 100); mark('W'); }
static int apple_h9p_setup_nvmmu(struct apple_h9p_pcie *p) {
    assert(!strcmp(trace, "TW") && !gpio && port[32]);
    mark('N');
    mmu[8] = training == 5 ? ~0U : 1;
    p->nvmmu.ready = training != 4;
    return training == 3 ? -ENOMEM : 0;
}
#include "j72t-ans-receive.inc"

static void receive(struct apple_h9p_pcie p) {
    /* Fresh driver state, same register banks as the outgoing kernel. */
    p.nvmmu.j72t_phase = J72T_IDLE;
    bool pending = false;
    assert(j72t_ans_receive(&p, &pending) == -EOPNOTSUPP);
    pending = true;
    kexec_in_progress = true;
    assert(j72t_ans_receive(&p, &pending) == -EOPNOTSUPP);
    kexec_in_progress = false;
    u32 *regs[] = {&cfg[1], &cfg[6], &mmu[8], &port[32]};
    u32 bits[] = {4, 256, 1, 1};
    for (int i = 0; i < 4; i++) {
        pending = true;
        *regs[i] |= bits[i];
        assert(j72t_ans_receive(&p, &pending) == -EIO && !pending);
        *regs[i] &= ~bits[i];
    }
    pending = true;
    p.nvmmu.mapped = 1;
    assert(j72t_ans_receive(&p, &pending) == -EBUSY && !pending);
    p.nvmmu.mapped = 0;
    assert(!strcmp(trace, "CRPGLWSV"));
    for (training = 5; training >= 0; training--) {
        pending = true;
        p.nvmmu.j72t_phase = J72T_IDLE;
        memset(trace, 0, sizeof(trace));
        int ret = j72t_ans_receive(&p, &pending);
        assert(!pending && j72t_ans_receive(&p, &pending) == -EOPNOTSUPP);
        if (training) {
            assert(ret == (training == 1 ? -ETIMEDOUT : training == 3 ? -ENOMEM : -EIO));
            assert(p.nvmmu.j72t_phase == J72T_FAILED);
            assert(!strcmp(trace, training >= 3 ? "TWNGLS" : "TGLS"));
            assert(gpio && !port[32] && !mmu[8] && !p.nvmmu.ready);
        } else {
            assert(!ret && !strcmp(trace, "TWN") && !gpio && port[32]);
            assert(p.nvmmu.ready && mmu[8] == 1);
        }
    }
    puts("PASS inherited registers, one-shot training, strict NVMMU setup and cleanup");
}

int main(void) {
    struct apple_h9p_pcie p = { cfg, rc, {port}, {&gpio}, {mmu, true, false, 0, J72T_IDLE}, &hardware };
    struct device dev = {&p, -ENODEV, 0};
    assert(j72t_ans_begin(&dev) == -ENODEV && p.nvmmu.j72t_phase == J72T_IDLE);
    dev.dart_error = 0;
    assert(j72t_ans_confirm(&dev, 0) == -EBUSY);
    for (int i = 0; i < 2; i++) {
        p.nvmmu.j72t_phase = J72T_IDLE;
        assert(!j72t_ans_begin(&dev));
        assert(j72t_ans_begin(&dev) == -EBUSY);
        assert(j72t_ans_isolate(&p) == -EBUSY);
        dev.drain_error = i ? -EIO : 0;
        assert(j72t_ans_confirm(&dev, i ? 0 : -EIO) == -EIO);
        assert(p.nvmmu.j72t_phase == J72T_FAILED);
        assert(j72t_ans_confirm(&dev, 0) == -EBUSY);
        assert(j72t_ans_isolate(&p) == -EBUSY && !*trace);
    }
    dev.drain_error = 0;
    for (int i=J72T_IDLE; i<=J72T_FAILED; i++) {
        if (i == J72T_DRAINED) continue;
        p.nvmmu.j72t_phase = i;
        assert(j72t_ans_isolate(&p) == -EBUSY && !*trace);
    }
    for (int i=0; i<3; i++) {
        p.nvmmu.j72t_phase = J72T_DRAINED;
        p.nvmmu.ready = i != 0;
        p.nvmmu.ans_stopped = i == 1;
        p.nvmmu.mapped = i == 2;
        assert(j72t_ans_isolate(&p) == -EBUSY && !*trace);
        assert(p.nvmmu.j72t_phase == J72T_FAILED);
    }
    p.nvmmu.mapped = 0;
    for (fault = GOOD; fault < END; fault++) {
        memset(trace, 0, sizeof(trace));
        enum failure next = fault;
        fault = GOOD;
        p.nvmmu.j72t_phase = J72T_IDLE;
        p.nvmmu.ready = true;
        assert(!j72t_ans_begin(&dev) && !j72t_ans_confirm(&dev, 0));
        assert(p.nvmmu.j72t_phase == J72T_DRAINED);
        fault = next;
        gpio = 0;
        cfg[1] = 0x40007;
        cfg[6] = fault == BUS_INVALID ? ~0U : 0xab123412;
        rc[69] = fault == POWER_INVALID ? ~0U : 0x401;
        port[32] = mmu[8] = 1;
        int ret = j72t_ans_isolate(&p);
        assert((ret == 0) == (fault == GOOD));
        assert(p.nvmmu.j72t_phase == (fault == GOOD ? J72T_ISOLATED : J72T_FAILED));
        if (fault == GOOD) assert(!strcmp(trace, "CRPGLWSV") && cfg[1] == 0x40000);
        if (fault >= PRECHECK && fault <= POWER_INVALID) assert(!*trace);
        size_t n = strlen(trace);
        assert(j72t_ans_isolate(&p) == -EBUSY && strlen(trace) == n);
        if (fault == GOOD) receive(p);
    }
    puts("PASS powered isolation order, 11 faults, invalid phases, busy storage and repeated requests");
}
