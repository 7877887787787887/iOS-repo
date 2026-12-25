"""Verify J72t early storage and staged vendor modules in WSL without opening a disk."""
import argparse
import gzip
import json
import hashlib
import re
import runpy
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import zlib


def embedded_config(kernel):
    # IKCONFIG is compressed separately inside the decompressed Linux image.
    with gzip.open(kernel / "Image.gz", "rb") as stream:
        image = stream.read()
    start = image.index(b"IKCFG_ST" + bytes.fromhex("1f8b08")) + 8
    decoder = zlib.decompressobj(16 + zlib.MAX_WBITS)
    config = decoder.decompress(image[start:])
    if not decoder.eof or not decoder.unused_data.startswith(b"IKCFG_ED"):
        raise ValueError("Invalid embedded Linux kernel configuration")
    if config != (kernel / "candidate.config").read_bytes():
        raise ValueError("Embedded kernel config differs from candidate.config")
    return set(config.decode().splitlines())


def live_tree():
    # Keep device-specific boot data off disk outside the temporary validation directory.
    command = [
        os.environ.get("J72T_SSH", "ssh"), "-T", "-o", "BatchMode=yes",
        "-o", "StrictHostKeyChecking=yes", "-o", "ConnectTimeout=8",
        "pi@raspberrypi",
        "lsusb -d 05ac:1014 >/dev/null || exit 42\n"
        "exec ssh -T -o BatchMode=yes -o StrictHostKeyChecking=yes "
        "-o ProxyCommand=none -o ConnectTimeout=8 ipad sudo -n cat /sys/firmware/fdt",
    ]
    result = subprocess.run(command, capture_output=True, timeout=25)
    if result.returncode == 42:
        raise ValueError("Pi does not see the iPad Linux USB interface (05ac:1014)")
    result.check_returncode()
    if result.stdout[:4] != bytes.fromhex("d00dfeed"):
        raise ValueError("No flattened device tree received")
    return result.stdout


def image_modules(image, root, directory, expected, roots, source_tree):
    """Inspect a raw vendor image read-only, without extracting arbitrary filenames."""
    if not image.is_file() or image.is_symlink():
        raise ValueError("Expected a regular vendor image")
    with image.open("rb") as f:
        f.seek(1080)
        if f.read(2) != b"\x53\xef":
            raise ValueError("Expected a raw ext4 vendor image")

    def read(command):
        result = subprocess.run(["debugfs", "-R", command, str(image)],
                                check=True, capture_output=True)
        if any(line and not line.startswith(b"debugfs ") for line in result.stderr.splitlines()):
            raise ValueError(f"debugfs failed for {command}: {result.stderr.decode(errors='replace')}")
        return result.stdout

    if b"ro.product.vendor.device=j72t-port" not in read("cat /build.prop").splitlines():
        raise ValueError("Unexpected vendor device")
    inventory = read("ls -p /lib/modules").decode().splitlines()
    names = {row.split("/")[5] for row in inventory if row.startswith("/")}
    required = {module.name for module in expected}
    if {name for name in names if name.endswith(".ko")} != required:
        raise ValueError("Vendor image module list differs from kernel dependency closure")
    load_order = read("cat /lib/modules/modules.load").decode().split()
    if load_order != [name + ".ko" for name in roots]:
        raise ValueError("Unexpected vendor module load order")
    dependencies = {}
    valid_paths = {"/vendor/lib/modules/" + name for name in required}
    for line in read("cat /lib/modules/modules.dep").decode().splitlines():
        if not line.strip():
            continue
        source, sep, targets = line.partition(":")
        paths = [source, *targets.split()]
        if not sep or source in dependencies or any(path not in valid_paths for path in paths):
            raise ValueError(f"Unexpected vendor dependency entry: {line}")
        dependencies[source] = paths[1:]
    if len(dependencies) != len(required):
        raise ValueError("Incomplete vendor module dependency index")
    # Compare the transitive dependencies for each module against the selected kernel.
    # A dependency reachable from another driver might still be missing where needed.
    original_paths = {p.relative_to(source_tree).as_posix() for p in expected}
    for entry in (source_tree / "modules.dep").read_text().splitlines():
        key, _, deps = entry.partition(":")
        if key in original_paths:
            installed = dependencies["/vendor/lib/modules/" + Path(key).name]
            if {Path(p).name for p in installed} != {Path(p).name for p in deps.split()}:
                raise ValueError(f"Vendor dependencies differ for {key}")
    # All staged drivers should be reachable from the explicit load list.
    pending = ["/vendor/lib/modules/" + name for name in load_order]
    reachable = set()
    while pending:
        path = pending.pop()
        if path not in reachable:
            reachable.add(path)
            pending.extend(dependencies[path])
    if reachable != dependencies.keys():
        raise ValueError("Vendor dependency index leaves modules unreachable")

    aosp = root / "aosp"
    variables = (aosp / "out-j72t/soong/make_vars-j72t_ui.mk").read_text()
    match = re.search(r"^SOONG_LLVM_STRIP := (prebuilts/clang/host/linux-x86/clang-[\w.-]+/bin/llvm-strip)$",
                      variables, re.MULTILINE)
    if not match:
        raise ValueError("Could not identify the J72t build's LLVM strip tool")
    strip = aosp / match.group(1)
    hashes = {}
    for module in expected:
        if not re.fullmatch(r"[\w.-]+\.ko", module.name):
            raise ValueError("Invalid kernel module name")
        output = directory / "stripped.ko"
        subprocess.run([strip, "-o", output, "--strip-debug", module], check=True)
        actual = read("cat /lib/modules/" + module.name)
        if actual != output.read_bytes():
            raise ValueError(f"Kernel mismatch in packaged {module.name}")
        hashes[module.name] = hashlib.sha256(actual).hexdigest()
    with image.open("rb") as source:
        digest = hashlib.file_digest(source, "sha256").hexdigest()
    return dict(image=str(image), image_sha256=digest, matching_modules=len(hashes), load_order=load_order,
                stripped_module_sha256=hashes)


def check_build(build, kernel, overlay, inputs):
    """Bind the symbol table check to the actual output tree used for this candidate."""
    for relative, name in ((".config", "candidate.config"),
                           ("include/config/kernel.release", "kernel-release.txt"),
                           ("arch/arm64/boot/Image.gz", "Image.gz"),
                           ("arch/arm64/boot/dts/apple/s8003-j72t.dtb", "s8003-j72t.dtb")):
        if (build / relative).read_bytes() != (kernel / name).read_bytes():
            raise ValueError(f"Kernel build mismatch for {name}")
    checker = Path(__file__).resolve().parents[1] / "kernel/check-module-versions.py"
    return runpy.run_path(str(checker))["check"](build, overlay, inputs)


def vendor_roots(vendor, include_clock):
    return (vendor.DRIVERS + vendor.COPROCESSOR_DRIVERS
            + (("clk-apple-nco",) if include_clock else ())
            + vendor.AUDIO_DRIVERS + vendor.WIRELESS_DRIVERS)


def verify_vendor_modules(kernel, inputs, release, directory, args):
    import vendor_modules as vendor
    from stage_j72s_early_storage import extract_module_inputs, verify_module

    source = directory / "kernel-modules"
    extract_module_inputs(kernel / "modules.tar.gz", release, source)
    roots = vendor_roots(vendor, bool(args.candidate))
    expected = vendor.select_modules(source, roots)
    if {item.name for item in inputs.glob("*.ko")} != {item.name for item in expected}:
        raise ValueError("Staged vendor module list differs from kernel dependency closure")
    for original in expected:
        staged = inputs / original.name
        if staged.is_symlink() or staged.read_bytes() != original.read_bytes():
            raise ValueError(f"Unexpected staged vendor module: {original.name}")
        verify_module(staged, release)
    report = (image_modules(args.vendor_image, args.root, directory, expected, roots, source)
              if args.vendor_image else None)
    return len(expected), report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--validation", type=Path, required=True,
                        help="Path to the J72t checkout's validation directory")
    parser.add_argument("--root", type=Path, default=os.environ.get("J72T_WORK"), required="J72T_WORK" not in os.environ)
    parser.add_argument("--candidate", type=Path,
                        help="Isolated bundle containing kernel/ and vendor-modules/")
    parser.add_argument("--kernel-build", type=Path, help="Matching kernel O= directory for --candidate")
    parser.add_argument("--vendor-image", type=Path, help="Verify the packaged drivers in raw vendor.img")
    parser.add_argument("--live", action="store_true", help="Check the Linux iPad via the Pi")
    args = parser.parse_args()
    if args.kernel_build and not args.candidate:
        parser.error("--kernel-build requires --candidate")
    sys.path.insert(0, str(args.validation.resolve()))
    sys.path.insert(0, str(args.root / "aosp/device/apple/j72t-port/scripts"))
    import package_j72s_first_stage as pack
    import check_j72s_internal_dtb as dt
    from stage_j72s_early_storage import stage_storage

    kernel = (args.candidate or args.root) / "kernel"
    inputs = (args.candidate / "vendor-modules" if args.candidate else
              args.root / "aosp/device/apple/j72t-port/vendor-inputs/modules")
    hashes = pack.checksums(kernel / "SHA256SUMS", pack.INTERNAL_KERNEL_ARTIFACTS)
    for name, digest in hashes.items():
        pack.copy_verified(kernel / name, digest)
    pack.check_required_config(kernel / "candidate.config")
    config = embedded_config(kernel)
    with tempfile.TemporaryDirectory(prefix="j72t-check-") as directory:
        overlay = Path(directory) / "modules"
        release, modules = stage_storage(kernel, overlay, transport="internal-nvme")
        digest = pack.verify_storage_overlay(kernel / pack.INTERNAL_OVERLAY, overlay)
        if digest != hashes[pack.INTERNAL_OVERLAY]:
            raise ValueError("NVMe overlay changed during verification")
        vendor_count, packaged = verify_vendor_modules(kernel, inputs, release, Path(directory), args)
        versions = None
        if args.candidate:
            versions = check_build(args.kernel_build or args.root / "kernel-android-v2",
                                   kernel, overlay, inputs)
        with pack.regular_file(kernel / pack.INTERNAL_DTB) as source:
            tree = dt.DeviceTree(source)
            if tree.strings("/", "compatible")[:2] != ["apple,j72t", "apple,s8003"]:
                raise ValueError("Expected J72t/S8003")
            dt.check_storage_port(tree, "s8003")
            report = dict(board="apple,j72t", release=release, modules=modules,
                          kernel_directory=str(kernel), kernel_sha256=hashes["Image.gz"],
                          vendor_inputs=str(inputs),
                          verified_overlay_sha256=digest, storage_port="passed",
                          matching_vendor_module_inputs=vendor_count,
                          checked_module_import_counts=versions,
                          vendor_image_check=packaged,
                          embedded_kernel_config="matches candidate.config",
                          missing_userdata_options=sorted(set(pack.USERDATA_CONFIG) - config),
                          live_linux_tree="unchecked", android_boot="untested")
            try:
                dt.hmb_region(tree)
                report["compiled_tree_hmb"] = "valid static reservation"
            except ValueError as error:
                report["compiled_tree_hmb"] = str(error)
        if args.live:
            try:
                path = Path(directory) / "live.dtb"
                path.write_bytes(live_tree())
                live = dt.validate(path, board="j72t")
                report["live_linux_tree"] = "passed"
                report["live_hmb_bytes"] = live["hmb"]["size"]
            except (ValueError, OSError, subprocess.SubprocessError) as error:
                report["live_linux_tree"] = str(error)
        print(json.dumps(report, indent=2))
        if args.candidate and report["missing_userdata_options"]:
            return 3
        if args.live and report["live_linux_tree"] != "passed":
            return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
