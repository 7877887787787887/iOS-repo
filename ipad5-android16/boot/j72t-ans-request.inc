// SPDX-License-Identifier: GPL-2.0-only
// Only accept the canonical prefix in the private file loader. Record it
// on this image before the loader discards its temporary command line.
static int j72t_ans_request(const char *cmdline, bool *requested)
{
	static const char token[] = "j72t.ans=receive-v1";
	const char *tail;

	*requested = false;
	if (!cmdline || !strstr(cmdline, "j72t.ans"))
		return 0;
	if (strncmp(cmdline, token, sizeof(token) - 1))
		return -EINVAL;
	tail = cmdline + sizeof(token) - 1;
	if (*tail != ' ' || !tail[1] || strstr(tail, "j72t.ans"))
		return -EINVAL;
	*requested = true;
	return 0;
}
