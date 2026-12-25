// SPDX-License-Identifier: GPL-2.0-only
// Included in kernel/reboot.c for the temporary J72t trial kernel only.
#include <linux/hrtimer.h>
#include <linux/kthread.h>
#include <linux/of.h>

static bool j72t_requested __initdata;

static int __init j72t_request(char *arg)
{
    j72t_requested = arg && !strcmp(arg, "300");
    return 1;
}
__setup("j72t_return=", j72t_request);

static int j72t_timer(void *unused)
{
    ktime_t deadline = ktime_add_ms(ktime_get(), 300000);
    int rc;

    /* A long msleep can overshoot substantially on the kernel timer wheel. */
    do {
        set_current_state(TASK_UNINTERRUPTIBLE);
        rc = schedule_hrtimeout(&deadline, HRTIMER_MODE_ABS);
    } while (rc == -EINTR);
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
    task = kthread_run(j72t_timer, NULL, "j72t-return");
    if (IS_ERR(task))
        return PTR_ERR(task);
    j72t_trial = true;
    pr_notice("J72t timed trial enabled for 300 seconds\n");
    return 0;
}
late_initcall(j72t_start_timer);
