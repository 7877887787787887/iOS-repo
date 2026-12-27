// SPDX-License-Identifier: GPL-2.0-only
// Built into the J72t test kernel's UDC core. Android reads this legacy
// attribute even with a modern configfs gadget. Expose only the live state.
#include <linux/of.h>

static const char *j72t_android_state(enum usb_device_state state)
{
    switch (state) {
    case USB_STATE_CONFIGURED:
        return "CONFIGURED";
    case USB_STATE_ATTACHED:
    case USB_STATE_POWERED:
    case USB_STATE_DEFAULT:
    case USB_STATE_ADDRESS:
    case USB_STATE_SUSPENDED:
        return "CONNECTED";
    default:
        return "DISCONNECTED";
    }
}

static ssize_t j72t_usb_state_show(struct device *dev, struct device_attribute *attr, char *buf)
{
    enum usb_device_state state = USB_STATE_NOTATTACHED;
    struct usb_udc *udc;

    mutex_lock(&udc_lock);
    if (list_is_singular(&udc_list)) {
        udc = list_first_entry(&udc_list, struct usb_udc, list);
        if (udc->driver && udc->gadget) {
            struct usb_gadget *gadget = udc->gadget;
            unsigned long flags;

            spin_lock_irqsave(&gadget->state_lock, flags);
            if (!gadget->teardown)
                state = gadget->state;
            spin_unlock_irqrestore(&gadget->state_lock, flags);
        }
    }
    mutex_unlock(&udc_lock);
    return sysfs_emit(buf, "%s\n", j72t_android_state(state));
}

static struct device_attribute j72t_usb_state = __ATTR(state, 0444, j72t_usb_state_show, NULL);
static struct attribute *j72t_usb_attrs[] = {
    &j72t_usb_state.attr, NULL,
};
ATTRIBUTE_GROUPS(j72t_usb);
static const struct class j72t_android_class = { .name = "android_usb" };

static int __init j72t_usb_register(void)
{
    struct device *android;
    int rc;

    if (!of_machine_is_compatible("apple,j72t") || !of_machine_is_compatible("apple,s8003"))
        return 0;
    rc = class_register(&j72t_android_class);
    if (rc)
        return rc;
    android = device_create_with_groups(&j72t_android_class, NULL, 0, NULL,
                                        j72t_usb_groups, "android0");
    if (IS_ERR(android)) {
        class_unregister(&j72t_android_class);
        return PTR_ERR(android);
    }
    return 0;
}
late_initcall(j72t_usb_register);
