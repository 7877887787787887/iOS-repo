// SPDX-License-Identifier: GPL-2.0-only
// Snapshot only. kernel_kexec repeats the check under its own lock.
static ssize_t j72t_ans_status_show(struct kobject *kobj,
				    struct kobj_attribute *attr, char *buf)
{
	int ret = -EINVAL;

	if (current->pid != 1)
		return -EPERM;
	if (!kexec_trylock())
		return -EBUSY;
	if (kexec_image && kexec_image->arch.j72t_ans &&
	    kexec_image->file_mode && !kexec_image->preserve_context)
		ret = j72t_ans_preflight();
	kexec_unlock();
	return sysfs_emit(buf, "%d\n", ret);
}
static struct kobj_attribute j72t_ans_status_attr =
	__ATTR(j72t_ans_status, 0400, j72t_ans_status_show, NULL);
