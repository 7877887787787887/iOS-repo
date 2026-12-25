"""Integration test against the desktop build's real modules in disposable ext4 images."""
from pathlib import Path
import json
import shutil
import subprocess
import os
import tempfile


def main():
    candidate = os.environ.get("J72T_KERNEL_CANDIDATE")
    root = Path(os.environ["J72T_WORK"])
    device = root / "aosp/device/apple/j72t-port"
    strip = root / "aosp/prebuilts/clang/host/linux-x86/clang-r547379/bin/llvm-strip"
    check = Path(__file__).with_name("verify-image-memory-profile.sh")
    with tempfile.TemporaryDirectory(prefix="j72t-vendor-test-") as temporary:
        work = Path(temporary)
        image = work / "test.img"
        tree = work / "vendor"
        modules = tree / "lib/modules"
        modules.mkdir(parents=True)
        (tree / "build.prop").write_text("ro.product.vendor.device=j72t-port\nro.config.low_ram=true\n"
                                         "dalvik.vm.heapgrowthlimit=128m\ndalvik.vm.heapsize=256m\n")
        (tree / "etc/init").mkdir(parents=True)
        memory = device / "android-stage/memory"
        shutil.copyfile(memory / "fstab.j72s.zram", tree / "etc/fstab.j72s.zram")
        shutil.copyfile(memory / "init.j72s.memory.rc", tree / "etc/init/init.j72s.memory.rc")
        # Use the board's load list, independent of the verifier's driver constants.
        names = []
        for line in (device / "android-hal/BoardConfigJ72sHal.mk").read_text().splitlines():
            if line.startswith("j72s_driver_names "):
                names.extend(line.split("=", 1)[1].split())
        if candidate:
            names.insert(names.index("snd-soc-apple-s8000-mca.ko"), "clk-apple-nco.ko")
        (modules / "modules.load").write_text("\n".join(names) + "\n")
        staging = work / "staging/lib/modules/0.0"
        source = staging / "vendor/lib/modules"
        shutil.copytree(Path(candidate) / "vendor-modules" if candidate else device / "vendor-inputs/modules", source)
        for module in source.glob("*.ko"):
            subprocess.run([strip, "--strip-debug", "-o", modules / module.name, module], check=True)
        for name in ["modules.builtin", "modules.order", "modules.builtin.modinfo"]:
            (staging / name).touch()
        subprocess.run(["depmod", "-b", work / "staging", "0.0"], check=True)
        (modules / "modules.dep").write_text(
            (staging / "modules.dep").read_text().replace("vendor/lib/", "/vendor/lib/"))

        def verify():
            subprocess.run(["mke2fs", "-q", "-F", "-t", "ext4", "-d", tree,
                            image, "32M"], check=True)
            return subprocess.run(["bash", check, image], text=True, capture_output=True,
                                  env={**os.environ, "J72T_KERNEL_CANDIDATE": candidate or ""})

        good = verify()
        if good.returncode:
            raise RuntimeError(good.stderr)
        receipt = work / "test.img.drivers.json"
        report = json.loads(receipt.read_text())["vendor_image_check"]
        receipt.unlink()
        print("Matched", report["matching_modules"], "modules and", len(report["load_order"]), "load entries")
        if candidate:
            order = modules / "modules.load"
            original = order.read_bytes()
            idx = names.index("clk-apple-nco.ko")
            wrong = names.copy()
            wrong[idx], wrong[idx + 1] = wrong[idx + 1], wrong[idx]
            order.write_text("\n".join(wrong) + "\n")
            bad = verify()
            if bad.returncode == 0 or receipt.exists() or "Unexpected vendor module load order" not in bad.stderr:
                raise RuntimeError("Failed to detect incorrect audio clock order: " + bad.stderr)
            order.write_bytes(original)
            print("Correctly rejected MCA before its NCO clock")
        shutil.copyfile(modules / "apple_z2.ko", modules / "powervr.ko")
        bad = verify()
        if bad.returncode == 0 or receipt.exists() or "Kernel mismatch in packaged powervr.ko" not in bad.stderr:
            raise RuntimeError("Failed to detect wrong GPU driver: " + bad.stderr)
        print("Correctly rejected a different ARM64 module under the GPU driver name")


if __name__ == "__main__":
    main()
