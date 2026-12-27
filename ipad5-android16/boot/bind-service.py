"""Bind the seven-minute J72t USB trial to exactly one tested image combination."""
from pathlib import Path
import gzip
import os
import runpy
import sys
import tempfile

merge = runpy.run_path(str(Path(__file__).with_name("merge-orchard-trial.py")))
c, t = merge["checks"], merge["tools"]
sha, require = t["sha"], t["require"]
SERVICE = {
    "system.img": "d2c6a2bc9985e4d3f4a0b2466d770f1236802e9baef790b6d30eb75ed837f9de",
    "vendor.img": "c7f9a3e98417bf7db94bfbea390226de6f242ca01b8ae7a6dd730c1a9cd233cc",
}


ADBE = {
    "system.img": "ef78dcf8b103b7d1103d892acce0c7a4e282a580db9ecb6eb2df3b2dbb8eb969",
    "vendor.img": "8aefed483b76bc23e75d1df80025a9ee9fb39cc7c013a138c6b5a1ce38debbad",
}


def bind(src, kernel, pair, output, *, adbe=False, h4=False):
    selected = ADBE if adbe or h4 else SERVICE
    require(not output.exists() and not output.is_symlink(), "Output already exists")
    listing = (src / "SHA256SUMS").read_bytes()
    require(sha(listing) == "cf525f2f6d00be2fb9660ec452fbb26c1b1e7c4375a6431cc88a3d1bebbd04fd",
            "Wrong embedded-firmware trial")
    payload = {}
    for line in listing.decode().splitlines():
        pin, name = line.split("  ")
        path = src / name
        require(path.is_file() and not path.is_symlink(), "Regular file expected")
        payload[name] = path.read_bytes()
        require(sha(payload[name]) == pin, "Changed " + name)
    old, members, _ = c["verify_inputs"](payload["linux"], payload["initrd"],
                                        t["BUILTIN_TIMER"], t["BUILTIN_INITRD"])
    manifest = members["images.sha256"]
    for name, digest in selected.items():
        image = pair / name
        require(image.is_file() and not image.is_symlink(), "Regular image expected")
        with image.open("rb") as stream:
            c["verify_image"](stream, digest, name)
        manifest = manifest.replace(old[name].encode(), digest.encode())
    before, after = (c["stage_name"](p).encode() for p in (old, selected))
    edits = {"images.sha256": manifest, "j72t-preinit": members["j72t-preinit"].replace(before, after)}
    payload["initrd"] = merge["replace"](gzip.decompress(payload["initrd"]), edits)
    payload["linux"] = kernel.read_bytes()
    payload["images.sha256"] = manifest
    args = payload["required-args.txt"].replace(b"j72t_return=300", b"j72t_return=420")
    require(sha(args) == "b2e3d30dcff51d5f0089cd9252e6ae78beba329ac84b8caac46b007e4c220473", "Timer arguments")
    if h4:
        args = args.replace(b"console=tty0 fbcon=nodefer loglevel=7", b"console=null")
        require(sha(args) == "0fe109598a910701318d3c4ea81177d7c17b7b6a0601b754996316e50e526ce0", "H4 arguments")
    payload["required-args.txt"] = args
    hashes, checked, _ = c["verify_inputs"](payload["linux"], payload["initrd"],
                                           t["H4_TIMER" if h4 else "SERVICE_TIMER"],
                                           t["ADBE_INITRD" if adbe or h4 else "SERVICE_INITRD"])
    t["check_tools"](payload["linux"], checked["orchard/return"], True, service=True, h4=h4)
    require(hashes == selected and checked == {**members, **edits}
            and c["image_root"](checked["j72t-preinit"], hashes).name.encode() == after,
            "Changed recovery payload")
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        trial = Path(tmp) / "trial"
        trial.mkdir(mode=0o700)
        for name, content in payload.items():
            (trial / name).write_bytes(content)
        (trial / "SHA256SUMS").write_text("".join(f"{sha(data)}  {name}\n" for name, data in payload.items()))
        trial.rename(output)
    print("Verified J72t service kernel, timer, board, staged images and unchanged recovery contents")


if __name__ == "__main__":
    os.umask(0o077)
    adbe = sys.argv[1:2] == ["--adbe"]
    h4 = sys.argv[1:2] == ["--h4"]
    if adbe or h4:
        del sys.argv[1]
    if len(sys.argv) != 5:
        raise SystemExit("Expected BUILTIN_TRIAL SERVICE_IMAGE_GZ SERVICE_PAIR NEW_DIRECTORY")
    bind(*(Path(x).absolute() for x in sys.argv[1:]), adbe=adbe, h4=h4)
