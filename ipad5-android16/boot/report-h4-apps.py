"""Compare complete H4 Settings and Files trials, retaining slow and incomplete timings."""
import json
import math
from pathlib import Path
import re
import runpy
from statistics import median
import sys

suite = runpy.run_path(str(Path(__file__).with_name("report-h4-series.py")))
stock = "PASS packaged graphics, policy and property digests"
converted = "PASS H4 conversion driver, companion graphics, policy and property digests"
packaged = "VM only: packaged graphics, virtual touch and launcher overlays, no Bluetooth HCI"
conversion = ("VM only: testing the CPU driver with two-queue support",
              "VM only: verified per-instance queues and JIT level 1",
              "VM only: cross-queue semaphore fix",
              "VM only: full image RGBA/BGRA conversion enabled",
              "VM only: H4 conversion experiment with packaged policy and composer")
required = [s for s in suite["must"] if s != stock and not s.startswith("VM only: packaged graphics,")]
required += ["VM display pacing check required", "VM Settings ART confirmation required",
             "VM Files round trip required", "VM Settings round trip required",
             "VM primary plane preview enabled", "VM native signal scan finished",
             "PASS kernel, bound initrd, loop mount policy and volatile data/metadata templates",
             "PASS system.img 1409286144 bytes, clean header and matching bound digest",
             "PASS vendor.img 134217728 bytes, clean header and matching bound digest",
             "PASS VM-only vendor.img 134217728 bytes, clean header and matching bound digest"]


def profile(lines):
    labels = {"VM only: LLVM fast machine code generation": "fast-codegen",
              "VM only: LLVM fast geometry and small single-sample targets": "small",
              "VM only: LLVM fast vertex and setup code generation": "geometry",
              "VM only: two raster clusters": "two-clusters",
              "VM SF workers 1 required": "sf-workers-1",
              "VM SF workers 2 required": "sf-workers-2"}
    found = [labels[line] for line in lines if line in labels]
    if "VM diagnostic SwiftShader timings enabled" in lines:
        raise ValueError("Driver instrumentation cannot be used for timing comparisons")
    if "VM only: normal nice level requested for SF software workers" in lines:
        raise ValueError("Different scheduling policy")
    evidence = lines.count(stock), lines.count(packaged), lines.count(converted)
    art = [s for s in lines if s.startswith("VM extra ART ")]
    staged = ("VM only: seven precompiled apps with unchanged VDEX",
              "PASS VM-only system.img 1409286144 bytes, clean header and matching bound digest")
    server = [s for s in lines if s.startswith("VM system server image ")]
    sf = [s for s in lines if s.startswith("VM SF tracing ")]
    off = "VM only: SurfaceFlinger transaction tracing disabled in system.img"
    variants = {"VM only: Launcher3 software white shadow with matched ART": "launcher-shadow",
                "VM only: Launcher3 tablet Canvas with matched ART": "tablet-canvas",
                "VM only: Launcher3 tablet software shadows with matched ART": "tablet-cpu-icons",
                "VM only: Launcher3 tablet style with matched ART": "tablet-style"}
    shadow = [s for s in lines if s.startswith("VM only: Launcher3 ")]
    modes = [m for m in ("control", "codegen", "spans", "geometry", "shortspin")
             if any(line.startswith("VM SystemUI " + m + " ") for line in lines)]
    if len(modes) > 1:
        raise ValueError("Mixed SystemUI experiment evidence")
    mode = modes[0] if modes else "codegen"
    ui, verified = f"VM SystemUI {mode} required", f"VM SystemUI {mode} verified"
    if modes and ui not in lines and verified not in lines:
        raise ValueError("Unknown SystemUI driver evidence")
    if ui in lines or verified in lines:
        if (lines.count(ui) == lines.count(verified) == 1 and lines.index(ui) < lines.index(verified)
                and len(shadow) == 1 and variants.get(shadow[0]) == "tablet-canvas"
                and evidence == (0, 0, 1) and not found and not art and not sf and not server
                and off not in lines and staged[0] not in lines and lines.count(staged[1]) == 1
                and lines.count("VM H4 window pixels and queues verified") == 1
                and all(lines.count(s) == 1 for s in conversion)):
            return "tablet-canvas"
        raise ValueError("Inconsistent SystemUI driver evidence")
    pairing = "VM only: verified tablet style geometry pairing"
    if pairing in lines:
        if (lines.count(pairing) == 1 and len(shadow) == 1 and variants.get(shadow[0]) == "tablet-style"
                and evidence == (0, 0, 1) and found == ["geometry"] and not art and not sf and not server
                and off not in lines and staged[0] not in lines and lines.count(staged[1]) == 1
                and all(lines.count(s) == 1 for s in conversion)):
            return "tablet-geometry"
        raise ValueError("Inconsistent tablet driver evidence")
    if shadow:
        if (len(shadow) == 1 and shadow[0] in variants
                and evidence == (1, 1, 0) and not found and not art and not sf and not server
                and off not in lines and staged[0] not in lines and lines.count(staged[1]) == 1
                and not any(s in lines for s in conversion)):
            return variants[shadow[0]]
        raise ValueError("Inconsistent launcher experiment evidence")
    if server:
        if (evidence == (1, 1, 0) and not found and not art and not sf and off not in lines
                and staged[0] not in lines and not any(s in lines for s in conversion)):
            if server == ["VM system server image speed"] and lines.count(staged[1]) == 1:
                return "system-server-speed"
            if server == ["VM system server image speed-profile"] and staged[1] not in lines:
                return "system-server-control"
        raise ValueError("Inconsistent system server comparison evidence")
    if sf or off in lines:
        if (evidence == (1, 1, 0) and not found and not art and staged[0] not in lines
                and not any(s in lines for s in conversion)):
            if sf == ["VM SF tracing enabled required"] and off not in lines and staged[1] not in lines:
                return "sf-control"
            if (sf == ["VM SF tracing disabled required"] and lines.count(off) == 1
                    and lines.count(staged[1]) == 1):
                return "sf-tracing-off"
        raise ValueError("Inconsistent compositor experiment evidence")
    if art or any(s in lines for s in staged):
        if evidence == (1, 1, 0) and not found and not any(s in lines for s in conversion):
            if art == ["VM extra ART verify required"] and not any(s in lines for s in staged):
                return "verify-control"
            if art == ["VM extra ART speed required"] and all(lines.count(s) == 1 for s in staged):
                return "precompiled"
        raise ValueError("Inconsistent app compilation evidence")
    if evidence == (1, 1, 0) and not found and not any(s in lines for s in conversion):
        return "packaged"
    if evidence == (0, 0, 1) and len(found) <= 1 and all(lines.count(s) == 1 for s in conversion):
        return found[0] if found else "swizzle"
    raise ValueError("Inconsistent driver evidence")


action = suite["vm"]["action"]


def startup(text):
    """Return host observation times and Android's independent activity duration."""
    def milestone(name):
        stamp, = re.findall(r"^(\d+\.\d+)s observed " + re.escape(name) + r"(?: via logd)?$", text, re.M)
        return float(stamp)
    boot, activity, home = map(milestone, ("boot completed", "Launcher3 activity displayed", "AR24 launcher frame"))
    elapsed, = re.findall(r"^Android activity time Launcher3 (\d+) ms$", text, re.M)
    if not (0 < boot <= activity <= home and math.isfinite(home) and 0 < int(elapsed) <= activity * 1000):
        raise ValueError("Inconsistent timing result")
    return boot, activity, home, int(elapsed)


def read(text, *, phases=None, shortcuts=False):
    lines = text.splitlines()
    if any(lines.count(s) != 1 for s in required):
        raise ValueError("Missing or duplicated H4 test evidence")
    if (lines.count("VM direct shortcuts required") != int(shortcuts)
            or lines.count("VM direct shortcuts verified") != int(shortcuts)
            or sum(s.startswith("VM shortcut ") for s in lines) != (8 if shortcuts else 0)):
        raise ValueError("Unexpected Home shortcut profile")
    if any(s in lines for s in ("VM KVM worker cores verified 2 and 3",
                                "VM diagnostic Looper trace required", "VM diagnostic CPU trace requested")):
        raise ValueError("Different timing profile")
    report, status = suite["vm"]["evaluate"](text)
    if status not in (0, 1) or report != lines[-1] or "All milestones observed by " not in report:
        raise ValueError("Incomplete launch or exit checks")
    guest, = [s for s in lines if s.startswith("Private guest: ")]
    boot, activity, home, elapsed = startup(text)
    service = suite["vm"]["service_timing"](text)
    focus = service["input_focus_s"] if service else None
    if int(max(home, focus or 0) >= 30) != status:
        raise ValueError("Inconsistent timing result")
    expected = {}
    swipe = (184, 392, 115)
    key = (302, 498, None)
    expected["drawer"] = ("touch", swipe, 3)
    expected["return"] = ("touch", key, 3)
    for channel, menu, app, back, tap, seconds in (
            ("app", "apps", "settings", "leave", (118, 168, None), 9),
            ("Files", "filemenu", "files", "fileexit", (266, 89, None), 8)):
        for suffix in ("", "2"):
            expected[menu + suffix] = (channel, swipe, 3)
            expected[app + suffix] = (channel, tap, seconds)
            expected[back + suffix] = (channel, key, 4)
    samples = [line for line in lines if re.match(r"VM (?:touch|app|Files) \w+ \{", line)]
    row = {name: action(line, name, spec) for (name, spec), line in zip(expected.items(), samples, strict=True)}
    driver = profile(lines)
    overlay = (lines.count("VM only: verified static startup layout"),
               lines.count("VM fallback confirmation required"),
               len(re.findall(r"^\d+\.\d+s observed fallback overlay enabled$", text, re.M)))
    if any(overlay):
        if overlay != (1, 1, 1) or driver not in ("tablet-style", "tablet-canvas"):
            raise ValueError("Inconsistent static startup layout evidence")
        driver = "tablet-canvas-static" if driver == "tablet-canvas" else "tablet-static"
    app_markers = [s for s in lines if s.startswith("VM only: software Canvas apps")]
    if app_markers:
        if driver != "tablet-canvas-static" or app_markers != ["VM only: software Canvas apps Settings and DocumentsUI"]:
            raise ValueError("Inconsistent app Canvas evidence")
        driver = "tablet-canvas-apps"
    if "VM classic Z2 touch required" in lines:
        driver += "-z2"
    if "VM only: Z2 Gen2 packet checks enabled" in lines:
        driver += "-gen2"
    if "VM pinch header required" in lines:
        driver += "-pinch"
    if "VM animator setting check required" in lines:
        verified, = re.findall(r"^(\d+\.\d+)s observed animator duration scale verified zero$", text, re.M)
        if not boot <= float(verified) <= home:
            raise ValueError("Animator change outside startup")
        if "VM window and transition readback required" in lines:
            check, = re.findall(r"^(\d+\.\d+)s observed animator window and transition verified zero$", text, re.M)
            if not boot <= float(check) <= home:
                raise ValueError("Window and transition check outside startup")
        driver += "-animator-zero"
    regions = lines.count("VM reduced motion Home field, row and dock required")
    if regions:
        if regions != 1 or not app_markers or not driver.endswith("-animator-zero"):
            raise ValueError("Inconsistent Home timing regions")
        driver += "-regions"
    if shortcuts:
        driver += "-shortcuts"
        for line in lines:
            if line.startswith("VM shortcut "):
                _, _, name, payload = line.split(" ", 3)
                row[name] = json.loads(payload)["match_ms"]
    if phases is not None:
        phases.setdefault(driver, []).append((boot, home - boot, home - activity, elapsed / 1000))
    return guest, driver, home, row


def drawer_time(text, home, row):
    """Boot to first matched app drawer. Older logs have only gesture-relative times."""
    actions = [json.loads(line.split(" ", 3)[3]) for line in text.splitlines()
               if re.match(r"VM (?:touch|app|Files|shortcut) \w+ \{", line)]
    if not any("input_since_boot_ms" in action for action in actions):
        return None
    earliest = home * 1000
    for action in actions:
        start = action.get("input_since_boot_ms")
        if (type(start) not in (int, float) or not math.isfinite(start)
                or start + 0.6 < earliest):
            raise ValueError("Missing or overlapping VM gesture clock")
        earliest = start + action["duration_s"] * 1000
    if row["drawer"] is None:
        return None
    return (actions[0]["input_since_boot_ms"] + row["drawer"]) / 1000


def clock_evidence(text):
    marks = [line for line in text.splitlines() if line.startswith("VM DeskClock")]
    taps = [json.loads(line.split(" ", 3)[3]) for line in text.splitlines()
            if line.startswith("VM shortcut tapClock {")]
    if not marks and not any("clock_updates" in t or "clock_dark_grids" in t for t in taps):
        return None
    if marks != ["VM DeskClock main activity software Canvas verified"] or len(taps) != 1:
        raise ValueError("Incomplete DeskClock Canvas evidence")
    tap = taps[0]
    updates, dark = tap.get("clock_updates"), tap.get("clock_dark_grids")
    if (type(updates) is not int or updates < max(1, tap["frames"])
            or type(dark) is not int or dark != 0 or tap.get("match_ms") is None):
        raise ValueError("Missing or dark Clock grids")
    return dict(renderer="software Canvas", updates=updates, dark_grids=dark)


def tap_evidence(lines):
    if any(line.startswith(("VM silent PCM original", "VM silent PCM bounded")) for line in lines):
        # The combined probe decodes only after successful AudioTrack playback.
        suite["vm"]["silent_pcm"]("\n".join(lines))
        return None
    inputs = [line for line in lines if line.startswith(("VM tap ", "VM offline Codec2 ", "VM bound Codec2 "))]
    seen = [line for line in lines if "observed tap " in line]
    if not inputs and not seen:
        return None
    mode = "stock"
    if len(inputs) == 3:
        mode = "packaged"
        spec = runpy.run_path(str(Path(__file__).with_name("h4-tablet-codec.py")))
        if inputs[:2] != ["VM bound Codec2 initrd verified " + spec["INITRD"],
                          "VM bound Codec2 vendor verified " + spec["PAIR"]["vendor.img"]]:
            raise ValueError("Wrong packaged Codec2 evidence")
        inputs = inputs[2:]
    elif len(inputs) == 2:
        mode = "aidl"
        pin = runpy.run_path(str(Path(__file__).with_name("h4-codec-candidate.py")))["TARGET"]
        if inputs.pop(0) != "VM offline Codec2 candidate verified " + pin:
            raise ValueError("Bad Codec2 candidate")
    if (inputs != [f"VM tap {mode} original audio APEX verified"] or len(seen) != 1
            or not re.fullmatch(r"\d+\.\d+s observed tap decoded", seen[0])
            or any(line.startswith(("VM silent PCM", "VM tablet PCM", "VM selected AIDL"))
                   for line in lines)):
        raise ValueError("Missing or mixed tap decode evidence")
    boot, = [x for x in lines if re.fullmatch(r"\d+\.\d+s observed boot completed", x)]
    elapsed = float(seen[0].split("s ")[0]) - float(boot.split("s ")[0])
    if not (lines.index(inputs[0]) < lines.index(boot) < lines.index(seen[0])
            and 35 <= elapsed < 180):
        raise ValueError("Invalid tap timing")
    return {"selector": mode, "decoded_effect": "Effect_Tick.ogg", "playback_tested": False}


def vm_options(text):
    lines = text.splitlines()
    result = {}
    scan = "VM native log marker search "
    marks = [row for row in lines if row.startswith(scan)]
    if marks:
        if marks != [scan + suffix for suffix in ("required", "enabled", "exit scan")]:
            raise ValueError("Incomplete native marker search evidence")
        result["native_marker_search"] = True
    if any(line.startswith("VM H4 bound tablet ") for line in lines):
        order = ["VM H4 bound tablet required",
                 "PASS system.img 1409286144 bytes, clean header and matching bound digest",
                 "PASS VM-only system.img 1409286144 bytes, clean header and matching bound digest",
                 "VM H4 bound tablet unchanged system verified",
                 "VM only: software Canvas apps Settings and DocumentsUI",
                 "VM DeskClock main activity software Canvas verified",
                 "VM software press feedback verified",
                 "VM only: Launcher3 tablet Canvas with matched ART"]
        if ([line for line in lines if line in order or line.startswith("VM H4 bound tablet ")] != order
                or [line for line in lines if line.startswith("VM SystemUI ")]
                != ["VM SystemUI startup record rechecked after navigation"]
                or lines.count(stock) != 1 or lines.count(packaged) != 1):
            raise ValueError("Missing or mixed bound tablet evidence")
        result["bound_tablet_system"] = True
    tap = tap_evidence(lines)
    if tap:
        if "bound_tablet_system" not in result:
            raise ValueError("Tap requires the unchanged tablet system")
        result["original_audio_apex"] = tap
    for label, key, choices in (("HWC prediction", "hwc_predict", "[01]"),
                                ("SF transaction trace", "tour_trace", "[01]"),
                                ("SF phase ms", "sf_phase_ms", "[16]")):
        evidence = [s for s in lines if label in s]
        if not evidence:
            continue
        homes = [s for s in lines if "observed AR24 launcher frame" in s]
        if (len(evidence) != 2 or len(homes) != 1 or "bound_tablet_system" not in result
                or not re.fullmatch(r"VM " + label + " requested " + choices, evidence[0])
                or not re.fullmatch(r"\d+\.\d+s observed " + label + " " + evidence[0][-1], evidence[1])
                or lines.index(evidence[1]) >= lines.index(homes[0])):
            raise ValueError("Invalid " + label + " evidence")
        result[key] = int(evidence[0][-1])
    cache = [s for s in lines if s.startswith("VM SurfaceFlinger layer cache requested")]
    proof = [s for s in lines if "SF layer cache" in s]
    if cache or proof:
        if len(cache) != 1 or len(proof) != 1 or "bound_tablet_system" not in result:
            raise ValueError("Incomplete layer cache test")
        homes = [s for s in lines if "observed AR24 launcher frame" in s]
        value = cache[0].split()[-1]
        if (value not in ("true", "false") or cache[0] != "VM SurfaceFlinger layer cache requested " + value
                or not re.fullmatch(r"\d+\.\d+s observed SF layer cache " + value, proof[0])
                or len(homes) != 1 or not lines.index(cache[0]) < lines.index(proof[0]) < lines.index(homes[0])
                or "VM SurfaceFlinger overlap required" in lines):
            raise ValueError("Mismatched SurfaceFlinger layer cache mode")
        result["sf_layer_cache"] = value == "true"
    requested = "VM SurfaceFlinger overlap required"
    observed = [line for line in lines if "SF GL backpressure" in line]
    if requested in lines or observed:
        if ("bound_tablet_system" not in result or lines.count(requested) != 1
                or len(observed) != 1 or not re.fullmatch(
                    r"\d+\.\d+s observed SF GL backpressure disabled", observed[0])
                or lines.count("VM tablet PCM without camera replacement required") != 1
                or not lines.index(requested) < lines.index(observed[0])
                < lines.index("VM SystemUI startup record rechecked after navigation")):
            raise ValueError("Missing or inconsistent SurfaceFlinger overlap proof")
        result["sf_gl_backpressure"] = False
    for label, field in (("VM taskbar show delay removed", "immediate_taskbar"),
                         ("VM H4 composer replacement verified", "experimental_composer"),
                         ("VM SystemUI timing diagnostic requested", "systemui_diagnostic"),
                         ("VM SystemUI geometry verified", "systemui_geometry_codegen"),
                         ("VM SystemUI codegen verified", "systemui_fast_codegen"),
                         ("VM SystemUI shortspin verified", "systemui_short_spin"),
                         ("VM SystemUI control verified", "systemui_driver_control"),
                         ("VM software press feedback verified", "software_press_feedback"),
                         ("VM init kernel logging requested", "init_kernel_logging_requested")):
        if label in lines:
            if lines.count(label) != 1:
                raise ValueError("Duplicate VM option")
            result[field] = True
    payloads = [line for line in lines if line.startswith("VM SystemUI driver calls ")]
    if payloads or "VM SystemUI spans required" in lines or "VM SystemUI spans verified" in lines:
        if (len(payloads) != 1 or lines.count("VM SystemUI spans required") != 1
                or lines.count("VM SystemUI spans verified") != 1
                or not lines.index("VM SystemUI spans required") < lines.index(payloads[0])
                < lines.index("VM SystemUI spans verified")
                or any(k.startswith("systemui_") for k in result)):
            raise ValueError("Missing or mixed SystemUI timing evidence")
        gpu = runpy.run_path(str(Path(__file__).with_name("audit-h4-ui-driver.py")))
        result["systemui_driver_calls"] = gpu["validate"](json.loads(payloads[0].split(" ", 4)[4]))
    if lines.count("VM expanded init log verified") != int("init_kernel_logging_requested" in result):
        raise ValueError("Missing or duplicate expanded log proof")
    prefix = "VM graphics service domains "
    proof = "VM graphics domains matched init properties and logd"
    records = [s for s in lines if s.startswith(prefix)]
    expanded = ("init_kernel_logging_requested" in result and
                any(s.startswith("Verified H4 digest ") for s in lines))
    pending = [line for line in lines if line.startswith("VM graphics property pending ")]
    tree = [line for line in lines if line.startswith("VM SurfaceFlinger property tree ")]
    if expanded or records or proof in lines or pending or tree:
        if not expanded or len(records) != 1 or lines.count(proof) != 1:
            raise ValueError("Incomplete live graphics checks")
        match = re.fullmatch(r"\{'vendor\.graphics\.allocator': ([1-9]\d{0,6}), "
                             r"'vendor\.hwcomposer-3': ([1-9]\d{0,6}), "
                             r"'surfaceflinger': ([1-9]\d{0,6})\}", records[0][len(prefix):])
        stages = ["VM expanded init log verified", records[0],
                  "VM SystemUI startup record rechecked after navigation", proof]
        if tree:
            if len(tree) != 2:
                raise ValueError("Missing or repeated SurfaceFlinger tree checkpoint")
            before, after = tree
            match_offset = re.fullmatch(r"VM SurfaceFlinger property tree before sleep (\d{1,5})", before)
            if not match_offset:
                raise ValueError("Invalid SurfaceFlinger tree checkpoint")
            offset = int(match_offset[1])
            if (offset % 4 or not 240 <= offset <= 16384 - 120
                    or after != f"VM SurfaceFlinger property tree after navigation {offset}"):
                raise ValueError("Inconsistent SurfaceFlinger property locations")
            stages.insert(2, before)
            stages.insert(-1, after)
            result["surfaceflinger_property_offset"] = offset
        if pending:
            retry, = pending
            detail = re.fullmatch(
                r"VM graphics property pending No complete b'((?:init\.svc\.|init\.svc_debug_pid\.|ro\.boottime\.)"
                r"(?:vendor\.graphics\.allocator|vendor\.hwcomposer-3|surfaceflinger))\\x00' value, "
                r"names=(\d+), aligned=(\d+), crossing_16k=(\d+)", retry)
            if tree and retry == "VM graphics property pending No complete SurfaceFlinger property tree":
                result["graphics_property_retry"] = {"key": "surfaceflinger_tree"}
            elif detail and max(int(detail[3]), int(detail[4])) <= int(detail[2]):
                result["graphics_property_retry"] = dict(key=detail[1], names=int(detail[2]),
                                                           aligned=int(detail[3]), crossing_16k=int(detail[4]))
            else:
                raise ValueError("Invalid graphics property retry")
            stages.insert(-2 if tree else -1, retry)
        if (not match or len(set(match.groups())) != 3 or max(map(int, match.groups())) >= 4194304
                or any(lines.count(stage) != 1 for stage in stages)
                or sorted(stages, key=lines.index) != stages):
            raise ValueError("Invalid graphics identities or ordering")
        result["graphics_service_pids"] = dict(zip(("allocator", "composer", "surfaceflinger"),
                                                   map(int, match.groups())))
    panels = [s for s in lines if s.endswith(" observed virtual panel dimensions")]
    frames = [s for s in lines if s.startswith("VM panel AR24 composer verified ")]
    if "VM Android compositor audit required" in lines and panels and not tree:
        raise ValueError("Missing independent SurfaceFlinger property checkpoints")
    if panels or frames or tree:
        pid = result.get("graphics_service_pids", {}).get("composer")
        if not pid or len(panels) != 1 or frames != [f"VM panel AR24 composer verified {pid}"]:
            raise ValueError("Panel metadata and composer evidence disagree")
        result["virtual_panel"] = dict(width_mm=148, height_mm=197, hz=60, orientation="normal")
    required = "VM H4 RGB10_A2 windows required"
    verified = "VM H4 window pixels and queues verified"
    if required in lines or verified in lines:
        stages = ["VM HEVC release probe staged", "VM H4 YV12 allocator verified",
                  "VM H4 FP16 client allocator verified", required,
                  "VM HEVC pixels and looper exit verified", verified]
        if (any(lines.count(s) != 1 for s in stages)
                or [line for line in lines if line in stages] != stages):
            raise ValueError("Incomplete window test evidence")
        result["egl_windows"] = dict(renderer="SwiftShader", formats=["RGBA8", "RGB10_A2", "FP16"],
                                     size=[64, 32], pixels_read=6, frames_queued=3)
    if ({"systemui_geometry_codegen", "systemui_short_spin"} & result.keys()
            and sum(k.startswith("systemui_") for k in result) > 1):
        raise ValueError("Mixed SystemUI experiment evidence")
    if "experimental_composer" in result:
        chain = ["VM H4 format service verified", "VM H4 composer replacement verified",
                 "VM H4 YV12 allocator verified"]
        if ("egl_windows" not in result or [line for line in lines if line in chain] != chain
                or any(key.startswith("systemui_") for key in result)):
            raise ValueError("Inconsistent composer trial")
    event_chain = ["VM BootReceiver bounded lookup staged", "VM BootReceiver observer staged",
                   "VM BootReceiver event activation verified", "VM BootReceiver bounded lookup verified"]
    trace = [line for line in lines if line.startswith("VM BootReceiver ")]
    denial = "VM control observed original tracefs directory denial"
    if denial in lines:
        if (trace != event_chain[1:3] or lines.count(denial) != 1
                or not lines.index(event_chain[1]) < lines.index(denial) < lines.index(event_chain[2])):
            raise ValueError("Contradictory BootReceiver control")
        result["bootreceiver_control_denial"] = True
    if trace:
        if (not result.get("init_kernel_logging_requested") or not result.get("immediate_taskbar")
                or trace not in (event_chain, event_chain[1:3])):
            raise ValueError("Incomplete BootReceiver test")
        result["bootreceiver_event"] = "lookup" if trace == event_chain else "control"
    if "immediate_taskbar" in result:
        if ("experimental_composer" not in result or "software_press_feedback" not in result
                or "home_commit_after_restore_us" not in (suite["vm"]["display_cycle"](text) or {})):
            raise ValueError("Incomplete taskbar experiment")
    prefix = "VM BatteryService samples "
    samples = [line[len(prefix):] for line in lines if line.startswith(prefix)]
    if samples:
        if len(samples) != 1 or not suite["vm"]["synthetic_power"](text):
            raise ValueError("Unpaired battery evidence")
        data = json.loads(samples[0])
        if not isinstance(data, dict) or set(data) != {"copy", "primary", "uptime_s"}:
            raise ValueError("Bad battery fields")
        counts = data["copy"], data["primary"]
        times = data["uptime_s"]
        if (any(type(n) is not int for n in counts) or sorted(counts) not in ([3, 4], [4, 4])
                or not isinstance(times, list) or len(times) != 4
                or any(type(t) not in (float, int) or not low <= t < low + 5
                       for t, low in zip(times, (34, 60, 90, 120)))):
            raise ValueError("Incomplete or late power evidence")
        result["battery_samples"] = data
    return result


def body_timing(data):
    """Measure primary updates through first match. Gaps use the guest clock."""
    trace = data["body_commits"]
    rows = trace["rows"]
    seq = trace["baseline"]
    if (not rows or type(seq) is not int or not 0 < seq < 2**32 or seq & 1
            or rows[0][0] != data["first_commit_ms"] or rows[-1][0] != data["match_ms"]):
        raise ValueError("Inconsistent primary trace endpoints")
    previous_host, previous_ns = -1, 0
    skipped = changed = 0
    body_updates = []
    gaps = []
    for host, ns, number, body in rows:
        if (type(host) not in (int, float) or not previous_host < host <= data["match_ms"]
                or type(ns) is not int or ns <= previous_ns or type(body) is not bool
                or type(number) is not int or not 0 < number < 2**32 or number & 1):
            raise ValueError("Invalid primary commit")
        delta = (number - seq) % 2**32
        if not 0 < delta < 2**31:
            raise ValueError("Repeated or reversed primary sequence")
        skipped += delta // 2 - 1
        changed += body
        if body:
            body_updates.append(ns)
        if previous_ns:
            gaps.append(ns - previous_ns)
        previous_host, previous_ns, seq = host, ns, number
    if not body_updates:
        raise ValueError("No sampled body changes through destination")
    body_gaps = [b-a for a,b in zip(body_updates, body_updates[1:])]
    # A missed observation makes exact per-commit gaps unavailable.
    return dict(observed=len(rows), changed=changed, unobserved=skipped,
                target_ms=data["match_ms"],
                longest_gap_ms=round(max(gaps)/1e6, 2) if gaps and not skipped else None,
                longest_body_gap_ms=round(max(body_gaps)/1e6, 2) if body_gaps and not skipped else None,
                commits_per_second=round(len(gaps)*1e9/sum(gaps), 2) if gaps and not skipped else None)


def response_times(rows, *, intervals=False):
    """Separate input-to-frame, visible changes and destination matches."""
    groups = {"swipe": [], "home": [], "drawer_app": [], "shortcut": []}
    for name, data in rows:
        if data["swipe_to"] is not None:
            group = "swipe"
        elif (data["x"], data["y"]) == (302, 498):
            group = "home"
        elif name.startswith("tap"):
            group = "shortcut"
        else:
            group = "drawer_app"
        commit, content, major, target, nav = (
            data.get(k) for k in ("first_commit_ms", "first_ms", "major_ms", "match_ms", "nav_ms"))
        times = [commit, content, major, target] + ([] if nav is None else [nav])
        if (any(type(v) not in (int, float) or not 0 <= v <= data["duration_s"] * 1000 + 5 for v in times)
                or not commit <= content <= major <= target or (nav is not None and nav < commit)):
            raise ValueError("Inconsistent preview timing for " + name)
        # Pair thresholds within the same input before taking medians.
        # Host observation times include guest processing and sampling.
        if intervals:
            groups[group].append((commit, content - commit, major - content,
                                  target - major, target - content))
        else:
            groups[group].append((commit, content, major, target, nav))
    if [len(group) for group in groups.values()] != [5, 9, 4, 4]:
        raise ValueError("Incomplete tablet gesture groups")
    result = {}
    for name, group in groups.items():
        # A commit alone can contain the previous picture. Navigation and
        # body probes sample disjoint pixel regions. Do not merge the two.
        keys = (("input_to_commit", "commit_to_content", "content_to_major",
                 "major_to_target", "content_to_target") if intervals else
                ("commit", "content", "major", "target", "nav"))
        result[name] = {"count": len(group), **{
            key: None if None in values else round(median(values), 2)
            for key, values in zip(keys, zip(*group))}}
    return result


def z2_timings(samples, responses):
    """Match guest Z2 callbacks to sampled display updates on CLOCK_BOOTTIME."""
    if (not isinstance(samples, list) or len(samples) != 24 or len(responses) != 22
            or len(dict(responses)) != 22):
        raise ValueError("Expected 22 gestures and two wake contacts")
    previous = 0
    events = {}
    for index, row in enumerate(samples, 1):
        if (not isinstance(row, list) or len(row) != 5 or any(type(v) is not int for v in row)
                or row[0] != index or not previous < row[1] <= row[2] < row[3] <= row[4] < 220_000_000_000):
            raise ValueError("Invalid Z2 sample sequence")
        _, down, sent, up, released = row
        previous = released
        if index > 22:
            continue
        name, data = responses[index - 1]
        commits = data["body_commits"]["rows"]
        first, = [c[1] for c in commits if c[0] == data["first_ms"]]
        target = commits[-1][1]
        hold = (up - down) / 1e6
        if (not sent <= first <= target or target - down > (data["duration_s"] + .01) * 1e9
                or abs(hold - data["hold_ms"]) > 100):
            raise ValueError("Z2 contact outside gesture " + name)
        events[name] = dict(press_us=round((sent - down) / 1000, 3),
                            release_us=round((released - up) / 1000, 3),
                            hold_ms=round(hold, 3),
                            # Swipes may update the body while still held.
                            # Preserve the signed interval from release.
                            released_to_content_ms=round((first - released) / 1e6, 3),
                            released_to_target_ms=round((target - released) / 1e6, 3),
                            content_to_target_ms=round((target - first) / 1e6, 3),
                            sent_to_content_ms=round((first - sent) / 1e6, 3),
                            sent_to_target_ms=round((target - sent) / 1e6, 3))
        previous = max(previous, target)
    return dict(contacts=len(samples), actions=events,
                medians={k: round(median(e[k] for e in events.values()), 3)
                         for k in next(iter(events.values()))})


def preparation(text, ready):
    fixture = {}
    lines = text.splitlines()
    markers = [s for s in lines if s.startswith(("Verified H4 digest", "H4 prepared input"))]
    if markers:
        match = re.fullmatch(r"Verified H4 digest ([a-f0-9]{64})", markers[0])
        if not match or markers[1:] != ["H4 prepared input checks begin", "H4 prepared input checks end"]:
            raise ValueError("Invalid H4 fixture evidence")
        fixture["prepared_fixture_sha256"] = match[1]
    pair = "H4 archive verification paired with prepared disk"
    paired = pair in lines
    if paired and (not fixture or lines.count(pair) != 1 or lines.count("SHA256SUMS: OK") != 1):
        raise ValueError("Missing paired archive verification")
    rows = [line for line in text.splitlines() if line.startswith("H4 host timing")]
    if not rows and not fixture:
        return {}
    times = []
    names = ("entry", "verify", "verified", "stage", "filesystem", "disk", "launch")
    for name, line in zip(names, rows, strict=True):
        match = re.fullmatch(r"H4 host timing " + name + r" ([0-9]+)\.([0-9]{2})", line)
        if not match:
            raise ValueError("Invalid H4 host timing")
        times.append(int(match[1]) * 100 + int(match[2]))
    if sorted(times) != times or times[-1] == times[0]:
        raise ValueError("Nonmonotonic H4 host timing")
    stages = ("runner", "archive", "preflight", "staging", "filesystem", "configuration")
    if fixture:
        order = [rows[3], *markers, rows[4], rows[5], "VM exit scan required", rows[6]]
        indices = [lines.index(s) for s in order]
        if indices != sorted(indices) or any(" observed " in s for s in lines[indices[2]:indices[3]]):
            raise ValueError("Misplaced H4 fixture checks")
        stages = (*stages[:3], "prepared_verification", "post_verification", "configuration")
        if paired:
            if not (lines.index(pair) < indices[0] < lines.index("SHA256SUMS: OK") < indices[1]):
                raise ValueError("Misplaced archive check")
            stages = ("runner", "dispatch", "preflight", "archive_and_fixture",
                      "post_verification", "configuration")
    parts = {k: (b-a)/100 for k, a, b in zip(stages, times[:-1], times[1:], strict=True)}
    elapsed = (times[-1] - times[0])/100
    total = round(elapsed + ready, 4) if ready is not None else None
    return {**fixture, "host_phases_s": parts, "host_preparation_s": elapsed,
            "runner_to_ready_s": total,
            "runner_margin_ms": round((30 - total) * 1000, 3) if total is not None else None,
            "runner_to_ready_under_30_seconds": total is not None and total < 30}


def initial_home(text, focus, swipe):
    """Split first-Home readiness from evidence saving and input setup."""
    prefix = "VM initial Home samples "
    lines = text.splitlines()
    rows = [line for line in lines if line.startswith(prefix)]
    if not rows:
        return {}
    sample, = rows
    check, = [line for line in lines if line.startswith("VM home check start ms ")]
    match = re.fullmatch(r"VM home check start ms (\d+\.\d) duration ms (\d+\.\d)", check)
    if not match or lines.index(sample) >= lines.index(check):
        raise ValueError("Missing or unordered Home check")
    start, duration = map(float, match.groups())
    data = json.loads(sample[len(prefix):])
    fields = ("status_pending", "launcher_pending", "sequence")
    if (not isinstance(data, dict) or set(data) != {*fields, "elapsed_ms"}
            or any(type(data[k]) is not int or data[k] < 0 for k in fields)
            or not data["status_pending"] + data["launcher_pending"] < data["sequence"] < 2**31
            or type(data["elapsed_ms"]) not in (int, float)
            or not 0 <= data["elapsed_ms"] <= duration + .1
            or not focus * 1000 - .6 <= start <= start + duration <= swipe + .2):
        raise ValueError("Inconsistent initial Home check")
    return {**data, "duration_ms": duration, "focus_to_check_ms": round(start - focus * 1000, 1),
            "check_to_input_ms": round(swipe - start - duration, 1)}


def classic_shortcuts(text):
    _, profile_name, home, actions = read(text, shortcuts=True)
    if profile_name not in ("tablet-canvas-static-z2-gen2-shortcuts",
                            "tablet-canvas-static-z2-gen2-pinch-shortcuts",
                            "tablet-canvas-apps-z2-gen2-shortcuts",
                            "tablet-canvas-apps-z2-gen2-animator-zero-shortcuts",
                            "tablet-canvas-apps-z2-gen2-pinch-shortcuts",
                            "tablet-canvas-apps-z2-gen2-pinch-animator-zero-shortcuts",
                            "tablet-canvas-apps-z2-gen2-animator-zero-regions-shortcuts",
                            "tablet-canvas-apps-z2-gen2-pinch-animator-zero-regions-shortcuts"):
        raise ValueError("Expected an H4 Gen2 app guest with shortcut tests")
    order = [s.split()[2] for s in text.splitlines()
             if re.match(r"VM (?:touch|app|Files|shortcut) \w+ \{", s)]
    if list(actions) != order or len(actions) != 22:
        raise ValueError("Unexpected gesture order")
    opened = drawer_time(text, home, actions)
    if opened is None or any(v is None for v in actions.values()):
        raise ValueError("Missing matched gesture frame or input timestamp")
    service = suite["vm"]["service_timing"](text)
    if service and max(service[k] for k in ("systemui_ready_s", "animation_finished_s", "runtime_running_s")) > home:
        raise ValueError("Startup services unconfirmed at Home")
    intervals = {}
    initial = {}
    if service and service["input_focus_s"] is not None:
        start = next(json.loads(s.split(" ", 3)[3])["input_since_boot_ms"]
                     for s in text.splitlines() if s.startswith("VM touch drawer "))
        if not home <= service["input_focus_s"] <= (start + 0.6) / 1000:
            raise ValueError("Focus outside Home to drawer interval")
        initial = initial_home(text, service["input_focus_s"], start)
        intervals = {
            "home_to_focus_observation": round((service["input_focus_s"] - home) * 1000, 1),
            "focus_observation_to_swipe": round(start - service["input_focus_s"] * 1000, 1),
            "swipe_to_drawer": round(opened * 1000 - start, 1),
        }
    focus = service["input_focus_s"] if service else None
    power = suite["vm"]["synthetic_power"](text)
    lights = suite["vm"]["virtual_backlight"](text)
    cycle = suite["vm"]["display_cycle"](text)
    camera = suite["vm"]["camera_guard"](text)
    pcm = suite["vm"]["silent_pcm"](text)
    wake = suite["vm"]["startup_wake"](text)
    clock = clock_evidence(text)
    media = suite["vm"]["media_profile"](text)
    codec = suite["vm"]["codec_capabilities"](text)
    if media and not clock:
        raise ValueError("Missing Clock on combined media guest")
    # Legacy logs can have Home pixels and successful gestures without a
    # service recheck or verified focus. Keep their timing, never credit a pass.
    ready = max(home, focus, opened) if focus is not None else None
    options = vm_options(text)
    options.update(preparation(text, ready))
    if "VM window and transition readback required" in text.splitlines():
        options["window_and_transition_zero"] = True
    if options.get("bound_tablet_system"):
        responses = [(line.split()[2], json.loads(line.split(" ", 3)[3]))
                     for line in text.splitlines()
                     if re.match(r"VM (?:touch|app|Files|shortcut) \w+ \{", line)]
        options["median_response_ms"] = response_times(responses)
        options["median_intervals_ms"] = response_times(responses, intervals=True)
        if any("body_commits" in data for _, data in responses):
            if len(dict(responses)) != 22 or not all("body_commits" in data for _, data in responses):
                raise ValueError("Partial primary trace set")
            options["primary_through_match"] = {name: body_timing(data) for name, data in responses}
    timed = [s for s in text.splitlines() if s.startswith("VM timed Z2")]
    if timed:
        prefix = "VM timed Z2 samples "
        if (len(timed) != 2 or timed[0] != "VM timed Z2 required" or not timed[1].startswith(prefix)
                or not cycle or "primary_through_match" not in options):
            raise ValueError("Incomplete timed Z2 evidence")
        options["z2_timing"] = z2_timings(json.loads(timed[1][len(prefix):]), responses)
    return {**options,
            **({"initial_home": initial} if initial else {}),
            **({"first_swipe_intervals_ms": intervals} if intervals else {}),
            **({"startup_services": service} if service else {}),
            **({"synthetic_power": power} if power else {}),
            **({"virtual_backlight": lights} if lights else {}),
            **({"display_cycle": cycle} if cycle else {}),
            **({"camera_guard": camera} if camera else {}),
            **({"silent_pcm": pcm} if pcm else {}),
            **({"startup_wake": wake} if wake else {}),
            **({"clock_activity": clock} if clock else {}),
            **({"media_profile": media} if media else {}),
            **({"codec_capabilities": codec} if codec else {}),
            "profile": profile_name, "boot_completed_s": startup(text)[0],
            "home_s": home, "drawer_open_s": round(opened, 4), "actions_ms": actions,
            "startup_evidence_complete": ready is not None,
            "startup_margin_ms": round((30 - ready) * 1000, 3) if ready is not None else None,
            "verified_startup_under_30_seconds": ready is not None and ready < 30,
            "under_30_seconds": max(home, opened, focus or 0) < 30}


def drained_restarts(text):
    """Diagnostic only. Both driver stops and VKMS captures use guest boottime."""
    def records(tag, width):
        line, = [s[len(tag):] for s in text.splitlines() if s.startswith(tag)]
        # Only parse the numeric tuple lists from the observer.
        if not re.fullmatch(r"\[\([0-9, ]+\)(?:, \([0-9, ]+\))*\]", line):
            raise ValueError("Malformed driver evidence")
        rows = json.loads(line.replace("(", "[").replace(")", "]"))
        if any(len(row) != width or any(type(x) is not int for x in row) for row in rows):
            raise ValueError("Invalid driver record")
        return rows

    marks = records("VM PCM DMA samples ", 6)
    counts = records("VM PCM driver records ", 5)
    if len({r[0] for r in marks}) != 1 or any(b[1] <= a[1] for a, b in zip(marks, marks[1:])):
        raise ValueError("Ambiguous DMA timeline")
    traces = []
    for line in text.splitlines():
        if re.match(r"VM (?:touch|app|Files|shortcut) \w+ \{", line):
            data = json.loads(line.split(" ", 3)[3])
            if "body_commits" in data:
                body_timing(data)
                traces.append((line.split()[2], data["body_commits"]["rows"]))
    results = []
    for mark, following in zip(marks, marks[1:]):
        row, = [r for r in counts if r[:2] == mark[:2]]
        pid, start, stop, queued, advanced = row
        if not start < stop <= following[1] or not queued or queued != advanced:
            raise ValueError("Expected a drained stream before restart")
        # The stop is truncated to milliseconds. Attribute only when the
        # entire 1 ms interval fits inside a single sampled gesture.
        spans = [(name, a[1], b[1]) for name, rows in traces for a, b in zip(rows, rows[1:])
                 if a[1] <= stop * 1000000 and (stop + 1) * 1000000 <= b[1]]
        if len(spans) > 1:
            raise ValueError("Overlapping gesture timelines")
        event = dict(pid=pid, stop_ms=stop, gap_ms=following[1] - stop)
        if spans:
            name, before, after = spans[0]
            event.update(action=name, sample_gap_ms=round((after - before) / 1e6, 3))
        results.append(event)
    return results


def pcm_metrics(pcm):
    """Summarize verified stream timing in milliseconds, without merging fixtures."""
    track = pcm["streaming"]
    refill = pcm["refill_timing"]
    # The first marker ends 6032 frames into the 1 s clip. All H4
    # probes run at 48 kHz. This estimates the start on the virtual sink.
    start = (pcm["stereo_markers"][1][3] - 6032) / 48 - pcm["active_before_request_ms"]
    return {
        "active_clip_start_ms": round(start, 3),
        "minimum_refill_lead_ms": round(refill["min_lead_frames"] / 48, 3),
        "maximum_refill_gap_ms": refill["longest_gap_us"] / 1000,
        "last_frame_to_stop_ms": track["stop_ms"] - (track["drained_ms"] - track["age_ms"]),
        "ordered_blocks": track["blocks"],
        "feeding_underruns": track["underruns"],
        "final_counter": track["final"],
        **({"post_stop": pcm["post_stop"]} if "post_stop" in pcm else {}),
    }


def prepared_series(logs):
    """Include every supplied launch and require distinct cold guests."""
    guests, entries, fixtures = set(), set(), set()
    times, setup, playback = [], [], []
    identity = None
    panel = None
    layer_cache = None
    prediction = None
    sf_phase = None
    trace_setting = None
    audited = None
    touch_timing = []
    for text in logs:
        result = classic_shortcuts(text)
        guest, = re.findall(r"^Private guest: (/dev/shm/j72t-staged-[A-Za-z0-9]{8})$", text, re.M)
        entry, = re.findall(r"^H4 host timing entry ([0-9]+\.[0-9]{2})$", text, re.M)
        if guest in guests or entry in entries:
            raise ValueError("Duplicate guest or launch time")
        guests.add(guest)
        entries.add(entry)
        if not (result.get("prepared_fixture_sha256") and result.get("bound_tablet_system")
                and result.get("startup_evidence_complete") and result.get("display_cycle")
                and result.get("silent_pcm", {}).get("active_before_request_ms", 0) >= 2000
                and "archive_and_fixture" in result["host_phases_s"]
                and text.splitlines().count("VM exit scan finished") == 1):
            raise ValueError("Expected a complete prepared tablet trial")
        cycle = result["display_cycle"]
        verified = (isinstance(cycle, dict) and
                    cycle.get("power_event_counts", {}).get("compositor_running") is True)
        if times and audited != verified:
            raise ValueError("Inconsistent compositor audit coverage")
        audited = verified
        if "z2_timing" in result:
            touch_timing.append(result["z2_timing"]["medians"])
        fixtures.add(result["prepared_fixture_sha256"])
        if times and prediction != result.get("hwc_predict"):
            raise ValueError("Inconsistent HWC prediction settings")
        prediction = result.get("hwc_predict")
        if times and sf_phase != result.get("sf_phase_ms"):
            raise ValueError("Inconsistent SF phase settings")
        sf_phase = result.get("sf_phase_ms")
        if times and trace_setting != result.get("tour_trace"):
            raise ValueError("Inconsistent SF transaction trace settings")
        trace_setting = result.get("tour_trace")
        if times and layer_cache != result.get("sf_layer_cache"):
            raise ValueError("Inconsistent SurfaceFlinger cache selection")
        layer_cache = result.get("sf_layer_cache")
        if times and panel != result.get("virtual_panel"):
            raise ValueError("Inconsistent virtual panel evidence")
        panel = result.get("virtual_panel")
        pcm = result["silent_pcm"]
        route = {key: pcm.get(key) for key in ("clocked_apex_sha256", "monopipe_sha256",
                                                 "dma_module", "active_probe_sha256")}
        if "dma" in pcm:
            route["dma_buffer"] = pcm["dma"]["buffer"]
        if times and route != identity:
            raise ValueError("Inconsistent prepared audio components")
        identity = route
        if all(route.values()):
            playback.append(pcm_metrics(pcm))
        setup.append(result["host_preparation_s"])
        times.append(result["runner_to_ready_s"])
    if touch_timing and len(touch_timing) != len(times):
        raise ValueError("Inconsistent classic touch timing coverage")
    if len(times) < 2 or len(fixtures) != 1:
        raise ValueError("Need at least two launches from the same fixture")
    return {"prepared_fixture_sha256": fixtures.pop(), "runner_to_ready_s": times,
            **({"virtual_panel": panel} if panel else {}),
            **({"compositor_audited_each_boot": True} if audited else {}),
            **({"z2_medians_by_boot": touch_timing} if touch_timing else {}),
            **({"hwc_predict": prediction} if prediction is not None else {}),
            **({"sf_phase_ms": sf_phase} if sf_phase is not None else {}),
            **({"tour_trace": trace_setting} if trace_setting is not None else {}),
            **({"sf_layer_cache": layer_cache} if layer_cache is not None else {}),
            **({"audio_components": identity, "playback": playback} if playback else {}),
            "host_preparation_s": setup,
            "minimum_margin_ms": round((30 - max(times)) * 1000, 3),
            "median_s": round(median(times), 5), "slowest_s": max(times),
            "all_runner_to_ready_under_30_seconds": max(times) < 30}


def summarize(paths, *, require_drawer=False):
    phases = {}
    groups = {}
    drawers = {}
    seen = set()
    failed = False
    for path in paths:
        text = path.read_text()
        if any(s in text for s in ("VM H4 bound tablet ", "VM H4 composer replacement verified", "VM SystemUI timing diagnostic requested", "VM SystemUI codegen required",
                                    "VM SystemUI shortspin required", "VM SystemUI control required", "VM SystemUI geometry required",
                                    "VM SystemUI spans required", "VM SystemUI driver calls ")):
            raise ValueError("Use the single-guest report for graphics experiments")
        guest, driver, home, row = read(text, phases=phases)
        opened = drawer_time(text, home, row)
        drawers.setdefault(driver, []).append(opened)
        if require_drawer and (opened is None or opened >= 30):
            reason = "unconfirmed" if opened is None else f"{opened:.4f}s"
            print(driver, "first drawer deadline missed", reason)
            failed = True
        if guest in seen:
            raise ValueError("Duplicate guest")
        seen.add(guest)
        late = [name for name, value in row.items() if value is None]
        failed |= bool(late) or home >= 30
        if late:
            print(driver, "unmeasured within action window", ", ".join(late))
        groups.setdefault(driver, []).append((home, row))
    for driver, entries in groups.items():
        print(f"{driver} n={len(entries)} Home <30s {sum(h < 30 for h, _ in entries)} "
              f"median {median(h for h, _ in entries):.3f}s")
        for label, values in zip(("boot completed", "boot completed to Home", "display log to frame",
                                  "Android Launcher3 duration"), zip(*phases[driver]), strict=True):
            print(f"  {label} median {median(values):.3f}s range {min(values):.3f}..{max(values):.3f}s")
        matches = [t for t in drawers[driver] if t is not None]
        if matches:
            print(f"  first drawer since boot n={len(matches)}/{len(entries)} "
                  f"<30s {sum(t < 30 for t in matches)} median {median(matches):.3f}s")
        # Pair timings within a guest before calculating any median. The
        # first swipe includes setup that isn't Android response time.
        split = [(opened - home - row["drawer"] / 1000, row["drawer"])
                 for opened, (home, row) in zip(drawers[driver], entries, strict=True)
                 if opened is not None]
        if split:
            print(f"  Home to test swipe median {median(gap for gap, _ in split):.3f}s"
                  f" first swipe to drawer median {median(delay for _, delay in split):.1f} ms")
        for keys in (("settings",), ("settings2",), ("files",), ("files2",),
                     ("drawer", "apps", "apps2", "filemenu", "filemenu2"),
                     ("return", "leave", "leave2", "fileexit", "fileexit2")):
            samples = [row[k] for _, row in entries for k in keys]
            valid = [s for s in samples if s is not None]
            stats = f"median {median(valid):.1f} max {max(valid):.1f} ms" if len(valid) == len(samples) else "incomplete"
            print(f"  {keys[0]} {len(valid)}/{len(samples)} {stats}")
    return int(failed)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--drained-restarts"]:
        if len(sys.argv) != 3:
            raise SystemExit("Expected --drained-restarts LOG")
        events = drained_restarts(Path(sys.argv[2]).read_text())
        print(json.dumps({"diagnostic_only": True, "drained_restarts": events}, indent=2))
        sys.exit(0)
    if sys.argv[1:2] == ["--prepared-series"]:
        report = prepared_series(Path(s).read_text() for s in sys.argv[2:])
        print(json.dumps(report, indent=2))
        sys.exit(int(not report["all_runner_to_ready_under_30_seconds"]))
    if sys.argv[1:2] == ["--classic-shortcuts"]:
        if len(sys.argv) != 3:
            raise SystemExit("Expected --classic-shortcuts LOG")
        report = classic_shortcuts(Path(sys.argv[2]).read_text())
        print(json.dumps(report, indent=2))
        sys.exit(int(not report["under_30_seconds"]))
    strict = sys.argv[1:2] == ["--require-drawer"]
    args = sys.argv[2:] if strict else sys.argv[1:]
    if not args:
        raise SystemExit("Expected [--require-drawer] H4 timing logs")
    sys.exit(summarize([Path(s) for s in args], require_drawer=strict))
