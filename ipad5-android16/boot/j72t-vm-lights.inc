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

#ifdef J72T_VM_DISPLAY_CYCLE
// Android measures double taps in uptime, which excludes suspend. Let the
// initial 300 ms gesture window expire before allowing this VM to suspend.
// The source self-expires. The screen stays off until an external pulse.
static struct wakeup_source *gesture_window;
static u64 blank_boot_ms, blank_mono_ms;
static int restore_level;
static bool blanked, recovered;

static void observe_cycle(int value)
{
    const char *state;

    if (!restore_level || recovered)
        return;
    if (!blanked && !value) {
        __pm_wakeup_event(gesture_window, 450);
        blank_boot_ms = div_u64(ktime_get_boot_fast_ns(), NSEC_PER_MSEC);
        blank_mono_ms = div_u64(ktime_get_mono_fast_ns(), NSEC_PER_MSEC);
        blanked = true;
        state = "blank";
    } else if (blanked && value == restore_level) {
        u64 elapsed = div_u64(ktime_get_boot_fast_ns(), NSEC_PER_MSEC) - blank_boot_ms;
        u64 active = div_u64(ktime_get_mono_fast_ns(), NSEC_PER_MSEC) - blank_mono_ms;

        pr_info("J72VM DWI clocks elapsed=%llu active=%llu end\n", elapsed, active);
        recovered = true;
        state = "restore";
    } else {
        return;
    }
    pr_info("J72VM DWI %s ms=%llu uid=%u pid=%u level=%d end\n", state,
            div_u64(ktime_get_boot_fast_ns(), NSEC_PER_MSEC),
            __kuid_val(current_uid()), current->tgid, value);
}
#endif

static int accept_brightness(struct backlight_device *device)
{
    unsigned int sec = div_u64(ktime_get_boot_fast_ns(), NSEC_PER_SEC);
    int slot = sec < 100 ? 0 : sec < 116 ? 1 : sec < 132 ? 2 : 3;

    mutex_lock(&sample_lock);
    writes[slot].sec = sec;
    writes[slot].uid = __kuid_val(current_uid());
    writes[slot].pid = current->tgid;
    writes[slot].value = backlight_get_brightness(device);
#ifdef J72T_VM_DISPLAY_CYCLE
    observe_cycle(writes[slot].value);
#endif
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
#ifdef J72T_VM_DISPLAY_CYCLE
    restore_level = writes[3].value;
#endif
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

#ifdef J72T_VM_DISPLAY_CYCLE
    if (!of_property_read_bool(of_root, "j72t-vm-display-cycle"))
        return -ENODEV;
    gesture_window = wakeup_source_register(parent, "j72t-vm-power-gesture");
    if (!gesture_window)
        return -ENOMEM;
#endif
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
#ifdef J72T_VM_DISPLAY_CYCLE
    if (gesture_window)
        wakeup_source_unregister(gesture_window);
#endif
}
