"""Exercise the J72t FDT reader on a temporary copy, never on a live device."""
import hashlib
import runpy
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

if len(sys.argv) != 2 or not __debug__:
    raise SystemExit("Run python3 -B test-j72t-fdt.py PUBLISHED_J72T_DTB without optimization")
c = runpy.run_path(str(Path(__file__).with_name("check-ram-boot.py")))
with tempfile.TemporaryDirectory() as tmp:
    copy = Path(tmp) / 'trial.dtb'
    shutil.copyfile(sys.argv[1], copy)
    assert hashlib.sha256(copy.read_bytes()).hexdigest() == c['DEV_DTB']
    original = copy.read_bytes()
    for bad in (original[:12], original[:-64], bytes(4) + original[4:]):
        copy.write_bytes(bad)
        try:
            c["root_nodes"](copy)
        except ValueError as exc:
            assert "Invalid boot FDT" in str(exc)
        else:
            raise AssertionError("Accepted invalid FDT")
    copy.write_bytes(original)
    assert "memory@800000000" in c["root_nodes"](copy)
    print("PASS complete root enumeration and malformed FDT rejection")
    dt = Path(tmp) / 'live'

    def compare():
        props = c['boot_properties'](copy)
        for name, data in props.items():
            target = dt / name
            target.parent.mkdir(exist_ok=True, parents=True)
            target.write_bytes(data)
        return c['memory_banks'](dt, props)

    def reject(message):
        try:
            compare()
        except ValueError as e:
            assert message in str(e), str(e)
            print('PASS rejected', e)
        else:
            raise AssertionError(message)

    def put(node, key, *args):
        subprocess.run(['fdtput', '-t', 'x', copy, '/' + node, key, *args], check=True)

    reject("Empty or overflowing")
    put("memory@800000000", "reg", "8", "0", "0", "20000000")
    put(c['HMB'], "reg", "8", "20000000", "0", "1200000")
    assert compare() == [(0x800000000, 0x820000000)]
    print('PASS simulated runtime ranges on published DTB')
    put(c['PCIE'], 'apple,nvme-hmb', '5e')
    reject('reservation link')
    subprocess.run(['fdtput', '-t', 's', copy, '/' + c['PCIE'], 'status', 'disabled'], check=True)
    reject('Inactive node')
