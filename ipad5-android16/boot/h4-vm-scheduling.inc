// SPDX-License-Identifier: GPL-2.0-only
// H4 QEMU build only. Use Android common's scheduler capability check for
// v1 process placement, additionally requiring it on the open file.
// See android16-6.12/kernel/cgroup/cgroup-v1.c, __cgroup1_procs_write.
#include <linux/of.h>

static bool h4_sched_guest __ro_after_init;

static int __init h4_sched_init(void)
{
	h4_sched_guest = of_machine_is_compatible("linux,dummy-virt") &&
			 of_machine_is_compatible("apple,j72t");
	return 0;
}
late_initcall(h4_sched_init);

static const char *const h4_groups[] = {
	"root", "foreground", "background", "top-app", "restricted",
};

static int h4_controller(struct cgroup *cgrp)
{
	switch (cgrp->root->subsys_mask) {
	case BIT(cpu_cgrp_id):
	case BIT(cpu_cgrp_id) | BIT(cpuacct_cgrp_id):
		return 0;
	case BIT(cpuset_cgrp_id):
		return 1;
	case BIT(io_cgrp_id):
		return 2;
	default:
		return -1;
	}
}

static int h4_destination(struct cgroup *cgrp)
{
	char name[32];
	int i;

	if (!cgroup_parent(cgrp))
		return 0;
	if (cgroup_parent(cgroup_parent(cgrp)) || cgroup_name(cgrp, name, sizeof(name)) < 0)
		return -1;
	for (i = 1; i < ARRAY_SIZE(h4_groups); i++)
		if (!strcmp(name, h4_groups[i]))
			return i;
	return -1;
}

static bool h4_member(struct task_struct *task, struct cgroup *cgrp)
{
	bool match;

	lockdep_assert_held(&cgroup_mutex);
	spin_lock_irq(&css_set_lock);
	match = task_cgroup_from_root(task, cgrp->root) == cgrp;
	spin_unlock_irq(&css_set_lock);
	return match;
}

// The v1 write path holds cgroup_mutex here. Bound messages to one actual
// change, one exiting target and one failure per controller and group.
static void h4_record(int ctl, int group, struct task_struct *task,
		      struct cgroup *cgrp, bool before, bool exiting, int result)
{
	static const char *const names[] = { "cpu", "cpuset", "blkio" };
	static bool seen[ARRAY_SIZE(names)][ARRAY_SIZE(h4_groups)][3];
	bool after = h4_member(task, cgrp);
	int kind = result ? 2 : after ? 0 : exiting ? 1 : 2;

	if ((!kind && before) || seen[ctl][group][kind])
		return;
	seen[ctl][group][kind] = true;
	pr_info("J72VM sched %s %s writer=%d target=%d from=%d to=%d exiting=%d result=%d end\n",
		names[ctl], h4_groups[group], task_tgid_nr(current),
		task_tgid_nr(task), before, after, exiting, result);
}
