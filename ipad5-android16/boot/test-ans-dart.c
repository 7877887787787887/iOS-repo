// SPDX-License-Identifier: GPL-2.0-only
// Host fixtures for the exact two-pass routine compiled into the isolated driver.
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>

#define EXPORT_SYMBOL_GPL(name)
enum { MAX_DARTS_PER_DEVICE = 3, DART_S5L8960X_MAX_STREAMS = 4,
       DART_S5L8960X = 7, IOMMU_DOMAIN_DMA = 8, IOMMU_DOMAIN_DMA_FQ = 9 };
struct iommu_domain { int type; };
struct device {
    struct iommu_domain *domain;
    struct apple_dart_master_cfg *cfg;
    const char *of_node;
};
struct hw { int type; };
struct apple_dart { struct hw *hw; struct device *dev; unsigned int num_streams; };
struct apple_dart_stream_map { struct apple_dart *dart; unsigned int sidmap; };
struct apple_dart_master_cfg { struct apple_dart_stream_map stream_maps[MAX_DARTS_PER_DEVICE]; };
static bool kexec_in_progress;
static int writes;
static struct iommu_domain *iommu_get_domain_for_dev(struct device *d) { return d->domain; }
static struct apple_dart_master_cfg *dev_iommu_priv_get(struct device *d) { return d->cfg; }
static bool of_property_read_bool(const char *node, const char *key) { return node && !strcmp(node, key); }
static bool bitmap_empty(unsigned int mask, unsigned int bits) { return !(mask & ((1u << bits) - 1)); }
static void apple_dart_hw_disable_dma(struct apple_dart_stream_map *m) {
    assert(m->dart && writes < MAX_DARTS_PER_DEVICE);
    writes++;
}
#include "j72t-ans-dart.inc"

int main(void) {
    struct iommu_domain domain = { IOMMU_DOMAIN_DMA };
    struct apple_dart_master_cfg cfg = {0};
    struct device dev = { &domain, &cfg, NULL };
    struct device node = { .of_node = "apple,ans-dart-handoff" };
    struct device missing = {0};
    struct hw hw = { DART_S5L8960X }, other = { 0 };
    struct apple_dart ok = { &hw, &node, 4 }, bad = ok;
    struct apple_dart_stream_map *map = cfg.stream_maps;
    map[0] = (struct apple_dart_stream_map){ &ok, 1 };
    assert(apple_ans_dart_stop(&dev) == -EBUSY);
    kexec_in_progress = true;
    assert(apple_ans_dart_stop(NULL) == -EINVAL);
    dev.domain = NULL;
    assert(apple_ans_dart_stop(&dev) == -ENODEV);
    dev.domain = &domain;
    domain.type = 0;
    assert(apple_ans_dart_stop(&dev) == -ENODEV);
    domain.type = IOMMU_DOMAIN_DMA;
    dev.cfg = NULL;
    assert(apple_ans_dart_stop(&dev) == -ENODEV);
    dev.cfg = &cfg;
    map[0].dart = NULL;
    assert(apple_ans_dart_stop(&dev) == -ENODEV);
    map[0].dart = &ok;
    map[2] = map[0];
    assert(apple_ans_dart_stop(&dev) == -EINVAL);
    map[1] = map[0];
    map[2].dart = &bad;
    bad.dev = &missing;
    assert(apple_ans_dart_stop(&dev) == -EOPNOTSUPP);
    bad.dev = &node;
    bad.hw = &other;
    assert(apple_ans_dart_stop(&dev) == -EOPNOTSUPP);
    bad.hw = &hw;
    bad.num_streams = 5;
    assert(apple_ans_dart_stop(&dev) == -EINVAL);
    bad.num_streams = 4;
    map[2].sidmap = 0;
    assert(apple_ans_dart_stop(&dev) == -EINVAL);
    map[2].sidmap = 16;
    assert(apple_ans_dart_stop(&dev) == -EINVAL);
    assert(writes == 0);
    map[2].sidmap = 8;
    assert(!apple_ans_dart_can_stop(&dev) && writes == 0);
    assert(!apple_ans_dart_stop(&dev) && writes == 3);
    writes = 0;
    map[1].dart = map[2].dart = NULL;
    domain.type = IOMMU_DOMAIN_DMA_FQ;
    assert(!apple_ans_dart_stop(&dev) && writes == 1);
    puts("PASS 12 invalid states, zero simulated writes, two valid domain types");
}
