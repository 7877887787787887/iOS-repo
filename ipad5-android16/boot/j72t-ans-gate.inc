// SPDX-License-Identifier: GPL-2.0-only
// Serialized by the kexec lock. Never infer success from a void
// device_shutdown callback or an absent driver.
enum j72t_gate_state { J72T_DISARMED, J72T_WAIT_NVME, J72T_WAIT_HOST,
		       J72T_COMPLETE, J72T_ABORTED };
static atomic_t j72t_gate = ATOMIC_INIT(J72T_DISARMED);

bool j72t_ans_sending(void)
{
	return kexec_in_progress && atomic_read(&j72t_gate) != J72T_DISARMED;
}
EXPORT_SYMBOL_GPL(j72t_ans_sending);

static void j72t_ans_report(int expected, int next, int result)
{
	if (result || atomic_cmpxchg(&j72t_gate, expected, next) != expected)
		atomic_set(&j72t_gate, J72T_ABORTED);
}

void j72t_ans_nvme_done(int result)
{
	j72t_ans_report(J72T_WAIT_NVME, J72T_WAIT_HOST, result);
}
EXPORT_SYMBOL_GPL(j72t_ans_nvme_done);

void j72t_ans_host_done(int result)
{
	j72t_ans_report(J72T_WAIT_HOST, J72T_COMPLETE, result);
}

static bool j72t_ans_complete(void)
{
	return atomic_read(&j72t_gate) == J72T_COMPLETE;
}
