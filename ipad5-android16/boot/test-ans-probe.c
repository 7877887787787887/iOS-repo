// SPDX-License-Identifier: GPL-2.0-only
// Test the generated H9P dispatch with mocked firmware and link callbacks.
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
typedef unsigned int u32;
typedef int atomic_t;
#define ATOMIC_INIT(v) (v)
#define __ro_after_init
#define __init
#define early_param(k, f)
#define BIT(n) (1U << (n))
#define EPROBE_DEFER 517
#define IS_ERR_OR_NULL(x) (!(x))
#define S8003_RC_STAT 0x2c
#define S8003_RC_STAT_COMMON_READY BIT(0)
#define dev_warn(...) ((void)0)
#define for_each_set_bit(i, mask, n) for (i=0; i<(n); ++i) if (*(mask) & BIT(i))
static int atomic_cmpxchg(int *x, int old, int v) {
    int prev = *x;
    if (prev == old) *x = v;
    return prev;
}
struct device_node { const char *key, *compat; int len; };
static struct device_node host = {"apple,ans-kexec-handoff","apple,s8003-pcie",0};
static struct device_node dart = {"apple,ans-dart-handoff","apple,s5l8960x-dart",0};
static struct device_node chosen = {"linux,booted-from-kexec","",0}, *of_chosen = &chosen;
static bool available = true, board = true, kexec_in_progress;
static int refs, direction, reset = 1, cold, warm, other, result;
static u32 status = 1;
struct device { struct device_node *of_node; };
struct hardware { u32 nvme_mode_ports; };
struct apple_h9p_pcie {
    struct device *dev;
    struct hardware *hw;
    unsigned int enabled_ports, preinit_phy_ports, num_ports, late_ports;
    bool j72t_warm, j72t_pending;
    void *base_rc;
    int *perst[1];
};
static bool of_find_property(struct device_node *n, const char *key, int *len) {
    *len = n->len;
    return !strcmp(key, n->key);
}
static struct device_node *of_find_node_by_path(const char *s) {
    refs++;
    if (!strcmp(s, "/soc/pcie@610000000")) return &host;
    assert(!strcmp(s, "/soc/iommu@601008000"));
    return &dart;
}
static void of_node_put(struct device_node *n) { assert(n); refs--; }
#define of_device_is_available(n) (available)
#define of_device_is_compatible(n,s) (!strcmp((n)->compat, (s)))
#define of_machine_is_compatible(s) (board)
#define gpiod_get_direction(g) (direction)
#define gpiod_get_value_cansleep(g) (*(g))
#define readl(p) (status)
#include "j72t-ans-probe.inc"
static int j72t_ans_receive(struct apple_h9p_pcie *p, bool *pending) {
    assert(p->j72t_warm);
    if (!*pending) return -EOPNOTSUPP;
    *pending = false;
    warm++;
    return result;
}
static int apple_s8003_setup_storage_port(struct apple_h9p_pcie *p, unsigned int i) {
    assert(!p->j72t_warm && !i);
    cold++;
    return 0;
}
static int apple_s8003_setup_endpoint_port(struct apple_h9p_pcie *p, unsigned int i) {
    assert(i && (p->enabled_ports & 1));
    other++;
    return i == 2 ? -EPROBE_DEFER : 0;
}
#include "probe-ports.h"
int main(void) {
    struct device dev = { &host };
    struct hardware hw = { 1 };
    struct apple_h9p_pcie p = { &dev, &hw, 7, 0, 3, 0, false, false, &status, {&reset} };
    assert(!j72t_ans_select(&p) && !p.j72t_warm);
    assert(!apple_s8003_setup_ports(&p) && cold == 1 && other == 2);
    p.enabled_ports = 7;
    p.late_ports = other = 0;
    j72t_ans_arg("invalid");
    assert(j72t_ans_select(&p) == -EINVAL);
    j72t_ans_requested = 0;
    j72t_ans_arg("receive-v1");
    j72t_ans_arg("receive-v1");
    assert(j72t_ans_select(&p) == -EINVAL);
    j72t_ans_requested = 0;
    j72t_ans_arg("receive-v1");
    struct device_node *nodes[] = { &chosen, &host, &dart };
    for (int i=0; i<3; i++) {
        nodes[i]->len = 4;
        assert(j72t_ans_select(&p) == -EINVAL && !p.j72t_warm);
        nodes[i]->len = 0;
    }
    available = false;
    assert(j72t_ans_select(&p) == -EINVAL);
    available = true;
    board = false;
    assert(j72t_ans_select(&p) == -EINVAL);
    board = true;
    assert(!j72t_ans_select(&p) && !refs && p.j72t_warm);
    for (int i=0; i<4; i++) {
        direction = i == 0;
        reset = i != 1;
        status = i == 2 ? 0 : ~0U;
        j72t_ans_claimed = 0;
        assert(j72t_ans_claim(&p) == -EIO && !p.j72t_pending);
        assert(j72t_ans_claim(&p) == -EBUSY);
    }
    status = 1;
    j72t_ans_claimed = 0;
    assert(!j72t_ans_claim(&p));
    result = -ETIMEDOUT;
    assert(apple_s8003_setup_ports(&p) == result);
    assert(apple_s8003_setup_ports(&p) == -EOPNOTSUPP);
    assert(cold == 1 && !other && warm == 1);
    j72t_ans_claimed = result = 0;
    assert(!j72t_ans_claim(&p) && !apple_s8003_setup_ports(&p));
    assert(warm == 2 && cold == 1 && other == 2 && p.late_ports == 4 && p.enabled_ports == 3);
    puts("PASS cold and warm probe dispatch, single claim, no cold retry, secondary port deferral");
}
