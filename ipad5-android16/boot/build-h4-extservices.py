"""Assemble a private Android 16 ExtServices cleanup fix for the J72t test build."""
import argparse
import hashlib
import os
from pathlib import Path
import re
import struct
import subprocess
import tempfile
import zipfile
import zlib

NAME = "com.android.extservices"
SOURCE = "2fdd4e49083d4659091e7e94432e9db8545f20e8d14e5cb603dc7e6479fd4587"
OLD_ROOT = b"32d64c20dcf89890ea839d0cd3a21226baf7ad6448712ab72b87826f941c8b81"
CERT = b"46c96885e5451a8c4d836d86848e5db1c1036695a8f42bd81fbfc11e8780355b"
TEST_CERT = b"a40da80a59d170caa950cf15c18c454d47a39b26989d8b640ecd745ba71bf5dc"
APP = "/priv-app/ExtServices-sminus@BP2A.250605.031.A2/ExtServices-sminus.apk"
SIGNATURES = {"META-INF/CERT.SF", "META-INF/CERT.RSA", "META-INF/MANIFEST.MF"}


def check(condition, message):
    if not condition:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def receiver_flag(dex):
    """Reproduce extservices-j72t-cleanup.patch in the pinned optimized AOSP APK."""
    check(sha(dex) == "49c49b66d2ce50308530df6ebcecab52e5838e107a8b4f2f9f7e48b41c03db6d",
          "Unexpected ExtServices code")
    # R8 inlined unregisterSelf on both exits. The shared const/4 v1
    # supplies only the flags argument. v3 remains DISABLED on both paths.
    check(dex[0xd685a:0xd685e] == bytes.fromhex("1201 1223")
          and dex[0xd68ce:0xd68d4] == bytes.fromhex("6e40 b004 4013")
          and dex[0xd68f6:0xd68fc] == bytes.fromhex("6e40 b004 5413"),
          "Unexpected receiver cleanup paths")
    patched = bytearray(dex)
    patched[0xd685b] = 0x11  # const/4 v1, PackageManager.DONT_KILL_APP
    patched[12:32] = hashlib.sha1(patched[32:]).digest()
    struct.pack_into("<I", patched, 8, zlib.adler32(patched[12:]))
    return bytes(patched)


def compressed_manifest(manifest, root):
    # In this release the compressed APEX's final field is the ASCII
    # SHA-256 root digest of the uncompressed APEX payload.
    check(manifest.endswith(b"\x62\x42\x0a\x40" + OLD_ROOT)
          and manifest.count(OLD_ROOT) == 1 and re.fullmatch(rb"[0-9a-f]{64}", root)
          and root != OLD_ROOT, "Unexpected compressed APEX binding")
    return manifest[:-64] + root


def build(system, aosp, output):
    check(system.is_file() and not system.is_symlink() and not os.path.lexists(output),
          "Expected a regular Android image and unused output")
    src = aosp / "packages/modules/ExtServices"
    receiver = src / "java/src/android/ext/services/common/AdServicesFilesCleanupBootCompleteReceiver.java"
    check(sha(receiver.read_bytes()) == "69ac17fea30364ab3e0a3eb87d2f22076dd977e03479fb6421c802e33e6d6b68",
          "Wrong AOSP source revision")
    sdk = aosp / "prebuilts/sdk/tools/linux"
    align = sdk / "bin/zipalign"
    signer = [aosp / "prebuilts/jdk/jdk21/linux-x86/bin/java", "-jar", sdk / "lib/apksigner.jar"]
    avb = aosp / "external/avb/avbtool.py"
    key = src / "apex" / NAME
    apkkey = aosp / "build/make/target/product/security/testkey"
    public = Path(str(key) + ".avbpubkey").read_bytes()
    pem = str(key) + ".pem"

    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        work = Path(tmp)

        def run(*args, stdin=None):
            return subprocess.run(args, cwd=work, input=stdin, check=True, stdout=subprocess.PIPE).stdout

        def verify(file):
            apk = file.suffix == ".apk"
            cert = TEST_CERT if apk else CERT
            report = run(*signer, "verify", "--print-certs", file)
            check(b"Signer #1 certificate SHA-256 digest: " + cert in report, "Unexpected test signer")
            run(align, "-c", *(["-P", "16", "4"] if apk else ["4096"]), file)
            with zipfile.ZipFile(file) as z:
                names = z.namelist()
                check(len(set(names)) == len(names) and z.testzip() is None, "Bad archive members")
                if not apk:
                    check(file.stat().st_size % 4096 == 0, "Misaligned ExtServices file size")
                    check(z.read("apex_pubkey") == public, "Wrong ExtServices public key")

        def package(old, edits):
            apk = old.suffix == ".apk"
            prefix = apkkey if apk else key
            dest = work / ("new" + old.suffix)
            unsigned, aligned = work / ("unsigned" + old.suffix), work / ("aligned" + old.suffix)
            with zipfile.ZipFile(old) as source:
                names = set(source.namelist()) - SIGNATURES
                check(edits.keys() <= names, "Missing original member")
                with zipfile.ZipFile(unsigned, "x") as z:
                    for info in source.infolist():
                        if info.filename in names:
                            data = edits[info.filename] if info.filename in edits else source.read(info)
                            z.writestr(zipfile.ZipInfo(info.filename, info.date_time), data,
                                       compress_type=info.compress_type)
                run(align, *(["-P", "16", "4"] if apk else ["4096"]), unsigned, aligned)
                run(*signer, "sign", "--key", str(prefix) + ".pk8", "--cert", str(prefix) + ".x509.pem",
                    "--v1-signer-name", "CERT", "--v4-signing-enabled", "false",
                    "--alignment-preserved", "true", *([] if apk else ["--align-file-size"]),
                    "--out", dest, aligned)
                verify(dest)
                with zipfile.ZipFile(dest) as z:
                    check(set(z.namelist()) - SIGNATURES == names, "Archive inventory changed")
                    for name in names:
                        expected = edits[name] if name in edits else source.read(name)
                        check(z.read(name) == expected, "Changed archive member " + name)
            return dest

        capex, apex, payload, apk = (work / n for n in ("old.capex", "old.apex", "payload.img", "old.apk"))
        capex.write_bytes(run("debugfs", "-R", "cat /system/apex/" + NAME + ".capex", system))
        check(sha(capex.read_bytes()) == SOURCE, "Unknown input ExtServices CAPEX")
        verify(capex)
        with zipfile.ZipFile(capex) as z:
            apex.write_bytes(z.read("original_apex"))
            manifest = z.read("apex_manifest.pb")
        verify(apex)
        with zipfile.ZipFile(apex) as z:
            payload.write_bytes(z.read("apex_payload.img"))
            salt = sha(z.read("apex_manifest.pb"))
        run(avb, "verify_image", "--key", pem, "--image", payload)
        check(sha(payload.read_bytes()) == "1f9fdd9a042d2dfd09646d537a78d77a7fdaa6faa98e76589fc1483dfafd7371",
              "Wrong ExtServices filesystem")
        apk.write_bytes(run("debugfs", "-R", "cat " + APP, payload))
        verify(apk)
        with zipfile.ZipFile(apk) as z:
            changed = receiver_flag(z.read("classes.dex"))
        new = package(apk, {"classes.dex": changed})
        run(avb, "erase_footer", "--image", payload)
        run("debugfs", "-R", "ea_get -f label " + APP + " security.selinux", payload)
        check((work / "label").read_bytes() == b"u:object_r:system_file:s0\0", "Wrong APK label")
        operations = ["set_current_time @1798420000", "rm " + APP, "write new.apk " + APP,
                      "sif " + APP + " mode 0100644", "sif " + APP + " uid 1000",
                      "sif " + APP + " gid 1000", "ea_set -f label " + APP + " security.selinux"]
        for field in ("atime", "ctime", "mtime", "crtime"):
            operations += [f"sif {APP} {field} @1798420000", f"sif {APP} {field}_extra 0"]
        run("debugfs", "-w", "-f", "-", payload, stdin=("\n".join(operations) + "\n").encode())
        run("e2fsck", "-fn", payload)
        check(run("debugfs", "-R", "cat " + APP, payload) == new.read_bytes(), "APK readback failed")
        attrs = run("debugfs", "-R", "stat " + APP, payload)
        check(b"Type: regular    Mode:  0644" in attrs and b"User:  1000   Group:  1000" in attrs
              and b"u:object_r:system_file:s0" in attrs, "Unexpected APK owner, mode or label")
        run(avb, "add_hashtree_footer", "--image", payload, "--algorithm", "SHA256_RSA4096",
            "--hash_algorithm", "sha256", "--do_not_generate_fec", "--key", pem,
            "--prop", "apex.key:" + NAME, "--salt", salt)
        run(avb, "verify_image", "--key", pem, "--image", payload)
        roots = re.findall(rb"Root Digest:\s+([0-9a-f]{64})", run(avb, "info_image", "--image", payload))
        check(len(roots) == 1, "Expected one verified ExtServices root")
        inner = package(apex, {"apex_payload.img": payload.read_bytes()})
        outer = package(capex, {"original_apex": inner.read_bytes(),
                               "apex_manifest.pb": compressed_manifest(manifest, roots[0])})
        for file in (new, inner, outer):
            print(file.suffix, file.stat().st_size, sha(file.read_bytes()))
        check(sha(outer.read_bytes()) == "7e56684ac42d962923e94304523099ecd9f8efa976ad503570b366d9f9212314",
              "ExtServices output differs from the tested module")
        with outer.open("rb") as stream:
            os.fsync(stream.fileno())
        os.link(outer, output)


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("system", "aosp", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    build(args.system.absolute(), args.aosp.resolve(strict=True), args.output.absolute())
