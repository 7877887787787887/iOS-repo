"""Exercise the log verifier independently of the Android guest."""
from pathlib import Path
import runpy
import unittest


check = runpy.run_path(str(Path(__file__).with_name("verify-pvr-pitch-vm.py")))["check"]


def fixture(mode):
    rows = []

    def add(tag, msg, level=4):
        rows.append((10045, 2043, 100 + len(rows), level, tag, msg))

    add("J72AppBuffer", "PASS real RGBA and RGBX hardware buffers uid=10045")
    for w, h, pitch in ((1536, 48, 6144), (1233, 48, 5120), (1536, 2048, 6144)):
        for fmt in (1, 5):
            name = f"format={fmt} width={w} height={h}"
            status = f"image={pitch} result=0 stage=0"
            if mode.startswith("bind"):
                add("J72PvrBind", name + " rollback=0 maps=2 unmaps=2 frees=2 stage=0")
                if mode == "bind_control":
                    add("J72PvrBind", name + " rollback=1 maps=2 unmaps=2 frees=3 stage=24")
                    status = f"image={pitch} result=0 stage=24"
                else:
                    add("J72PvrBind", name + " rollback=1 maps=2 unmaps=1 frees=2 stage=0")
            if mode == "control" and w == 1233:
                status = "image=4932 result=-1000072003 stage=13"
            add("J72PvrPitch", f"{name} ahb={pitch} {status}")
    if mode.endswith("control"):
        stage = 113 if mode == "control" else 124
        add("J72AppPvrBridge", f"UNAVAILABLE app ICD mapper lookup stage={stage} uid=10045", 5)
    else:
        add("J72AppPvrBridge", "PASS app ICD mapper lookup valid and wrong-pitch rejected uid=10045")
        add("J72AppPvrImport", "PASS app ICD real AHB import with simulated winsys uid=10045")
    return rows


class PitchVerifier(unittest.TestCase):
    def test_modes_require_their_own_evidence(self):
        modes = ("", "control", "bind", "bind_control")
        for mode in modes:
            rows = fixture(mode)
            for selected in modes:
                options = {selected: True} if selected else {}
                with self.subTest(mode=mode, selected=selected):
                    if mode == selected:
                        self.assertEqual(check(list(reversed(rows)) + rows, **options), rows)
                    else:
                        with self.assertRaises(ValueError):
                            check(rows, **options)

    def test_missing_mixed_or_corrupt_bind_records(self):
        rows = fixture("bind")
        for i in range(len(rows)):
            with self.assertRaises(ValueError):
                check(rows[:i] + rows[i+1:], bind=True)
        for k, value in enumerate((10046, 2044, 101, 5, "J72PvrPitch",
                                   rows[2][-1].replace("frees=2", "frees=3"))):
            changed = list(rows[2])
            changed[k] = value
            with self.subTest(column=k), self.assertRaises(ValueError):
                check(rows[:2] + [tuple(changed)] + rows[3:], bind=True)
        with self.assertRaises(ValueError):
            check(rows, bind=True, bind_control=True)


if __name__ == "__main__":
    unittest.main()
