"""Add status-only USB failure reporting to the offline handoff candidate."""
import gzip
from pathlib import Path
import runpy
import sys

here = Path(__file__).parent
merge = runpy.run_path(str(here / "merge-orchard-trial.py"))
require, sha = merge["require"], merge["sha"]
checks = merge["checks"]


def inject(script):
    def replace_once(old, new):
        nonlocal script
        require(script.count(old) == 1, "Unexpected handoff failure hook")
        script = script.replace(old, new)

    header = (here / "recovery-usb.sh").read_bytes().replace(b"\r\n", b"\n")
    replace_once(b"    early_failure() {", header + b"    early_failure() {")
    start = script.index(b'        progress "failed-$stage"')
    end = script.index(b'    }\n    trap early_failure EXIT', start)
    replace_once(script[start:end], b"        recovery_report\n")
    start = script.index(b'    if [ "$usb_owned" = 0 ]', script.index(b'handoff_failure() {'))
    end = script.index(b'}\nproc_removed=0', start)
    replace_once(script[start:end], b"    recovery_report\n")
    return script


def prepare(source, output):
    old = source.read_bytes()
    require(sha(old) == "318e763a0622c3805f6c26eee3ca80a775214431a399cc1ac069ed09662f8aad",
            "Expected the reviewed fast restore archive")
    raw = gzip.decompress(old)
    files, _ = merge["tools"]["entries"](raw)
    hashes = checks["manifest"](files["images.sha256"])
    script = inject(files["j72t-preinit"])
    name = checks["stage_name"](hashes)
    require(checks["image_root"](script, hashes).name == name, "Unexpected storage binding")
    require(sha(script.replace(name.encode(), b"j72t-android")) == checks["RECOVERY_PREINIT"],
            "Unrecognized status reporting code")
    rebuilt = merge["replace"](raw, {"j72t-preinit": script})
    with output.open("xb") as stream:
        output.chmod(0o600)
        stream.write(rebuilt)
    print("Offline USB recovery initrd", sha(rebuilt))


if __name__ == "__main__":
    prepare(Path(sys.argv[1]), Path(sys.argv[2]))
