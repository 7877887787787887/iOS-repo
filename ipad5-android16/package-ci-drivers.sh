#!/usr/bin/env bash
# Stage only drivers built with this kernel. Never mix with local Android images.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
bundle=$(realpath "$1")
(cd "$bundle" && sha256sum --strict -c SHA256SUMS)
release=$(cat "$bundle/kernel-release.txt")
[[ "$release" == 7.3.0-rc1 ]]
grep -Fx CONFIG_ARM64_16K_PAGES=y "$bundle/candidate.config"
grep -Fx CONFIG_BASIC_MODVERSIONS=y "$bundle/candidate.config"
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
tar -xzf "$bundle/modules.tar.gz" -C "$tmp" --no-same-owner
base="$tmp/lib/modules/$release"
mkdir drivers
mkdir drivers/vendor-modules
early="drivers/early/lib/modules/${release}_16k"
path=kernel/drivers/nvme/host
mkdir -p "$early/$path"
cp "$base/$path/"{nvme-core,nvme}.ko "$early/$path/"
printf '%s\n' nvme-core.ko nvme.ko > "$early/modules.load"
grep "^$path/nvme" "$base/modules.dep" > "$early/modules.dep"
grep -Fx "$path/nvme-core.ko:" "$early/modules.dep"
grep -Fx "$path/nvme.ko: $path/nvme-core.ko" "$early/modules.dep"
awk '$NF=="nvme" || $NF=="nvme_core"' "$base/modules.alias" > "$early/modules.alias"
awk '$2=="nvme" || $2=="nvme_core"' "$base/modules.softdep" > "$early/modules.softdep"
while read -r name; do
  [[ "$name" =~ ^[a-zA-Z0-9_-]+\.ko$ ]]
  mapfile -t found < <(find "$base/kernel" -type f -name "$name")
  [[ ${#found[@]} == 1 ]]
  cp "${found[0]}" drivers/vendor-modules/
done < "$here/j72t-vendor-modules.list"
python3 -B - "$here" "$release" <<'PY'
from pathlib import Path
import json, runpy, sys
imports = runpy.run_path(str(Path(sys.argv[1]) / "kernel/check-module-versions.py"))["imports"]
counts = {}
for path in sorted(Path("drivers").rglob("*.ko")):
    blob = path.read_bytes()
    if b"\0vermagic=" + sys.argv[2].encode() + b" " not in blob:
        raise ValueError(f"Wrong kernel release for {path}")
    counts[str(path)] = len(imports(blob))
if len(counts) != 42:
    raise ValueError("Expected 40 vendor and two early modules")
Path("drivers/import-counts.json").write_text(json.dumps(counts, indent=2))
PY
cp "$bundle/SHA256SUMS" drivers/kernel.sha256
cd drivers
tar -C early -czf j72t-internal-nvme-overlay.tar.gz .
find early vendor-modules -type f -print0 | sort -z | xargs -0 sha256sum > SHA256SUMS
sha256sum *.gz kernel.sha256 import-counts.json >> SHA256SUMS
sha256sum --strict -c SHA256SUMS
