"""Re-sign a disposable AOSP H4 audio APEX for a paced virtual ALSA output."""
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
NEW = "fe256e3eb1f13d87d47aeff6af593a80b4a6304af84ad491f38c7fab94e26bd1"
CERT = b"a1ceeef0869dbff08b0d5f8b6f01fa608256aaee61e27fb1276721c3aa739f99"


def paced(service):
    check(hashlib.sha256(service).hexdigest() ==
          "e720bb329a5aebd8230914f9b37dfe1fcb3d6298a55e10dba92bed916a16585a",
          "Expected H4 ARM64 audio service")
    # StreamAlsa::start, inlined makeSink. x1 is mBufferSizeFrames, x2 the
    # format and w3 is the bool passed to MonoPipe. Use makeSink(true).
    off = 0xb6ea0
    check(service[off-8:off+12] == bytes.fromhex("613a40f9 a24301d1 e303192a fa0300aa 22060194"),
          "Unexpected AOSP MonoPipe constructor")
    return service[:off] + bytes.fromhex("23008052") + service[off+4:]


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
            expected = paced(call("debugfs", "-R", "cat " + HAL, payload))
            block = int(call("debugfs", "-R", "bmap " + HAL + " 182", payload))
            check(block == 225, "Unexpected H4 service extent")
            with payload.open("r+b") as stream:
                stream.truncate(21053440)
                stream.seek(block * 4096 + 0xea0)
                stream.write(expected[0xb6ea0:0xb6ea4])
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
