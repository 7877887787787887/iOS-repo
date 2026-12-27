"""Build the private J72t NVMe handoff pair offline, without changing boot entries."""
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
import gzip

here = Path(__file__).resolve().parent
boards = runpy.run_path(str(here / "check-ans-boards.py"))
kernel = runpy.run_path(str(here / "check-ans-kernel.py"))
pvr = runpy.run_path(str(here / "bind-pvr-recovery.py"))
require, sha = pvr["require"], pvr["sha"]
MANIFEST = "15d58aa8ab9bcd7336895784c34020f53280c9aa49e30aa21cee6c89356a2441"
TRIAL = "2e5598b7ad2c73c148025f16d7100907b64b630895261376394d926e54e3916c"


def verify_vendor_digest(vendor, pin):
    require(sha(vendor.read_bytes()) == pin, "Incorrect vendor")


def verify_vendor(build, vendor, scratch, pin):
    verify_vendor_digest(vendor, pin)
    versions = {line.split()[1]: int(line.split()[0], 16)
                for line in (build / "Module.symvers").read_text().splitlines()}
    listing = subprocess.check_output(["debugfs", "-R", "ls -p /lib/modules", vendor], text=True)
    names = [row.split("/")[5] for row in listing.splitlines() if row.startswith("/")]
    modules = [scratch / name for name in names if name.endswith(".ko")]
    require(len(modules) == 41, "Incomplete vendor modules")
    commands = "".join(f"dump /lib/modules/{p.name} {p.name}\n" for p in modules)
    subprocess.run(["debugfs", "-f", "-", vendor], cwd=scratch, input=commands, text=True,
                   stdout=subprocess.DEVNULL, check=True)
    count = 0
    for module in modules:
        refs = subprocess.check_output(["modprobe", "--show-modversions", module], text=True)
        imports = {s: int(c, 16) for c, s in (row.split() for row in refs.splitlines())}
        require("module_layout" in imports and all(versions.get(k) == v for k, v in imports.items()),
                "Incompatible module " + module.name)
        count += len(imports)
    print(f"PASS 41 Android vendor modules, {count} versioned imports")


def make_tree(build, target):
    folder = build / "arch/arm64/boot/dts/apple"
    boards["compare"](folder)
    stock = folder / "s8003-j72t.dtb"
    shutil.copyfile(stock, target)
    for node, flag in boards["NODES"]:
        subprocess.run(["fdtput", target, node, flag], check=True)
    lines = boards["render"](target).splitlines(keepends=True)
    added = {flag + ";" for _, flag in boards["NODES"]}
    require({s.strip() for s in lines} >= added and
            "".join(s for s in lines if s.strip() not in added) == boards["render"](stock),
            "Unexpected device tree changes")


def prepare(build, bundle, output):
    require(not output.exists() and not output.is_symlink(), "Use a new output directory")
    require(sha((build / "ans-kernel.sha256").read_bytes()) == MANIFEST, "Wrong kernel build")
    kernel["verify"](build)
    trial = bundle / "trial"
    vendor_pins = {TRIAL: pvr["PVR"],
                   "c0f7c5f7ee2aaa5e1355b9250d18a6a000c539c9318f02488ceb0876b9455d12": pvr["FW_VENDOR"],
                   "057186389369578a8c345cf78b3bf35b154d81cc5515f107496477705a406b91": pvr["RESPONSIVE_VENDOR"],
                   "fe08b8217fb3b0dfa1f520de18b306c78abf130e338822915c9865759293fa38": pvr["RESPONSIVE_VENDOR"],
                   "12e67a0456fea9024ea03bbc6353d50870e074a69a89165ab44c650bcc813e3b": pvr["XRGB"]}
    pin = vendor_pins.get(sha((trial / "SHA256SUMS").read_bytes()))
    require(pin is not None, "Unexpected trial list")
    for line in (trial / "SHA256SUMS").read_text().splitlines():
        digest, name = line.split()
        require(sha((trial / name).read_bytes()) == digest, "Changed trial file " + name)
    raw = gzip.decompress((trial / "initrd").read_bytes())
    entries = pvr["tools"]["entries"]
    files, _ = entries(raw, {})
    require(files["images.sha256"] == (trial / "images.sha256").read_bytes(), "Wrong binding")
    hashes = pvr["c"]["manifest"](files["images.sha256"])
    system = pvr["RESPONSIVE_SYSTEM"] if pin == pvr["RESPONSIVE_VENDOR"] else pvr["merge"]["SYSTEM"]
    if pin == pvr["FW_VENDOR"]:
        system = pvr["FW_SYSTEM"]
    require(hashes == {"system.img": system, "vendor.img": pin}, "Pair mismatch")
    with (bundle / "pair/system.img").open("rb") as stream:
        pvr["c"]["verify_image"](stream, hashes["system.img"], "system.img")
    script = files["j72t-preinit"]
    guard = b'cat /sys/devices/system/cpu/possible)" = 0 ]'
    require(script.count(guard) == 1, "Unknown CPU guard")
    script = script.replace(guard, guard.replace(b"= 0 ]", b"= 0-1 ]"))
    changes = {"j72t-preinit": script}
    for name in ("nvme-core.ko", "nvme.ko"):
        changes["storage/" + name] = (build / "drivers/nvme/host" / name).read_bytes()
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        work = Path(tmp)
        verify_vendor(build, bundle / "pair/vendor.img", work, pin)
        out = work / "pair"
        out.mkdir(mode=0o700)
        make_tree(build, out / "s8003-j72t.dtb")
        shutil.copyfile(build / "arch/arm64/boot/Image", out / "Image")
        (out / "initrd").write_bytes(pvr["merge"]["replace"](raw, changes))
        after, _ = entries(gzip.decompress((out / "initrd").read_bytes()), {})
        require(after == {**files, **changes}, "Unexpected ramdisk mutation")
        args = (trial / "required-args.txt").read_text()
        require(args.count("nr_cpus=1 j72t_return=300 ") == 1, "Wrong timer")
        args = args.replace("nr_cpus=1 j72t_return=300 ", "nr_cpus=2 j72t_return=300-dual ")
        (out / "receiver.args").write_text("j72t.ans=receive-v1 " + args)
        (out / "HOST-ONLY.txt").write_text("Offline only. No verified physical storage return.\n")
        sums = "".join(f"{sha(p.read_bytes())}  {p.name}\n" for p in sorted(out.iterdir()))
        (out / "SHA256SUMS").write_text(sums)
        out.rename(output)
        print(sums, end="")


if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit("Expected FULL_KERNEL_BUILD PVR_BUNDLE NEW_OUTPUT")
    prepare(*(Path(s).absolute() for s in sys.argv[1:]))
