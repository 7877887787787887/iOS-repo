"""Produce a private offline derivative of the verified handoff trial."""
import gzip
from pathlib import Path
import runpy
import sys
import tempfile

merge = runpy.run_path(str(Path(__file__).with_name("merge-orchard-trial.py")))
checks, sha, require = (merge[k] for k in ("checks", "sha", "require"))
MANIFEST = "f3c8aca7d9103f186c7e2731ce9d291d51c347132b18aa060b5faa0b71e91b36"


def build(source, verifier, output):
    require(not output.exists() and not output.is_symlink(), "Use a new output directory")
    sums = (source / "SHA256SUMS").read_bytes()
    require(sha(sums) == MANIFEST, "Expected the verified handoff trial")
    artifacts = {}
    for line in sums.decode().splitlines():
        digest, name = line.split("  ")
        artifacts[name] = (source / name).read_bytes()
        require(sha(artifacts[name]) == digest, "Unexpected source " + name)
    helper = verifier.read_bytes()
    require(sha(helper) == checks["VOLATILE_VERIFIER"], "Unexpected ARM64 verifier")
    kernel = artifacts["linux"]
    timer = merge["tools"]["DEV_TIMER"]
    old = artifacts["initrd"]
    _, files, _ = checks["verify_inputs"](kernel, old, timer, sha(old))
    script = files["restore-volatile"].replace(b'    "$bb" sha256sum -c "$templates/$name.sha256"\n', b'')
    script += b'/bin/verify-images --volatile "$templates/data.sha256" "$templates/metadata.sha256"\n'
    require(sha(script) == checks["FAST_RESTORE"], "Unexpected restore script")
    changes = {"restore-volatile": script, "bin/verify-images": helper}
    new = merge["replace"](gzip.decompress(old), changes)
    checks["verify_inputs"](kernel, new, timer, sha(new))
    artifacts["initrd"] = new
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        trial = Path(tmp) / "trial"
        trial.mkdir(mode=0o700)
        for name, contents in artifacts.items():
            (trial / name).write_bytes(contents)
        (trial / "SHA256SUMS").write_text("".join(f"{sha(v)}  {k}\n" for k, v in artifacts.items()))
        trial.rename(output)
    print("Offline initrd SHA256", sha(new))


if __name__ == "__main__":
    build(*(Path(arg) for arg in sys.argv[1:]))
