// SPDX-License-Identifier: GPL-2.0-only
// Scripted inputs for the disposable ARM64 QEMU guest. No bus or charger I/O.
#include <linux/device.h>
#include <linux/module.h>
#include <linux/of.h>
#include <linux/platform_device.h>
#include <linux/power_supply.h>
#include <linux/slab.h>
#include <linux/workqueue.h>

struct sample {
    int usb_type, limit, level, charge, current_ua;
};

static const struct sample samples[] = {
    { POWER_SUPPLY_USB_TYPE_UNKNOWN, 0, 62, 4600000, -340000 },
    { POWER_SUPPLY_USB_TYPE_SDP, 500000, 62, 4601000, 120000 },
    { POWER_SUPPLY_USB_TYPE_DCP, 2100000, 63, 4610000, 1600000 },
    { POWER_SUPPLY_USB_TYPE_UNKNOWN, 0, 63, 4609000, -340000 },
};

static int step;
static struct power_supply *battery, *lightning;
static const enum power_supply_property gauge_props[] = {
    POWER_SUPPLY_PROP_PRESENT, POWER_SUPPLY_PROP_STATUS,
    POWER_SUPPLY_PROP_HEALTH, POWER_SUPPLY_PROP_TECHNOLOGY,
    POWER_SUPPLY_PROP_CAPACITY, POWER_SUPPLY_PROP_CAPACITY_LEVEL,
    POWER_SUPPLY_PROP_VOLTAGE_NOW, POWER_SUPPLY_PROP_CURRENT_NOW,
    POWER_SUPPLY_PROP_CHARGE_NOW, POWER_SUPPLY_PROP_CHARGE_FULL,
    POWER_SUPPLY_PROP_CHARGE_FULL_DESIGN, POWER_SUPPLY_PROP_TEMP,
    POWER_SUPPLY_PROP_CYCLE_COUNT,
};
static const enum power_supply_property port_props[] = {
    POWER_SUPPLY_PROP_ONLINE, POWER_SUPPLY_PROP_CURRENT_MAX, POWER_SUPPLY_PROP_USB_TYPE,
};

static int read_sample(struct power_supply *psy, enum power_supply_property key,
                       union power_supply_propval *v)
{
    const struct sample *s = &samples[READ_ONCE(step)];
    switch (key) {
    case POWER_SUPPLY_PROP_PRESENT: v->intval = 1; break;
    case POWER_SUPPLY_PROP_STATUS:
        v->intval = s->limit ? POWER_SUPPLY_STATUS_CHARGING : POWER_SUPPLY_STATUS_DISCHARGING;
        break;
    case POWER_SUPPLY_PROP_HEALTH: v->intval = POWER_SUPPLY_HEALTH_GOOD; break;
    case POWER_SUPPLY_PROP_TECHNOLOGY: v->intval = POWER_SUPPLY_TECHNOLOGY_LION; break;
    case POWER_SUPPLY_PROP_CAPACITY: v->intval = s->level; break;
    case POWER_SUPPLY_PROP_CAPACITY_LEVEL: v->intval = POWER_SUPPLY_CAPACITY_LEVEL_NORMAL; break;
    case POWER_SUPPLY_PROP_VOLTAGE_NOW: v->intval = 3832000; break;
    case POWER_SUPPLY_PROP_CURRENT_NOW: v->intval = s->current_ua; break;
    case POWER_SUPPLY_PROP_CHARGE_NOW: v->intval = s->charge; break;
    case POWER_SUPPLY_PROP_CHARGE_FULL: v->intval = 7370000; break;
    case POWER_SUPPLY_PROP_CHARGE_FULL_DESIGN: v->intval = 8827000; break;
    case POWER_SUPPLY_PROP_TEMP: v->intval = 271; break;
    case POWER_SUPPLY_PROP_CYCLE_COUNT: v->intval = 101; break;
    case POWER_SUPPLY_PROP_ONLINE: v->intval = !!s->limit; break;
    case POWER_SUPPLY_PROP_CURRENT_MAX: v->intval = s->limit; break;
    case POWER_SUPPLY_PROP_USB_TYPE: v->intval = s->usb_type; break;
    default: return -EINVAL;
    }
    return 0;
}

static const struct power_supply_desc gauge = {
    .name = "battery", .type = POWER_SUPPLY_TYPE_BATTERY,
    .properties = gauge_props, .num_properties = ARRAY_SIZE(gauge_props),
    .get_property = read_sample,
};
static const struct power_supply_desc port = {
    .name = "lightning", .type = POWER_SUPPLY_TYPE_USB,
    .usb_types = BIT(POWER_SUPPLY_USB_TYPE_UNKNOWN) |
                 BIT(POWER_SUPPLY_USB_TYPE_SDP) | BIT(POWER_SUPPLY_USB_TYPE_DCP),
    .properties = port_props, .num_properties = ARRAY_SIZE(port_props),
    .get_property = read_sample,
};

static void advance(struct work_struct *work);
static DECLARE_DELAYED_WORK(transition, advance);
static void advance(struct work_struct *work)
{
    int next = step + 1;
    WRITE_ONCE(step, next);
    power_supply_changed(lightning);
    power_supply_changed(battery);
    pr_info("J72VM synthetic power step %d\n", next);
    if (next + 1 < ARRAY_SIZE(samples))
        schedule_delayed_work(&transition, 30 * HZ);
}

#ifdef J72T_VM_LIGHTS
#include "j72t-vm-lights.inc"
#endif

// Busless parents reproduce the existing vendor file_contexts patterns.
static const char *const path[] = {
    "w1_bus_master99", "01-000000000000",
    "soc", "20a110000.i2c", "i2c-99", "99-003c", "vm-charger",
#ifdef J72T_VM_LIGHTS
    DWI_NAME,
#endif
};
static struct device *nodes[ARRAY_SIZE(path)];

static void release_node(struct device *dev)
{
    kfree(dev);
}

static void remove_fixture(void)
{
    int i;
    cancel_delayed_work_sync(&transition);
#ifdef J72T_VM_LIGHTS
    remove_panel();
#endif
    if (!IS_ERR_OR_NULL(lightning))
        power_supply_unregister(lightning);
    if (!IS_ERR_OR_NULL(battery))
        power_supply_unregister(battery);
    for (i = ARRAY_SIZE(nodes) - 1; i >= 0; --i)
        if (nodes[i])
            device_unregister(nodes[i]);
}

static int __init install_fixture(void)
{
    struct device *parent = NULL;
    int i, err;

    if (!of_device_is_compatible(of_root, "linux,dummy-virt") ||
        !of_device_is_compatible(of_root, "apple,j72t") ||
        !of_property_read_bool(of_root, "j72t-vm-power"))
        return -ENODEV;
#ifdef J72T_VM_LIGHTS
    if (!of_property_read_bool(of_root, "j72t-vm-lights"))
        return -ENODEV;
#endif
    for (i = 0; i < 2; ++i) {
        struct power_supply *existing = power_supply_get_by_name(i ? port.name : gauge.name);
        if (existing) {
            power_supply_put(existing);
            return -EBUSY;
        }
    }
    for (i = 0; i < ARRAY_SIZE(nodes); ++i) {
        struct device *node = kzalloc(sizeof(*node), GFP_KERNEL);
        if (!node) {
            err = -ENOMEM;
            goto fail;
        }
        device_initialize(node);
        node->release = release_node;
        node->parent = i == 2 ? &platform_bus : parent;
#ifdef J72T_VM_LIGHTS
        if (i == 7)
            node->parent = nodes[2]; // Backlight and I2C are siblings below soc.
#endif
        err = dev_set_name(node, "%s", path[i]);
        if (!err)
            err = device_add(node);
        if (err) {
            put_device(node);
            goto fail;
        }
        nodes[i] = parent = node;
    }
    battery = power_supply_register(nodes[1], &gauge, NULL);
    if (IS_ERR(battery)) {
        err = PTR_ERR(battery);
        goto fail;
    }
#ifdef J72T_VM_LIGHTS
    parent = nodes[6];
#endif
    lightning = power_supply_register(parent, &port, NULL);
    if (IS_ERR(lightning)) {
        err = PTR_ERR(lightning);
        goto fail;
    }
#ifdef J72T_VM_LIGHTS
    err = install_panel(nodes[7]);
    if (err)
        goto fail;
#endif
    pr_info("J72VM synthetic power step 0\n");
    schedule_delayed_work(&transition, 46 * HZ);
    return 0;
fail:
    remove_fixture();
    return err;
}
module_init(install_fixture);
module_exit(remove_fixture);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("J72t virtual power supply test for QEMU only");
