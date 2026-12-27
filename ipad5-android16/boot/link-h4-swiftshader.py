#!/usr/bin/env python3
"""Link the private VM queue experiment from a completed H4 object manifest."""
import argparse
from collections import defaultdict
from hashlib import sha256
from pathlib import Path
import subprocess
import tempfile

CLANG = Path("prebuilts/clang/host/linux-x86/clang-r547379")
ARCHIVES = dict(swiftshader_astc=11, swiftshader_debug=1, swiftshader_marl=7,
                **{"swiftshader_spirv-tools": 190}, libswiftshadervk_llvm=9,
                libLLVM16_swiftshader=1168)
COUNTS = dict(ARCHIVES, crtbegin_so=1, crtbrand=1, crtend_so=1, crt_pad_segment=1,
              **{"vulkan.pastel": 81})
DEPS = ("system/lib64/libnativewindow.so", "vendor/lib64/libhardware.so",
        "system/lib64/libsync.so", "system/lib64/liblog.so", "vendor/lib64/libc++.so",
        "runtime/lib64/bionic/libc.so", "runtime/lib64/bionic/libm.so",
        "runtime/lib64/bionic/libdl.so")


def objects(root):
    groups = defaultdict(list)
    seen = set()
    for row in (root / "objects.txt").read_text().splitlines():
        name, raw = row.split(" ", 1)
        obj = Path(raw).resolve(strict=True)
        if (str(obj) != raw or not obj.is_relative_to(root / "soong")
                or not obj.is_file() or obj.suffix != ".o" or obj in seen):
            raise ValueError("unexpected object path")
        groups[name].append(obj)
        seen.add(obj)
    if {k: len(v) for k, v in groups.items()} != COUNTS:
        raise ValueError("unexpected SwiftShader object inventory")
    return groups


def validate(so):
    def lines(flag):
        return subprocess.check_output(["readelf", "-W", flag, so], text=True).splitlines()

    deps = [line.split("[")[-1].split("]")[0] for line in lines("-d")
            if "(NEEDED)" in line or "(SONAME)" in line]
    if deps != [Path(dep).name for dep in DEPS] + ["vulkan.pastel.so"]:
        raise ValueError(f"unexpected driver dependencies {deps}")
    exports = {f[7] for line in lines("--dyn-syms") if len(f := line.split()) >= 8
               and f[0].removesuffix(":").isdigit() and f[6] != "UND"}
    if exports != {"HMI", "vk_icdGetInstanceProcAddr", "vk_icdGetPhysicalDeviceProcAddr",
                   "vk_icdNegotiateLoaderICDInterfaceVersion"}:
        raise ValueError(f"unexpected driver exports {exports}")
    align = {line.split()[-1] for line in lines("-l") if line.strip().startswith("LOAD ")}
    if align != {"0x4000"} or not any("AArch64" in line for line in lines("-h")):
        raise ValueError("driver must use AArch64 and 16 KiB LOAD alignment")


def link(root, runtime):
    obj = objects(root)
    with tempfile.TemporaryDirectory(dir=root) as work:
        archives = []
        for name in ARCHIVES:
            target = Path(work) / (name + ".a")
            subprocess.run([CLANG / "bin/llvm-ar", "rcsD", target, *obj[name]], check=True)
            archives.append(target)
        so = Path(work) / "vulkan.pastel.so"
        subprocess.run([
            CLANG / "bin/clang++", "-target", "aarch64-linux-android36",
            "-fuse-ld=lld", "-nostdlib", "-shared", "-o", so,
            "-Wl,-z,max-page-size=16384,-z,now,-z,relro,-z,noexecstack",
            "-Wl,-z,separate-code,-z,separate-loadable-segments",
            "-Wl,--no-undefined,--icf=safe,--gc-sections,--pack-dyn-relocs=android+relr",
            "-Wl,-Bsymbolic,-soname,vulkan.pastel.so,--build-id=sha1,--fatal-warnings",
            "-Wl,--no-undefined-version,--exclude-libs=libclang_rt.builtins-aarch64-android.a",
            "-Wl,--version-script,external/swiftshader/src/Vulkan/android_vk_swiftshader.lds",
            *obj["crtbegin_so"], *obj["crtbrand"], *obj["vulkan.pastel"], *archives,
            CLANG / "android_libc++/platform/aarch64/lib/libc++demangle.a",
            CLANG / "lib/clang/20/lib/linux/libclang_rt.builtins-aarch64-android.a",
            *(runtime / dep for dep in DEPS), *obj["crtend_so"], *obj["crt_pad_segment"]
        ], check=True)
        subprocess.run([CLANG / "bin/llvm-strip", "--strip-unneeded", so], check=True)
        validate(so)
        print(sha256(so.read_bytes()).hexdigest(), so.name, so.stat().st_size)
        so.replace(root / so.name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("build", type=Path)
    parser.add_argument("runtime", type=Path)
    args = parser.parse_args()
    link(args.build.resolve(strict=True), args.runtime.resolve(strict=True))
