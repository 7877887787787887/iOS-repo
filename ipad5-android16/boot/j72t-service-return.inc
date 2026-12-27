// SPDX-License-Identifier: GPL-2.0-only
// Appended to the pinned kernel/reboot.c in the optional USB service trial.
#include <linux/hrtimer.h>
#include <linux/kthread.h>
#include <linux/of.h>
#include <linux/kobject.h>
#include <linux/sysfs.h>

#define J72T_GRACE_MS 420000
static DEFINE_MUTEX(j72t_deadline_lock);
static ktime_t j72t_deadline;
static bool j72t_requested __initdata;

static int __init j72t_request(char *arg)
{
    j72t_requested = arg && !strcmp(arg, "420");
    return 1;
}
__setup("j72t_return=", j72t_request);

static bool j72t_can_renew(ktime_t now, ktime_t deadline, bool armed, bool running)
{
    return running && armed && ktime_before(now, deadline);
}

static ssize_t j72t_renew_show(struct kobject *kobj, struct kobj_attribute *attr, char *buf)
{
    s64 remaining;

    mutex_lock(&j72t_deadline_lock);
    remaining = ktime_ms_delta(j72t_deadline, ktime_get());
    mutex_unlock(&j72t_deadline_lock);
    return sysfs_emit(buf, "%lld\n", max_t(s64, remaining, 0));
}

static ssize_t j72t_renew_store(struct kobject *kobj, struct kobj_attribute *attr,
                               const char *buf, size_t count)
{
    ktime_t now;

    if (!capable(CAP_SYS_BOOT))
        return -EPERM;
    if (count != 6 || memcmp(buf, "renew\n", 6))
        return -EINVAL;
    mutex_lock(&j72t_deadline_lock);
    now = ktime_get();
    if (!j72t_can_renew(now, j72t_deadline, !!READ_ONCE(kexec_image),
                        READ_ONCE(system_state) == SYSTEM_RUNNING)) {
        mutex_unlock(&j72t_deadline_lock);
        return -EBUSY;
    }
    j72t_deadline = ktime_add_ms(now, J72T_GRACE_MS);
    mutex_unlock(&j72t_deadline_lock);
    return count;
}

static struct kobj_attribute j72t_renew = __ATTR(j72t_renew, 0600, j72t_renew_show,
                                                  j72t_renew_store);

static int j72t_timer(void *unused)
{
    int rc;

    for (;;) {
        ktime_t deadline;

        mutex_lock(&j72t_deadline_lock);
        deadline = j72t_deadline;
        if (!ktime_before(ktime_get(), deadline)) {
            mutex_unlock(&j72t_deadline_lock);
            break;
        }
        mutex_unlock(&j72t_deadline_lock);
        set_current_state(TASK_UNINTERRUPTIBLE);
        schedule_hrtimeout(&deadline, HRTIMER_MODE_ABS);
    }
    mutex_lock(&system_transition_mutex);
    if (system_state == SYSTEM_RUNNING && READ_ONCE(kexec_image)) {
        pr_notice("J72t trial deadline reached, requesting Orchard return\n");
        rc = kernel_kexec();
        pr_err("J72t return failed (%d)\n", rc);
    } else {
        pr_err("J72t return unavailable at deadline\n");
    }
    mutex_unlock(&system_transition_mutex);
    return 0;
}

static int __init j72t_start_timer(void)
{
    struct task_struct *task;

    if (!j72t_requested || !of_machine_is_compatible("apple,j72t") ||
        !of_machine_is_compatible("apple,s8003") || num_possible_cpus() != 1)
        return 0;
    j72t_deadline = ktime_add_ms(ktime_get(), J72T_GRACE_MS);
    task = kthread_run(j72t_timer, NULL, "j72t-return");
    if (IS_ERR(task))
        return PTR_ERR(task);
    j72t_trial = true;
    if (sysfs_create_file(kernel_kobj, &j72t_renew.attr))
        pr_warn("J72t trial renewal unavailable, fixed timeout still active\n");
    pr_notice("J72t timed trial enabled for 420 seconds\n");
    return 0;
}
late_initcall(j72t_start_timer);
