"""Fetch the pinned Android Common Kernel inputs and existing board patch."""
from base64 import b64decode
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import hashlib
import json
import runpy
from urllib.request import urlopen

ack = "2b61eb911346e930d0453e4b405b52f6c17df1f1"
root = Path(os.environ["J72T_WORK"]) / Path("ack-reference")
files = ["drivers/md/Kconfig","drivers/md/Makefile","include/linux/blk_types.h","include/linux/blk-crypto.h","block/bio.c","block/blk-crypto-fallback.c","fs/crypto/block.c","include/linux/fscrypt.h","fs/f2fs/data.c","drivers/md/dm-default-key.c"]


def get(url):
    with urlopen(url, timeout=45) as response:
        return response.read()


def fetch(path):
    url = f"https://android.googlesource.com/kernel/common/+/{ack}/{path}"
    blob = json.loads(get(url + "?format=JSON")[5:])["id"]
    data = b64decode(get(url + "?format=TEXT"), validate=True)
    if hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest() != blob:
        raise ValueError(path)
    target = root / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    print(blob, path)


if __name__ == "__main__":
    services = runpy.run_path(str(Path(__file__).with_name("prepare-android-services.py")))
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(fetch, files + list(services["INPUTS"] + services["SHARED_INPUTS"])))
    (root / "adbe-argb-primary.patch").write_bytes(get(
        "https://raw.githubusercontent.com/7877887787787887/ipad5-android/dcd07c1514b9c906756353cdb07f202fe5badfde/android-stage/adbe-argb-primary.patch"))
