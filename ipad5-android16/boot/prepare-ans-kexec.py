"""Generate private ARM64 transfer checks without changing Orchard sources."""
from pathlib import Path
import sys

src, out = map(Path, sys.argv[1:])
here = Path(__file__).resolve().parent


def edit(source, anchor, replacement):
    if source.count(anchor) != 1:
        raise ValueError(f"Unexpected kexec anchor {anchor!r}")
    return source.replace(anchor, replacement)


header = (src / "arch/arm64/include/asm/kexec.h").read_text()
header = edit(header, "unsigned long t0sz;", "unsigned long t0sz;\n\tbool j72t_ans;")
(out / "kexec.h").write_text(header)
loader = (src / "arch/arm64/kernel/machine_kexec_file.c").read_text()
anchor = "int load_other_segments(struct kimage *image,"
loader = edit(loader, anchor, (here / "j72t-ans-request.inc").read_text() + "\n" + anchor)
loader = edit(loader, "kbuf.image = image;", """ret = j72t_ans_request(cmdline, &image->arch.j72t_ans);
	if (ret)
		return ret;
	if (image->arch.j72t_ans && (image->type != KEXEC_TYPE_DEFAULT ||
				    !initrd_len || !of_machine_is_compatible("apple,j72t") ||
				    !of_machine_is_compatible("apple,s8003")))
		return -EINVAL;
	kbuf.image = image;""")
(out / "machine_kexec_file.c").write_text(loader)
api = out / "apple-ans.h"
api.write_text(edit(api.read_text(), "struct device;", """struct device;
int j72t_ans_preflight(void);
bool j72t_ans_sending(void);
void j72t_ans_nvme_done(int result);
void j72t_ans_host_done(int result);"""))
core = (src / "kernel/kexec_core.c").read_text()
anchor = "bool kexec_in_progress = false;"
core = edit(core, anchor, anchor + "\n#include <linux/apple-ans.h>\n" + (here / "j72t-ans-gate.inc").read_text())
anchor = "if (!kexec_image->preserve_context) {\n\t\terror = liveupdate_reboot();"
core = edit(core, anchor, """if (kexec_image->arch.j72t_ans) {
		error = -EINVAL;
		if (kexec_image->preserve_context || !kexec_image->file_mode)
			goto Unlock;
		error = j72t_ans_preflight();
		if (error)
			goto Unlock;
	}

	""" + anchor)
anchor = 'kexec_in_progress = true;\n\t\tkernel_restart_prepare("kexec reboot");'
core = edit(core, anchor, """if (kexec_image->arch.j72t_ans)
			atomic_set(&j72t_gate, J72T_WAIT_NVME);
		""" + anchor + """
		if (kexec_image->arch.j72t_ans && !j72t_ans_complete()) {
			/* Device shutdown cannot be unwound here. */
			pr_emerg("J72t storage handoff failed, blocking transfer\\n");
			machine_halt();
			for (;;)
				cpu_relax();
		}""")
anchor = "static struct attribute *kexec_attrs[] = {"
core = edit(core, anchor, (here / "j72t-ans-status.inc").read_text() +
            "\n" + anchor + "\n\t&j72t_ans_status_attr.attr,")
(out / "kexec_core.c").write_text(core)
