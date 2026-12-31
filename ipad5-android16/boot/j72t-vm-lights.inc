// SPDX-License-Identifier: GPL-2.0-only
// Virtual DWI sink. No MMIO or access to a physical panel.
#include <linux/backlight.h>
#include <linux/cred.h>
#include <linux/timekeeping.h>

#define DWI_NAME "20e200080.backlight"
#define DWI_MAX 1973
static struct backlight_device *panel;
static DEFINE_MUTEX(sample_lock);
static struct {
    unsigned int sec, uid, pid, value;
} writes[4];

static int accept_brightness(struct backlight_device *device)
{
    unsigned int sec = div_u64(ktime_get_boot_fast_ns(), NSEC_PER_SEC);
    int slot = sec < 100 ? 0 : sec < 116 ? 1 : sec < 132 ? 2 : 3;

    mutex_lock(&sample_lock);
    writes[slot].sec = sec;
    writes[slot].uid = __kuid_val(current_uid());
    writes[slot].pid = current->tgid;
    writes[slot].value = backlight_get_brightness(device);
    mutex_unlock(&sample_lock);
    return 0;
}

static const struct backlight_ops panel_ops = {
    .update_status = accept_brightness,
};

static void report_brightness(struct work_struct *work)
{
    int i;

    mutex_lock(&sample_lock);
    for (i = 0; i < ARRAY_SIZE(writes); ++i)
        pr_info("J72VM DWI slot=%d sec=%u uid=%u pid=%u level=%u end\n",
                i, writes[i].sec, writes[i].uid, writes[i].pid, writes[i].value);
    mutex_unlock(&sample_lock);
}
static DECLARE_DELAYED_WORK(panel_report, report_brightness);

static int install_panel(struct device *parent)
{
    const struct backlight_properties props = {
        .type = BACKLIGHT_PLATFORM, .max_brightness = DWI_MAX,
        .brightness = DWI_MAX,
    };

    panel = backlight_device_register(DWI_NAME, parent, NULL, &panel_ops, &props);
    if (IS_ERR(panel))
        return PTR_ERR(panel);
    schedule_delayed_work(&panel_report, 140 * HZ);
    return 0;
}

static void remove_panel(void)
{
    cancel_delayed_work_sync(&panel_report);
    if (!IS_ERR_OR_NULL(panel))
        backlight_device_unregister(panel);
}
