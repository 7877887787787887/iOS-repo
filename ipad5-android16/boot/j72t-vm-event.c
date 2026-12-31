// SPDX-License-Identifier: GPL-2.0-only
// Observe the error-report event's static key in the disposable H4 guest.
// Registering our own callback would turn on the key and invalidate the test.
#include <linux/module.h>
#include <linux/of.h>
#include <linux/workqueue.h>
#include <trace/events/error_report.h>

static unsigned int samples;
static unsigned int consecutive;
static void check_event(struct work_struct *work);
static DECLARE_DELAYED_WORK(event_work, check_event);

static void check_event(struct work_struct *work)
{
	if (trace_error_report_end_enabled())
		consecutive++;
	else
		consecutive = 0;

	if (consecutive == 5) {
		pr_info("J72VM error_report_end active five samples end\n");
		return;
	}
	if (++samples == 120) {
		pr_err("J72VM error_report_end timeout end\n");
		return;
	}
	schedule_delayed_work(&event_work, msecs_to_jiffies(200));
}

static int __init event_init(void)
{
	if (!of_machine_is_compatible("linux,dummy-virt") ||
	    !of_machine_is_compatible("apple,j72t") ||
	    !of_property_read_bool(of_root, "j72t-vm-touch") ||
	    num_present_cpus() != 2)
		return -ENODEV;
	if (trace_error_report_end_enabled())
		return -EBUSY;
	pr_info("J72VM error_report_end initially inactive end\n");
	schedule_delayed_work(&event_work, msecs_to_jiffies(200));
	return 0;
}
module_init(event_init);

MODULE_DESCRIPTION("J72t VM error reporting activation observer");
MODULE_LICENSE("GPL");
