"""Image-free checks for the H4 VM process placement experiment."""
from pathlib import Path
import runpy
import subprocess
import tempfile
import unittest

here = Path(__file__).resolve().parent
patch = runpy.run_path(str(here / "prepare-h4-scheduling.py"))
audit = runpy.run_path(str(here / "audit-h4-scheduling.py"))


class Scheduling(unittest.TestCase):
    def test_linked_changes(self):
        rows = [audit["PREFIX"] + key + b" writer=800 target=1400 from=0 to=1 result=0 end"
                for key in (b"cpu top-app", b"cpuset top-app", b"cpu background",
                            b"cpuset background", b"blkio background")]
        data = b"\0".join(rows)
        self.assertEqual(len(audit["placements"](800, data)["changed_groups"]), 5)
        missed = rows[0].replace(b"to=1", b"to=0")
        report = audit["placements"](800, data + missed)
        self.assertEqual(report["unconfirmed_groups"], ["cpu:top-app"])
        stopped = missed.replace(b"to=0", b"to=0 exiting=1").replace(b"1400", b"1550")
        marked = data.replace(b"to=1", b"to=1 exiting=0")
        late = audit["placements"](800, marked + stopped)
        self.assertEqual(late["exiting_targets"], {"cpu:top-app": {"writer": 800, "target": 1550}})
        self.assertEqual(late["unconfirmed_groups"], [])
        self.assertEqual(len(late["changed_groups"]), 5)
        for bad in (marked.replace(b"exiting=0", b"exiting=1"), data + rows[0], data[len(rows[0]):], data.replace(b"1400", b"800"),
                    data.replace(b"800", b"801"), data.replace(b"1400", b"1456", 1),
                    data.replace(b"from=0", b"from=1"), data.replace(b"to=1", b"to=0"),
                    data.replace(b"result=0", b"result=-13"), data.replace(audit["PREFIX"], b"")):
            with self.assertRaises(ValueError):
                audit["placements"](800, bad)

    def test_unknown_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "test.c"
            result = subprocess.run(["python3", "-IB", str(here / "prepare-h4-scheduling.py"),
                                     __file__, str(target)], capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(b"Unexpected Orchard", result.stderr)
            self.assertFalse(target.exists())

    def test_process_gate(self):
        # Compile the actual helper and injected gate against minimal stubs.
        source = (here / "h4-vm-scheduling.inc").read_text()
        helpers = source.split("#include <linux/of.h>")[1].split("static bool h4_member(")[0]
        program = r"""
#include <stdbool.h>
#include <stdio.h>
#include <errno.h>
#include <string.h>
#include <assert.h>
#define __ro_after_init
#define __init
#define late_initcall(f)
#define ARRAY_SIZE(a) ((int)(sizeof(a)/sizeof((a)[0])))
#define BIT(i) (1 << (i))
enum {cpu_cgrp_id, cpuacct_cgrp_id, cpuset_cgrp_id, io_cgrp_id, CAP_SYS_NICE};
struct root {int subsys_mask;};
struct cgroup {struct root *root; struct cgroup *parent; const char *name;};
struct cred {int *user_ns;};
struct open_file {int file;};
static int init_user_ns, child, *active, writer, guest, tablet;
#define cgroup_parent(c) ((c)->parent)
#define cgroup_name(c,b,n) snprintf(b,n,"%s",(c)->name)
#define current_user_ns() active
#define ns_capable(ns,cap) (writer && cap == CAP_SYS_NICE)
#define file_ns_capable(file,ns,cap) ((file) && cap == CAP_SYS_NICE)
#define h4_member(t,c) false
static bool of_machine_is_compatible(const char *s) {
    return (!strcmp(s,"linux,dummy-virt") && guest) || (!strcmp(s,"apple,j72t") && tablet);
}
""" + helpers + r"""
static int gate(struct cgroup *cgrp, unsigned bits) {
    int ctl = -1, group = -1, ret = 0;
    bool before = false, threadgroup = bits & 1;
    struct cred a = {bits & 2 ? &init_user_ns : &child}, *cred=&a;
    struct cred b = {bits & 4 ? &init_user_ns : &child}, *tcred=&b;
    struct open_file file = {bits & 8}, *of=&file;
    writer = bits & 16;
    active = bits & 32 ? &init_user_ns : &child;
    guest = bits & 64;
    tablet = bits & 128;
    h4_sched_init();
    if (1) {""" + patch["ALLOW"] + r"""
    assert(!before);
    return ret;
}
int main(void) {
    struct root r = {BIT(cpu_cgrp_id)};
    struct cgroup root = {&r,NULL,"/"}, top = {&r,&root,"top-app"}, nested = {&r,&top,"top-app"};
    for (unsigned i=0; i<256; i++)
        assert(gate(&top,i)==(i==255 ? 0 : -EACCES));
    assert(gate(&nested,255)==-EACCES);
    top.name="other";
    assert(gate(&top,255)==-EACCES);
    for(int i=0; i<32; i++) {
        r.subsys_mask=i;
        assert(gate(&root,255)==((i==1 || i==3 || i==4 || i==8) ? 0 : -EACCES));
    }
    return 0;
}
"""
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / "scope"
            subprocess.run(["cc", "-std=c11", "-Wall", "-Werror", "-x", "c", "-", "-o", str(exe)],
                           input=program.encode(), check=True)
            subprocess.run([str(exe)], check=True)


if __name__ == "__main__":
    unittest.main()
