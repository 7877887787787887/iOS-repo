import runpy
import tempfile
from pathlib import Path

m = runpy.run_path(str(Path(__file__).with_name("select-touch-trial.py")))
assert m["ENTRY"] == "dev-j72t-android-02173e7d"
for token, select in (("200", True), ("10", False), ("100", False), ("701", False), ("bad", False)):
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        assert not m["choose"](d, 100)
        (d / "pending").write_text(token)
        result = m["choose"](d, 100)
        assert result == (["--device", "j72t", "--no-kloader", "--entry", m["ENTRY"]] if select else [])
        assert not m["choose"](d, 100)
print("PASS one use, expired, malformed and replayed requests")
