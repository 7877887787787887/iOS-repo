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
BOUNDED = "5a3d4018926e68dd1081eec871692eef01d8c5ad3248ed82e72ad323fff44855"
REPRIME_MONO = "2af776ac806a84cdeaffdf58babae6ca1434aba10ead0ee7ec056702843192a8"
REPRIME = "c4b7cb983b7a22a22b8df8ed9cdce260a608e76bc5b2bd8c9f57cf47648b4424"
STEADY_MONO = "6212020489a871fe110ac65bb1ad1b848889c384e48978cbc742dd76c9911cb3"
STEADY = "71ec3a7f35532c3eefbc0a759864e74b5db18792c60c4b8d6f2ebfc732267688"
SUBMITTED = "a9a4010327013aa28b721d21e90c98711904b13d0bb9c4c5abe21c1db8aee127"
OUTPUT_LIB = "a58de22d6a42fedb40f58a48cbebb5350450f1ffbf8f4abecb14a9c1c15dda5d"
RESUMED = "f2e4ec529a2437d4eb2ba37dec55ef03309e15b0705577fffe2da6b77cbdab01"
RESUME_MONO = "2172acc8decc95ae15a8d94c9ccf020055f00764b2505dc9627d04b9a450930a"
CLOCKED = "b4d8debcdb51c507ae4542744e85aa9150d83f841ca8e98b6216bc6c3d871c91"
CLOCK_MONO = "3837e29ff273bd5ac46398f5f7d88ff8cacd3ab4a2cca5a74de95352e786c1a3"
MONO = "ef39865cb7d7463137a0f065158499fb2cd83090a2330874d8e88b52a91f0d5e"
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


def replace_library(payload, library, path, old, allowed):
    check(library.is_file() and not library.is_symlink() and digest(library) in allowed,
          "Unexpected ARM64 library for " + path)
    original = call("debugfs", "-R", "cat " + path, payload)
    check(hashlib.sha256(original).hexdigest() == old, "Unexpected original library " + path)
    def attrs():
        info = call("debugfs", "-R", "stat " + path, payload)
        check(b"Type: regular    Mode:  0644" in info and b"User:  1000   Group:  1000" in info
              and b"u:object_r:vendor_file:s0" in info, "Unexpected audio library metadata")
    attrs()
    data = library.read_bytes()
    (payload.parent / "pipe.so").write_bytes(data)
    commands = ["set_current_time @1798420000", "ea_get -f label " + path + " security.selinux",
                "rm " + path, "write pipe.so " + path, "sif " + path + " mode 0100644",
                "sif " + path + " uid 1000", "sif " + path + " gid 1000",
                "ea_set -f label " + path + " security.selinux"]
    for field in ("atime", "ctime", "mtime", "crtime"):
        commands += [f"sif {path} {field} @1798420000", f"sif {path} {field}_extra 0"]
    subprocess.run(["debugfs", "-w", "-f", "-", payload], check=True, capture_output=True,
                   input=("\n".join(commands) + "\n").encode(), cwd=payload.parent)
    attrs()
    check(call("debugfs", "-R", "cat " + path, payload) == data, "Audio library readback failed")


def build(aosp, vendor, dest, bounded=None, output=None):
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
            if bounded is not None:
                replace_library(payload, bounded, "/lib64/libnbaio_mono.so",
                                "9b7be1f7c2df2f5cb21c94a9de728ed4f6b48f680f579fc64ec25ff86da942cf",
                                (MONO, CLOCK_MONO, RESUME_MONO, STEADY_MONO, REPRIME_MONO))
            if output is not None:
                check(bounded is not None and digest(bounded) in (RESUME_MONO, STEADY_MONO, REPRIME_MONO),
                      "Expected a supported MonoPipe for output position tracking")
                replace_library(payload, output, "/lib64/libalsautilsv2.so",
                                "53cea10cfa8db596862161c2da12beae701b762dd1302cd7589ca79c2fcf51f1",
                                (OUTPUT_LIB,))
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
        archives = {MONO: BOUNDED, CLOCK_MONO: CLOCKED, RESUME_MONO: RESUMED}
        if output is not None:
            expected = {RESUME_MONO: SUBMITTED, STEADY_MONO: STEADY, REPRIME_MONO: REPRIME}[digest(bounded)]
        else:
            check(bounded is None or digest(bounded) in archives, "Steady playback requires output tracking")
            expected = NEW if bounded is None else archives[digest(bounded)]
        check(digest(new) == expected, "Unexpected paced audio archive")
        new.rename(dest)


if __name__ == "__main__":
    os.umask(0o077)
    if len(sys.argv) not in (4, 5, 6):
        sys.exit("Expected AOSP ORIGINAL_H4_VENDOR NEW_APEX [BOUNDED_LIBRARY [OUTPUT_LIBRARY]]")
    build(*(Path(p).absolute() for p in sys.argv[1:]))
