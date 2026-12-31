"""Re-sign a disposable AOSP H4 audio APEX for paced output and standby-aware position queries."""
import hashlib
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import zipfile

images = runpy.run_path(str(Path(__file__).with_name("responsive-images.py")))
check, digest = images["check"], images["digest"]
VENDOR = "8aefed483b76bc23e75d1df80025a9ee9fb39cc7c013a138c6b5a1ce38debbad"
APEX = "/apex/com.android.hardware.audio.apex"
HAL = "/bin/hw/android.hardware.audio.service-aidl.example"
OLD = "e0dc43889c3b3b7057a5241dd7fb87213ae6f3de76c96c6dc883b189755b69f9"
NEW = "5c105855f72ea440b385ba3fc07965bf77fbca54e4946f813764b792dbe05356"
CERT = b"a1ceeef0869dbff08b0d5f8b6f01fa608256aaee61e27fb1276721c3aa739f99"


GUARD = "440929b53cd3b83c2f1fd2b24957b3e05fd1d7b651754c8643f1dccf12642a28"
TOOLS = "prebuilts/clang/host/linux-x86/clang-r547379/bin"
POSITION = 0xb3ffc
LENGTH = 60


def position(aosp, d):
    tool = aosp / TOOLS
    src = Path(__file__).resolve().with_name("h4-pcm-position.cpp")
    layout = d / "position.ld"
    layout.write_text("SECTIONS { .text 0xb3ffc : { *(.text.entry) *(.text) } }\n")
    obj, elf, output = (d / name for name in ("position.o", "position.elf", "position.bin"))
    call(tool / "clang++", "--target=aarch64-linux-android36", "-Oz", "-ffreestanding",
         "-fno-exceptions", "-fno-rtti", "-c", src, "-o", obj)
    call(tool / "ld.lld", "--entry=direct", "--defsym=alsa_position=0xb885c",
         "-T", layout, "-o", elf, obj)
    call(tool / "llvm-objcopy", "-O", "binary", "-j", ".text", elf, output)
    check(output.stat().st_size == LENGTH and digest(output) == GUARD, "Unexpected position method")
    return output.read_bytes()


def paced(service, guard):
    check(hashlib.sha256(service).hexdigest() ==
          "e720bb329a5aebd8230914f9b37dfe1fcb3d6298a55e10dba92bed916a16585a",
          "Expected H4 ARM64 audio service")
    # StreamAlsa::start, inlined makeSink. x1 is mBufferSizeFrames, x2 the
    # format and w3 is the bool passed to MonoPipe. Use makeSink(true).
    off = 0xb6ea0
    check(service[off-8:off+12] == bytes.fromhex("613a40f9 a24301d1 e303192a fa0300aa 22060194"),
          "Unexpected AOSP MonoPipe constructor")
    check(len(guard) == LENGTH and hashlib.sha256(guard).hexdigest() == GUARD,
          "Unexpected H4 standby method")
    check(service[POSITION+24:POSITION+36] == guard[24:36], "Unexpected primary stream adjustment")
    return (service[:POSITION] + guard + service[POSITION+LENGTH:off]
            + bytes.fromhex("23008052") + service[off+4:])


def call(*args):
    return subprocess.check_output(args, stderr=subprocess.PIPE)


def build(aosp, vendor, dest):
    check(digest(vendor) == VENDOR and not dest.exists() and not dest.is_symlink(),
          "Expected the unmodified H4 vendor image and a new destination")
    avb = aosp / "external/avb/avbtool.py"
    keys = aosp / "hardware/interfaces/apexkey/com.android.hardware"
    key = Path(str(keys) + ".pem")
    sdk = aosp / "prebuilts/sdk/tools/linux"
    signer = [aosp / "prebuilts/jdk/jdk21/linux-x86/bin/java", "-jar", sdk / "lib/apksigner.jar"]

    def verify(file):
        info = call(*signer, "verify", "--print-certs", file)
        check(b"Signer #1 certificate SHA-256 digest: " + CERT in info, "Unexpected APEX signer")
        call(sdk / "bin/zipalign", "-c", "4096", file)

    with tempfile.TemporaryDirectory(dir=dest.parent) as temp:
        d = Path(temp)
        old, payload, unsigned, aligned, new = (d / name for name in
            ("original.apex", "payload.img", "unsigned.zip", "aligned.zip", "new.apex"))
        old.write_bytes(call("debugfs", "-R", "cat " + APEX, vendor))
        check(digest(old) == OLD, "Unexpected audio APEX")
        verify(old)
        with zipfile.ZipFile(old) as src:
            payload.write_bytes(src.read("apex_payload.img"))
            call(avb, "verify_image", "--image", payload, "--key", key)
            check(digest(payload) == "a13e095271d3fe11dbcb3bac8ac4a96b6e066df87d974e8f093f7ead593ac550",
                  "Unexpected audio filesystem")
            expected = paced(call("debugfs", "-R", "cat " + HAL, payload), position(aosp, d))
            # The position method spans logical blocks 179 and 180.
            for block in (179, 180, 182):
                physical = int(call("debugfs", "-R", f"bmap {HAL} {block}", payload))
                check(physical == 43 + block, "Unexpected H4 service extent")
            with payload.open("r+b") as stream:
                stream.truncate(21053440)
                for offset, size in ((POSITION, LENGTH), (0xb6ea0, 4)):
                    stream.seek(43 * 4096 + offset)
                    stream.write(expected[offset:offset+size])
            check(call("debugfs", "-R", "cat " + HAL, payload) == expected, "Audio readback failed")
            call("e2fsck", "-fn", payload)
            call(avb, "add_hashtree_footer", "--image", payload, "--algorithm", "SHA256_RSA4096",
                 "--hash_algorithm", "sha256", "--do_not_generate_fec", "--key", key,
                 "--prop", "apex.key:com.android.hardware",
                 "--salt", "8691b93c9d0a528bbd75acc5d98a6c294b0d3753064878dcc89cffa1a6e37f65")
            call(avb, "verify_image", "--image", payload, "--key", key)
            members = {i.filename: i for i in src.infolist() if not i.filename.startswith("META-INF/")}
            with zipfile.ZipFile(unsigned, "x") as out:
                for name, item in members.items():
                    data = payload.read_bytes() if name == "apex_payload.img" else src.read(name)
                    out.writestr(zipfile.ZipInfo(name, item.date_time), data, compress_type=item.compress_type)
            call(sdk / "bin/zipalign", "4096", unsigned, aligned)
            call(*signer, "sign", "--key", str(keys) + ".pk8", "--cert", str(keys) + ".x509.pem",
                 "--alignment-preserved", "true", "--v1-signer-name", "CERT", "--v4-signing-enabled", "false", "--out", new, aligned)
            verify(new)
            with zipfile.ZipFile(new) as out:
                check({n for n in out.namelist() if not n.startswith("META-INF/")} == set(members),
                      "Unexpected audio archive members")
                for name in members:
                    check(out.read(name) == (payload.read_bytes() if name == "apex_payload.img" else src.read(name)),
                          "Unexpected APEX member " + name)
        print("Verified signed APEX", digest(new), flush=True)
        check(digest(new) == NEW, "Unexpected paced audio archive")
        new.rename(dest)


if __name__ == "__main__":
    os.umask(0o077)
    build(*(Path(p).absolute() for p in sys.argv[1:]))
