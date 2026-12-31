// SPDX-License-Identifier: GPL-2.0-only
// Android suspend statistics for the isolated J72t display-cycle VM.
#include <linux/of.h>
#include <linux/kobject.h>
#include <linux/timekeeping.h>

struct h4_sleep_sample {
	u64 overhead_ns;
	u64 sleep_ns;
	unsigned int irq;
	int error;
};

static DEFINE_MUTEX(h4_sample_lock);
static struct h4_sleep_sample h4_last;
static bool h4_sleep_enabled __ro_after_init;

/* Called under system_transition_mutex. Never hold a reader across suspend. */
static void h4_sleep_finish(u64 start_boot, u64 start_active, int error)
{
	u64 active = ktime_get_ns() - start_active;
	u64 elapsed = ktime_get_boottime_ns() - start_boot;
	struct h4_sleep_sample sample = {
		.overhead_ns = active,
		.sleep_ns = elapsed > active ? elapsed - active : 0,
		.irq = error ? 0 : pm_wakeup_irq(),
		.error = error,
	};

	mutex_lock(&h4_sample_lock);
	h4_last = sample;
	mutex_unlock(&h4_sample_lock);
	pr_info("J72VM sleep active=%llu sleep=%llu irq=%u result=%d end\n",
		active, sample.sleep_ns, sample.irq, error);
}

static ssize_t last_suspend_time_show(struct kobject *obj, struct kobj_attribute *attr,
				      char *buf)
{
	struct timespec64 overhead, asleep;

	mutex_lock(&h4_sample_lock);
	overhead = ns_to_timespec64(h4_last.overhead_ns);
	asleep = ns_to_timespec64(h4_last.sleep_ns);
	mutex_unlock(&h4_sample_lock);
	pr_info_ratelimited("J72VM sleep time pid=%d end\n", task_tgid_nr(current));
	return sysfs_emit(buf, "%lld.%09ld %lld.%09ld\n",
			  (s64)overhead.tv_sec, overhead.tv_nsec,
			  (s64)asleep.tv_sec, asleep.tv_nsec);
}

static ssize_t last_resume_reason_show(struct kobject *obj, struct kobj_attribute *attr,
				       char *buf)
{
	struct h4_sleep_sample sample;

	mutex_lock(&h4_sample_lock);
	sample = h4_last;
	mutex_unlock(&h4_sample_lock);
	pr_info_ratelimited("J72VM sleep reason pid=%d irq=%u end\n",
			    task_tgid_nr(current), sample.irq);
	if (sample.error)
		return sysfs_emit(buf, "Abort: suspend returned %d\n", sample.error);
	if (!sample.irq)
		return 0;
	return sysfs_emit(buf, "%u\n", sample.irq);
}

static struct kobj_attribute h4_suspend_time = __ATTR_RO(last_suspend_time);
static struct kobj_attribute h4_resume_reason = __ATTR_RO(last_resume_reason);
static struct attribute *h4_sleep_attrs[] = {
	&h4_suspend_time.attr,
	&h4_resume_reason.attr,
	NULL,
};
static const struct attribute_group h4_sleep_group = {
	.name = "wakeup_reasons",
	.attrs = h4_sleep_attrs,
};

static int __init h4_sleep_init(void)
{
	int ret;

	if (!of_machine_is_compatible("linux,dummy-virt") ||
	    !of_machine_is_compatible("apple,j72t") ||
	    !of_property_read_bool(of_root, "j72t-vm-display-cycle"))
		return 0;
	ret = sysfs_create_group(kernel_kobj, &h4_sleep_group);
	if (!ret)
		h4_sleep_enabled = true;
	return ret;
}
late_initcall(h4_sleep_init);
