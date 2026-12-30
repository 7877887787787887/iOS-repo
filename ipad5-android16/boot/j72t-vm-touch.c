// SPDX-License-Identifier: GPL-2.0-only
// Translate one QEMU USB tablet's tip into a direct single-touch input.
// Only for the disposable J72t guest. Apple Z2 hardware is never a source.
#include <linux/input.h>
#include <linux/module.h>
#include <linux/of.h>

static struct input_dev *touch;
static struct input_handle tablet;

#ifdef J72T_VM_CLASSIC
#include "j72t-vm-classic.inc"
#endif

static const struct input_device_id tablet_ids[] = {
    { .flags = INPUT_DEVICE_ID_MATCH_BUS | INPUT_DEVICE_ID_MATCH_VENDOR |
               INPUT_DEVICE_ID_MATCH_PRODUCT,
      .bustype = BUS_USB, .vendor = 0x0627, .product = 0x0001 },
    {}
};

static bool matches(struct input_handler *handler, struct input_dev *dev)
{
    return dev->name && !strcmp(dev->name, "QEMU QEMU USB Tablet") &&
           test_bit(BTN_LEFT, dev->keybit) &&
           test_bit(ABS_X, dev->absbit) && test_bit(ABS_Y, dev->absbit) &&
           input_abs_get_min(dev, ABS_X) == 0 && input_abs_get_min(dev, ABS_Y) == 0 &&
           input_abs_get_max(dev, ABS_X) == 32767 && input_abs_get_max(dev, ABS_Y) == 32767;
}

static void event(struct input_handle *h, unsigned int type, unsigned int code, int value)
{
#ifdef J72T_VM_CLASSIC
    if (type == EV_ABS && code == ABS_X)
        tablet_x = clamp(value, 0, 32767);
    else if (type == EV_ABS && code == ABS_Y)
        tablet_y = clamp(value, 0, 32767);
    else if (type == EV_KEY && code == BTN_LEFT)
        physical_tip = !!value;
#ifdef J72T_VM_PINCH
    else if (type == EV_KEY && code == BTN_RIGHT)
        second_tip = !!value;
#endif
    else if (type == EV_SYN && code == SYN_REPORT)
        submit_classic(physical_tip);
#else
    if (type == EV_ABS && (code == ABS_X || code == ABS_Y))
        input_report_abs(touch, code, value);
    else if (type == EV_KEY && code == BTN_LEFT)
        input_report_key(touch, BTN_TOUCH, value);
    else if (type == EV_SYN && code == SYN_REPORT)
        input_sync(touch);
#endif
}

static int connect(struct input_handler *handler, struct input_dev *dev,
                   const struct input_device_id *id)
{
    int error;

    if (tablet.dev)
        return -EBUSY;
    tablet.dev = dev;
    tablet.handler = handler;
    tablet.name = "j72t-vm-tablet";
    error = input_register_handle(&tablet);
    if (!error) {
        error = input_open_device(&tablet);
        if (!error) {
#ifdef J72T_VM_CLASSIC
            pr_info("J72VM classic Z2 slots checked and tablet attached\n");
#else
            pr_info("J72VM direct tablet attached\n");
#endif
            return 0;
        }
        input_unregister_handle(&tablet);
    }
    tablet.dev = NULL;
    return error;
}

static void disconnect(struct input_handle *handle)
{
    input_close_device(handle);
    input_unregister_handle(handle);
    handle->dev = NULL;
#ifdef J72T_VM_CLASSIC
    physical_tip = false;
#ifdef J72T_VM_PINCH
    second_tip = false;
#endif
    submit_classic(false);
#else
    input_report_key(touch, BTN_TOUCH, 0);
    input_sync(touch);
#endif
}

static struct input_handler handler = {
    .name = "j72t-vm-tablet",
    .id_table = tablet_ids,
    .match = matches,
    .event = event,
    .connect = connect,
    .disconnect = disconnect,
};

static int __init vm_touch_init(void)
{
    int error;

    if (!of_device_is_compatible(of_root, "linux,dummy-virt") ||
        !of_device_is_compatible(of_root, "apple,j72t") ||
        !of_property_read_bool(of_root, "j72t-vm-touch"))
        return -ENODEV;
    touch = input_allocate_device();
    if (!touch)
        return -ENOMEM;
#ifdef J72T_VM_CLASSIC
    error = configure_classic();
    if (error) {
        input_free_device(touch);
        return error;
    }
#else
    touch->name = "J72t VM Touchscreen";
    touch->id.bustype = BUS_VIRTUAL;
    __set_bit(INPUT_PROP_DIRECT, touch->propbit);
    input_set_abs_params(touch, ABS_X, 0, 32767, 0, 0);
    input_set_abs_params(touch, ABS_Y, 0, 32767, 0, 0);
    input_set_capability(touch, EV_KEY, BTN_TOUCH);
#endif
    error = input_register_device(touch);
    if (error) {
        input_free_device(touch);
        return error;
    }
#ifdef J72T_VM_CLASSIC
    if (!check_classic()) {
        pr_err("J72VM classic Z2 slot validation failed\n");
        input_unregister_device(touch);
        return -EINVAL;
    }
#endif
    error = input_register_handler(&handler);
    if (error)
        input_unregister_device(touch);
    return error;
}

static void __exit vm_touch_exit(void)
{
    input_unregister_handler(&handler);
    input_unregister_device(touch);
}

module_init(vm_touch_init);
module_exit(vm_touch_exit);
MODULE_LICENSE("GPL");
#ifdef J72T_VM_CLASSIC
MODULE_DESCRIPTION("QEMU J72t synthetic reports through H4 classic multitouch decoder");
#else
MODULE_DESCRIPTION("QEMU J72t guest direct single-touch input");
#endif
