"""Build a private, VM-only variant of the pinned Orchard cgroup v1 source."""
from hashlib import sha256
from pathlib import Path
import sys

SOURCE = "a0b45f77306e6cf95ba2afc4977b76ce506698836f9d3c1f674fe58ff5157de7"
BEGIN = "static ssize_t __cgroup1_procs_write("
END = "static ssize_t cgroup1_procs_write("
ALLOW = """
		ret = -EACCES;
		if (h4_sched_guest && threadgroup && tcred->user_ns == &init_user_ns &&
		    cred->user_ns == &init_user_ns && current_user_ns() == &init_user_ns) {
			ctl = h4_controller(cgrp);
			group = h4_destination(cgrp);
			if (ctl >= 0 && group >= 0) {
				before = h4_member(task, cgrp);
				if (ns_capable(tcred->user_ns, CAP_SYS_NICE) &&
				    file_ns_capable(of->file, tcred->user_ns, CAP_SYS_NICE))
					ret = 0;
			}
		}
	}"""


def adapt(source):
    start = source.index(BEGIN)
    end = source.index(END, start)
    body = source[start:end]
    for old, new in (
        ("lock_mode;", "lock_mode;\n\tint ctl = -1, group = -1;\n\tbool before = false, exiting = false;"),
        ("tcred->suid))\n\t\tret = -EACCES;", "tcred->suid)) {" + ALLOW),
        ("\tif (ret)\n\t\tgoto out_finish;\n\n\tret = cgroup_attach_task(cgrp, task, threadgroup);",
         """	if (!ret) {
		if (ctl >= 0 && group >= 0)
			exiting = !!(READ_ONCE(task->flags) & PF_EXITING);
		ret = cgroup_attach_task(cgrp, task, threadgroup);
	}
	if (ctl >= 0 && group >= 0)
		h4_record(ctl, group, task, cgrp, before, exiting, ret);"""),
        ("\nout_finish:\n", "\n"),
    ):
        if body.count(old) != 1:
            raise ValueError("Unexpected cgroup v1 write path")
        body = body.replace(old, new)
    helper = Path(__file__).with_name("h4-vm-scheduling.inc").read_text()
    return source[:start] + helper + "\n" + body + source[end:]


if __name__ == "__main__":
    src, target = map(Path, sys.argv[1:])
    data = src.read_bytes()
    if sha256(data).hexdigest() != SOURCE:
        sys.exit("Unexpected Orchard cgroup v1 source")
    with target.open("x") as out:
        out.write(adapt(data.decode()))
