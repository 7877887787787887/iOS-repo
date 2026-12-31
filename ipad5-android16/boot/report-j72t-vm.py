"""Read one J72t profile run. Report observed wall time including preinit."""
import json
import re
import runpy
from statistics import median
import sys
from pathlib import Path

PROFILE = "VM only: J72t profile, 2 vCPUs, 2048 MiB, 16K guest pages, requested portrait VKMS"
SINGLE = PROFILE.replace("2 vCPUs", "1 vCPU")
INTERACTIVE = "VM only: interactive profile, 2 vCPUs, 2048 MiB, 16K guest pages, 768x1024 VKMS"
REQUIRED = ("Android kernel", "two processors", "portrait modeset", "virtual display",
            "first stage", "SELinux enforcing", "second stage", "SurfaceFlinger",
            "boot completed", "Launcher3 activity displayed")
FAULTS = {"system_server fatal signal", "Bluetooth fatal signal", "native process fatal signal",
          "Zygote termination", "SurfaceFlinger termination", "repeated graphics failures"}


def navigation(lines):
    """Separate sampled commit, button-area change and main content change."""
    taps = {"Home": [], "Back": []}
    for line in lines:
        if not line.startswith(("VM touch return", "VM touch back")):
            continue
        _, _, name, payload = line.split(" ", 3)
        data = json.loads(payload)
        if "first_commit_ms" not in data:
            return []  # Older captures sampled the content area only.
        key = "Home" if name.startswith("return") else "Back"
        if data.get("x") != (302 if key == "Home" else 268) or data.get("y") != 498:
            raise ValueError("Unexpected navigation coordinates")
        values = tuple(data[k] for k in ("first_commit_ms", "nav_ms", "first_ms"))
        commit, nav, first = values
        if (any(type(t) not in (int, float) or not 0 <= t <= 3000
                for t in ((commit, first) if nav is None else values))
                or commit > first or (nav is not None and commit > nav)):
            raise ValueError("Invalid sampled timing")
        taps[key].append(values)
    rows = []
    for key, samples in taps.items():
        if samples:
            times = [f"{median(col):.1f}" if None not in col else "unconfirmed"
                     for col in zip(*samples)]
            rows.append(f"{key} ({len(samples)} taps) median ms, first commit / navigation / content = "
                        + " / ".join(times))
    return rows


def action(line, name, expected):
    prefix, point, duration = expected
    if not line.startswith("VM " + prefix + " " + name + " "):
        raise ValueError("Wrong event order at " + name)
    data = json.loads(line.split(" ", 3)[3])
    hold = 65 if point[2] is None else 150
    if ((data["x"], data["y"], data["swipe_to"]) != point or data["duration_s"] != duration
            or type(data["hold_ms"]) not in (int, float) or not hold <= data["hold_ms"] <= hold + 25
            or type(data["frames"]) != int or data["frames"] <= 0
            or type(data["first_commit_ms"]) not in (float, int)
            or not 0 <= data["first_commit_ms"] <= duration * 1000 + 5):
        raise ValueError("Wrong action at " + name)
    match = data["match_ms"]
    if match is None:
        return None
    if (type(match) not in (float, int) or not 0 < match <= duration * 1000 + 5
            or data["first_commit_ms"] > match):
        raise ValueError("Invalid frame timing at " + name)
    return match


def shortcuts_ok(lines):
    expected = {}
    for name, point in (("Settings", (277, 391)), ("Files", (221, 391)),
                        ("Clock", (57, 44)), ("Search", (249, 44))):
        expected["tap" + name] = ("shortcut", (*point, None), 8)
        expected["home" + name] = ("shortcut", (302, 498, None), 4)
    recorded = [s for s in lines if s.startswith("VM shortcut ")]
    try:
        return (len(recorded) == len(expected) and lines.count("VM direct shortcuts verified") == 1
                and all(action(s, name, spec) is not None for s, (name, spec)
                        in zip(recorded, expected.items(), strict=True)))
    except (TypeError, KeyError, ValueError, IndexError):
        return False


def synthetic_power(log):
    lines = [line for line in log.splitlines() if line.startswith(("VM synthetic power", "VM battery icons"))]
    if not lines:
        return None
    if lines != ["VM synthetic power required", "VM battery icons verified offline charging unplugged",
                 "VM synthetic power verified offline USB AC unplugged"]:
        raise ValueError("Incomplete synthetic power evidence")
    return ["offline", "USB", "AC", "unplugged"]


def virtual_backlight(log):
    lines = [line for line in log.splitlines() if line.startswith("VM virtual backlight")]
    if not lines:
        return None
    if (len(lines) != 2 or lines[0] != "VM virtual backlight required"
            or not synthetic_power(log)):
        raise ValueError("Missing virtual backlight or power evidence")
    match = re.fullmatch(r"VM virtual backlight writer verified ([1-9][0-9]{0,3}) 402 1578 \1", lines[1])
    if not match or int(match[1]) > 1973 or int(match[1]) in (402, 1578):
        raise ValueError("Incorrect backlight levels or restoration")
    return dict(writer="android.hardware.light-service.j72s", maximum=1973,
                initial=int(match[1]), low=402, high=1578, restored=int(match[1]))


def power_observations(log):
    """Replay the blank, restored and final power samples, including older two-sample logs."""
    rows = [s for s in log.splitlines() if s.startswith(("VM early power events", "VM late power events"))]
    audit = [s for s in log.splitlines() if s.startswith("VM Android sleep audit")]
    live = [s for s in log.splitlines() if s.startswith("VM live sleep audit")]
    blank = [s for s in log.splitlines() if s.startswith("VM blank power events")]
    compositor = [s for s in log.splitlines() if s.startswith("VM Android compositor audit")]
    if not rows and not audit and not live and not blank and not compositor:
        return None
    if len(rows) != 2:
        raise ValueError("Incomplete power observations")
    events = set()
    counts = {}
    pattern = r"\(([1-9][0-9]{0,14}), '(off|on)'\)"
    if blank and (len(blank) != 1 or "VM display blank observed" not in log
                  or not log.index("VM display blank observed") < log.index(blank[0])
                  < log.find("VM display brightness restored") < log.index(rows[0])):
        raise ValueError("Misplaced blank power checkpoint")
    samples = [("blank", blank[0])] if blank else []
    for when, row in samples + list(zip(("early", "late"), rows)):
        prefix = "VM " + when + " power events "
        payload = row.removeprefix(prefix)
        if not row.startswith(prefix) or len(payload) > 64:
            raise ValueError("Invalid power observation")
        found = [(int(seq), action) for seq, action in re.findall(pattern, payload)]
        if repr(sorted(set(found))) != payload or any(seq >= 1 << 48 for seq, _ in found):
            raise ValueError("Unexpected power events")
        if when == "blank" and any(action != "off" for _, action in found):
            raise ValueError("Wake event before wake button")
        counts[when] = len(found)
        events.update(found)
    ordered = sorted(events)
    if [kind for _, kind in ordered] != ["off", "on"] or ordered[0][0] >= ordered[1][0]:
        raise ValueError("Inconsistent power events")
    if audit or live or compositor:
        match = re.fullmatch(r"VM Android sleep audit verified ([1-9][0-9]{0,14})", audit[-1]) if audit else None
        if (len(audit) != 2 or audit[0] != "VM Android sleep audit required"
                or not match or not ordered[-1][0] < int(match[1]) < 1 << 48
                or live != ["VM live sleep audit observed " + match[1]]
                or not log.index(audit[0]) < log.index(rows[0]) < log.index(live[0])
                < log.index(rows[1]) < log.index(audit[1]) < log.find("VM display cycle verified ")):
            raise ValueError("Missing, stale or conflicting Android power audit")
        if compositor:
            if (not blank or compositor != ["VM Android compositor audit required",
                    "VM Android compositor audit running " + match[1],
                    "VM Android compositor audit verified " + match[1]]
                    or not log.index(compositor[0]) < log.index(blank[0]) < log.index(live[0])
                    < log.index(compositor[1]) < log.index(rows[1]) < log.index(audit[1])
                    < log.index(compositor[2]) < log.find("VM display cycle verified ")):
                raise ValueError("Missing or conflicting Android compositor audit")
            counts["compositor_running"] = True
        counts["system_log"] = 2
    return counts


def display_cycle(log):
    lines = [line for line in log.splitlines() if line.startswith(("VM display cycle", "VM display blank", "VM display brightness"))]
    frame = [line for line in log.splitlines() if line.startswith("VM wake frame")]
    buttons = [line for line in log.splitlines() if line.startswith("VM wake buttons")]
    observations = power_observations(log)
    if not lines and not frame and not buttons and observations is None:
        return None
    prefix = "VM display cycle verified "
    if (len(lines) != 4 or not virtual_backlight(log)
            or lines[:3] != ["VM display cycle required", "VM display blank observed",
                            "VM display brightness restored"] or not lines[3].startswith(prefix)):
        raise ValueError("Missing or inconsistent display cycle")
    def unique(pairs):
        if len(pairs) != len(dict(pairs)):
            raise ValueError("Duplicate display timing")
        return dict(pairs)
    data = json.loads(lines[3][len(prefix):], object_pairs_hook=unique)
    caps = dict(blank_ms=8100, restore_ms=8100, off_interval_ms=20000, active_ms=20000, suspend_ms=20000,
                home_ms=19000, wakeDrawer_ms=4100, wakeReturn_ms=5100)
    if (not isinstance(data, dict) or data.keys() != caps.keys()
            or any(type(v) not in (int, float) or not 0 < v < caps[k] for k, v in data.items())
            or data["off_interval_ms"] < 2000 or data["home_ms"] < data["restore_ms"]
            or data["active_ms"] < 300 or data["suspend_ms"] < 1000
            or data["active_ms"] + data["suspend_ms"] != data["off_interval_ms"]):
        raise ValueError("Invalid display timings")
    if frame:
        expected = "VM wake frame after restore required"
        match = re.fullmatch(r"VM wake frame after restore us ([1-9][0-9]{3,7})", frame[-1])
        if (len(frame) != 2 or frame[0] != expected or not match or
                not log.index(lines[0]) < log.index(expected) < log.index(lines[1])
                or not log.index(lines[2]) < log.index(frame[1]) < log.index(lines[3])
                or int(match[1]) > 1000 * data["home_ms"] + 1000):
            raise ValueError("Missing or inconsistent post-restore Home frame")
        data["home_commit_after_restore_us"] = int(match[1])
    if buttons:
        proof = re.fullmatch(r"VM wake buttons verified after partial frames (0|[1-9][0-9]{0,2})", buttons[-1])
        if (not frame or len(buttons) != 2 or buttons[0] != "VM wake buttons required" or not proof
                or not log.index(lines[0]) < log.index(buttons[0]) < log.index(frame[0])
                or not log.index(lines[2]) < log.index(buttons[1]) < log.index(frame[1])):
            raise ValueError("Missing or misplaced tablet wake buttons")
        data["partial_button_frames"] = int(proof[1])
    if observations is not None:
        if (not frame or not log.index(frame[1]) < log.index("VM early power events")
                < log.index("VM late power events") < log.index(lines[3])):
            raise ValueError("Power snapshots outside wake cycle")
        data["power_event_counts"] = observations
    return data


def camera_guard(log):
    lines = [line for line in log.splitlines() if line.startswith("VM Camera2")]
    if not lines:
        return None
    if lines != ["VM Camera2 required", "VM Camera2 launcher restored",
                 "VM Camera2 zero devices handled"] or not display_cycle(log):
        raise ValueError("Missing or inconsistent Camera2 evidence")
    return "zero devices handled, launcher restored"


def silent_pcm(log):
    lines = log.splitlines()
    if any(line.startswith(("VM silent PCM original", "VM original audio ", "VM silent PCM bounded",
                            "VM bounded audio ")) for line in lines):
        spec = runpy.run_path(str(Path(__file__).with_name("h4-tablet-codec.py")))
        bounded = any(line.startswith("VM silent PCM bounded") for line in lines)
        name = "bounded" if bounded else "original"
        marker = "VM silent PCM original APEX verified"
        if bounded:
            audio = runpy.run_path(str(Path(__file__).with_name("build-h4-pcm-apex.py")))
            prefix = "VM silent PCM bounded APEX verified "
            reprime = prefix + audio["REPRIME"] in lines
            steady = reprime or prefix + audio["STEADY"] in lines
            submitted = steady or prefix + audio["SUBMITTED"] in lines
            resumed = submitted or prefix + audio["RESUMED"] in lines
            clocked = resumed or prefix + audio["CLOCKED"] in lines
            mode = "RESUMED" if resumed else "CLOCKED" if clocked else "BOUNDED"
            archive = audio["REPRIME" if reprime else "STEADY" if steady else "SUBMITTED" if submitted else mode]
            marker = prefix + archive
        chain = ["VM H4 bound tablet required",
                 "VM bound Codec2 initrd verified " + spec["INITRD"],
                 "VM bound Codec2 vendor verified " + spec["PAIR"]["vendor.img"],
                 marker,
                 "PASS VM-only system.img 1409286144 bytes, clean header and matching bound digest",
                 "VM H4 bound tablet unchanged system verified",
                 "VM tablet PCM without camera replacement required",
                 "VM silent PCM required", "VM silent PCM speaker route verified",
                 "VM SoundPool decoded Effect_Tick.ogg", f"VM {name} audio retained warnings 0",
                 "VM silent PCM playback verified"]
        extra = {}
        prefix = "VM PCM counters verified "
        counters = [row for row in lines if row.startswith("VM PCM counters")]
        if bounded:
            if len(counters) != 1 or not counters[0].startswith(prefix):
                raise ValueError("Missing or duplicate PCM counters")
            data = json.loads(counters[0][len(prefix):])
            if not isinstance(data, dict) or set(data) != {
                    "start_ms", "stop_ms", "request_ms", "complete_ms", "queued", "advanced"}:
                raise ValueError("Invalid PCM counter fields")
            check = runpy.run_path(str(Path(__file__).with_name("check-h4-pcm.py")))
            extra["counters"] = check["interval"](**data)
            streaming = any(row.startswith("VM silent PCM continuous stream") for row in lines)
            dma = [row for row in lines if row.startswith("VM silent PCM DMA")]
            if dma:
                # Historical logs can be replayed with the first measurement
                # module. The stager only accepts the current driver.
                pin = dma[0].removeprefix("VM silent PCM DMA required ")
                if pin not in (check["SYNC_MODULE"], check["TIMING_MODULE"], "90a3fb5b9921c686da9d5f27a0ebfff6148a379af892fe3694208a65aba64f0c",
                               "05824c482999cc2c861d1d20933274d19dc7daeb57895232e3c09b9b5bc62dfa"):
                    raise ValueError("Unrecognized virtual DMA module")
                extra["dma_module"] = pin
            six_burst = "VM silent PCM period count verified 24" in lines
            if six_burst and (not reprime or "VM silent PCM period count verified 20" in lines):
                raise ValueError("Unexpected six-burst configuration")
            reserve = six_burst or "VM silent PCM period count verified 20" in lines
            if submitted:
                if not reserve:
                    raise ValueError("Submission tracking requires reserved DMA")
                extra["submitted_frames"] = True
                extra["output_library_sha256"] = audio["OUTPUT_LIB"]
            if reserve and not resumed:
                raise ValueError("Reserved DMA requires timed resume")
            fine = bool(dma) and (reserve or "VM silent PCM period count verified 16" in lines)
            if clocked:
                if not (fine and streaming):
                    raise ValueError("Clock pacing requires fine DMA stream evidence")
                extra["clocked_writer"] = True
                extra["clocked_apex_sha256"] = archive
            timed = bool(dma) and pin in (check["TIMING_MODULE"], check["SYNC_MODULE"])
            if resumed:
                if not timed:
                    raise ValueError("Resume test requires measured refills")
                if reprime:
                    extra["resume_credit_limit_frames"] = 1024
                else:
                    extra["resume_credit_frames"] = 0 if steady else 4096
                if steady:
                    extra["priming_frames"] = 1024
                    extra["monopipe_sha256"] = audio["REPRIME_MONO" if reprime else "STEADY_MONO"]
            if timed and not clocked:
                raise ValueError("Refill timing requires clocked playback")
            if fine and not timed and pin != "05824c482999cc2c861d1d20933274d19dc7daeb57895232e3c09b9b5bc62dfa":
                raise ValueError("Wrong driver for the fine DMA period")
            multiplier = 6 if six_burst else 5 if reserve else (3 if dma and not fine else 4) if streaming else 2
            chain.insert(4, f"VM silent PCM period multiplier verified {multiplier}")
            chain.insert(-1, counters[0])
            patterned = streaming or any(row.startswith("VM silent PCM stereo markers") for row in lines)
            if patterned or any(row.startswith("VM silent PCM repeated") for row in lines):
                if streaming:
                    chain.insert(5, f"VM silent PCM period count verified {multiplier * (4 if fine else 2)}")
                    probe_tag = "VM silent PCM continuous stream required "
                    active_pins = [check["ACTIVE_PROBE"], check["STANDBY_PROBE"], check["LEGACY_ACTIVE_PROBE"]]
                    matched = [pin for pin in active_pins if probe_tag + pin in lines]
                    if sum(line.startswith(probe_tag) for line in lines) != 1:
                        raise ValueError("Missing or repeated PCM probe identity")
                    active = bool(matched)
                    if reprime and matched != [check["ACTIVE_PROBE"]]:
                        raise ValueError("Restart reserve requires the active probe")
                    if active and not steady:
                        raise ValueError("Unexpected probe for this audio package")
                    probe = matched[0] if active else (
                        "60368418257cb13d418fd3d8dc58391395acca76ef406eed65fcd2d006c65b44")
                    chain.insert(6, probe_tag + probe)
                    if dma:
                        chain.insert(6, "VM silent PCM DMA required " + pin)
                elif patterned:
                    chain.insert(5, "VM silent PCM stereo markers required "
                                 "cb36a36e60d6e33859c997c36f1043fa581cb5d99086fbe7d2ed8017a6379c5b")
                else:
                    chain.insert(5, "VM silent PCM repeated playback required "
                                 "1e2b2a4c30c4274d42ce5934fc870927575946a912645dd928b995e3c2f63e62")
                repeat = "VM PCM repeat verified "
                record, = [row for row in lines if row.startswith(repeat)]
                extra["repeat_counters"] = check["series"](extra["counters"], json.loads(record[len(repeat):]))
                chain.insert(-1, record)
                if patterned:
                    stereo = "VM PCM stereo verified "
                    markers, = [row for row in lines if row.startswith(stereo)]
                    extra["stereo_markers"] = check["stereo"](extra["counters"], extra["repeat_counters"],
                                                              json.loads(markers[len(stereo):]))
                    chain.insert(-1, markers)
                if streaming:
                    prefix = "VM PCM presentation verified "
                    timing, = [row for row in lines if row.startswith(prefix)]
                    extra["presentation"] = check["presentation"](
                        extra["counters"], extra["repeat_counters"], extra["stereo_markers"],
                        json.loads(timing[len(prefix):]))
                    if active:
                        second = extra["repeat_counters"][0]
                        lead = second["request_ms"] - second["start_ms"]
                        if lead < 2000 or second["stop_ms"] < second["complete_ms"]:
                            raise ValueError("Expected an active driver across the one-second clip")
                        # The marker ends 32 frames after the 1/8 point.
                        # Reject stale audio even if a prior stream was open.
                        offset = extra["stereo_markers"][1][3] - 6032
                        if offset < (lead - 2) * 48:
                            raise ValueError("Active clip would predate the request")
                        extra["active_before_request_ms"] = lead
                        extra["active_probe_sha256"] = probe
                    chain.insert(-1, timing)
                    label = "VM PCM stream verified "
                    sample, = [row for row in lines if row.startswith(label)]
                    extra["streaming"] = check["continuity"](
                        extra["repeat_counters"][-1], json.loads(sample[len(label):]))
                    chain.insert(-1, sample)
                    if dma:
                        tag = "VM PCM DMA verified "
                        geometry, = [row for row in lines if row.startswith(tag)]
                        extra["dma"] = check["dma_geometry"](
                            extra["streaming"], json.loads(geometry[len(tag):]), fine=fine, reserve=reserve, six_burst=six_burst)
                        chain.insert(-1, geometry)
                        if timed:
                            tag = "VM PCM refill verified "
                            row, = [line for line in lines if line.startswith(tag)]
                            extra["refill_timing"] = check["refill_timing"](
                                extra["streaming"], extra["dma"], json.loads(row[len(tag):]))
                            if pin == check["SYNC_MODULE"]:
                                tag = "VM PCM post-stop samples "
                                record, = [line for line in lines if line.startswith(tag)]
                                stream = extra["streaming"]
                                details = check["sync_record"](json.loads(record[len(tag):]), stream)
                                counters, = [line for line in lines if line.startswith("VM PCM driver records ")]
                                expected = (details["pid"], stream["start_ms"], stream["stop_ms"],
                                            stream["queued"], stream["advanced"])
                                if counters.count(str(expected)) != 1:
                                    raise ValueError("PCM post-stop PID or counters disagree")
                                extra["post_stop"] = details
                            chain.insert(-1, row)
        prefixes = ("VM silent PCM", "VM bound Codec2", "VM original audio", "VM bounded audio", "VM selected AIDL",
                    "VM PCM counters", "VM PCM repeat verified", "VM PCM stereo verified",
                    "VM PCM presentation verified", "VM PCM stream verified", "VM PCM DMA verified", "VM PCM refill verified",
                    "VM H4 bound tablet ", "VM tablet PCM", "VM SoundPool", "VM Camera2",
                    "VM tap ", "VM offline Codec2", "PASS VM-only system.img")
        if ([line for line in lines if line.startswith(prefixes) or "observed tap " in line] != chain
                or "home_commit_after_restore_us" not in (display_cycle(log) or {})):
            raise ValueError("Missing or conflicting original audio evidence")
        return dict(rate_hz=48000, channels=2, frames=24000, route="virtual speaker",
                    audio_apex=name, decoder="Codec2 software", decoded_effect="Effect_Tick.ogg", **extra)
    tap = [line for line in lines if line.startswith(("VM selected AIDL", "VM SoundPool"))]
    rows = [line for line in lines if line.startswith("VM silent PCM")]
    tablet = any(line.startswith("VM tablet PCM") for line in lines)
    if tablet:
        chain = ["VM H4 bound tablet required", "VM silent PCM paced APEX verified",
                 "PASS VM-only system.img 1409286144 bytes, clean header and matching bound digest",
                 "VM H4 bound tablet unchanged system verified",
                 "VM tablet PCM without camera replacement required",
                 "VM silent PCM required", "VM silent PCM speaker route verified",
                 "VM SoundPool decoded Effect_Tick.ogg", "VM silent PCM playback verified"]
        if ([line for line in lines if line in chain or line.startswith(
                ("VM tablet PCM", "VM H4 bound tablet ", "VM Camera2"))] != chain
                or "home_commit_after_restore_us" not in (display_cycle(log) or {})):
            raise ValueError("Incomplete bound tablet audio or wake evidence")
    if tap and (not rows or tap != ["VM selected AIDL Codec2 software store",
                                    "VM SoundPool decoded Effect_Tick.ogg"]):
        raise ValueError("Missing or inconsistent tap sound observations")
    if not rows:
        return None
    if rows != ["VM silent PCM paced APEX verified", "VM silent PCM required",
                "VM silent PCM speaker route verified",
                "VM silent PCM playback verified"] or (not tablet and not camera_guard(log)):
        raise ValueError("Missing or inconsistent PCM observations")
    pcm = dict(rate_hz=48000, channels=2, frames=24000, route="virtual speaker")
    if tap:
        pcm.update(decoder="Codec2 software", decoded_effect="Effect_Tick.ogg")
    return pcm


def startup_wake(log):
    rows = [line for line in log.splitlines() if line.startswith("VM AudioService")]
    if not rows:
        return None
    if rows != ["VM AudioService partial wake lock and ARM64 services verified",
                "VM AudioService startup wake check passed"] or not silent_pcm(log):
        raise ValueError("Missing or inconsistent startup wake evidence")
    return "CPU-only audio event lock, no invalid display in retained power records"


def media_profile(log):
    rows = [line for line in log.splitlines() if line.startswith("VM MediaCodec")]
    if not rows:
        return None
    if (len(rows) != 3 or rows[0] != "VM MediaCodec audio profile library verified"
            or not re.fullmatch(r"VM MediaCodec HEVC missing picture service (0|[1-9][0-9]*)", rows[1])
            or rows[2] != "VM MediaCodec Vorbis profile check passed" or not startup_wake(log)
            or silent_pcm(log).get("decoded_effect") != "Effect_Tick.ogg"):
        raise ValueError("Missing or inconsistent media profile evidence")
    return {"Vorbis": "configured and decoded", "audio_missing_picture_service": 0,
            "hevc_missing_picture_service": int(rows[1].split()[-1])}


def codec_capabilities(log):
    rows = [line for line in log.splitlines() if line.startswith("VM Codec2 ")]
    video = [line for line in log.splitlines() if line.startswith("VM HEVC ")]
    if not rows and not video:
        return None
    profile = media_profile(log)
    if not profile:
        raise ValueError("Codec decisions require the combined media test")
    if not video and rows == ["VM Codec2 output usage diagnostic enabled"]:
        return {"mode": "trace"}
    prefix = "VM Codec2 Vorbis decisions "
    if (len(rows) != 2 or rows[0] != "VM Codec2 Vorbis capability library verified"
            or not rows[1].startswith(prefix)):
        raise ValueError("Incomplete Vorbis capability evidence")
    values = json.loads(rows[1][len(prefix):])
    if (not isinstance(values, dict) or set(values) != {"resources", "usage"}
            or not all(type(n) is int and n > 0 for n in values.values())
            or rows[1] != prefix + json.dumps(values, sort_keys=True)):
        raise ValueError("Invalid Vorbis capability counters")
    if video:
        pixels = (len(video) == 4 and video[0] == "VM HEVC pixel probe staged"
                  and video[2] == "VM HEVC pixels verified")
        released = (len(video) == 4 and video[0] == "VM HEVC release probe staged"
                    and video[2] == "VM HEVC pixels and looper exit verified")
        if pixels or released:
            video = [video[1], video[3]]
        if (len(video) != 2 or video[0] != "VM HEVC resource and surface policy verified"
                or not re.fullmatch(r"VM HEVC ByteBuffer verified descriptors=[1-9]\d{0,3}", video[1])
                or int(video[1].split("=")[1]) > 4096 or profile["hevc_missing_picture_service"]):
            raise ValueError("Missing or inconsistent video evidence")
        return {"mode": "video", "unadvertised": values,
                **({"hevc_decode": {"frames": 3, "samples": 18432, "timestamps": 3, "eos": True}}
                   if pixels or released else {}),
                **({"hevc_looper_exited": True, "retained_probe_client_errors": 0} if released else {}),
                "hevc_descriptors": int(video[1].split("=")[1]),
                "retained_resource_errors": 0}
    return {"mode": "guard", "unadvertised": values}


class MissingServiceRecord(ValueError):
    """Only report the names and counts of known startup records."""


def service_timing(log):
    media_profile(log)
    codec_capabilities(log)
    startup_wake(log)
    silent_pcm(log)
    camera_guard(log)
    display_cycle(log)
    virtual_backlight(log)
    lines = log.splitlines()
    names = ("Zygote and SurfaceFlinger running", "boot animation finished", "SystemUI services ready")
    requested = lines.count("VM startup services required")
    rechecked = lines.count("VM SystemUI startup record rechecked after navigation")
    values = re.findall(r"^Android SystemUI StartServices (\d+) ms$", log, re.M)
    animations = re.findall(r"^Android bootanim exited normally after (\d{1,4}\.\d{6}) s$", log, re.M)
    stamps = [re.findall(r"^(\d+\.\d+)s observed " + name + "$", log, re.M) for name in names]
    focus = re.findall(r"^(\d+\.\d+)s observed Launcher3 input focus$", log, re.M)
    retention = re.findall(r"^(\d+\.\d+)s observed main and system 16 MiB verified$", log, re.M)
    if synthetic_power(log) and not focus:
        raise ValueError("Synthetic power requires input focus checks")
    if (len(retention) != len(focus) or len(focus) > 1
            or lines.count("VM Launcher3 input focus required") != len(focus)):
        raise ValueError("Missing or duplicated input focus")
    if not requested and not rechecked and not values and not animations and not any(stamps) and not focus:
        return None
    counts = {"startup request": requested, "SystemUI recheck": rechecked,
              "SystemUI duration": len(values), "bootanim normal exit": len(animations),
              **{name: len(row) for name, row in zip(names, stamps, strict=True)}}
    invalid = [f"{name} ({n} records)" for name, n in counts.items() if n != 1]
    if invalid:
        raise MissingServiceRecord("Expected one record each for " + ", ".join(invalid))
    runtime, finished, ui = (float(row[0]) for row in stamps)
    boot, = re.findall(r"^(\d+\.\d+)s observed boot completed$", log, re.M)
    if not (0 < float(boot) <= min(runtime, ui) and finished > 0 and float(animations[0]) > 0
            and int(values[0]) <= ui * 1000):
        raise ValueError("Inconsistent startup service times")
    if focus and not (0 < float(retention[0]) <= float(boot) and float(focus[0]) >= max(runtime, ui, finished)):
        raise ValueError("Startup observations out of order")
    return dict(input_focus_s=float(focus[0]) if focus else None,
                runtime_running_s=runtime, animation_finished_s=finished, systemui_ready_s=ui,
                animation_duration_ms=round(float(animations[0]) * 1000, 3),
                systemui_start_services_ms=int(values[0]))


def evaluate(log):
    lines = log.splitlines()
    profiles = [line for line in lines if line in (PROFILE, SINGLE, INTERACTIVE)]
    if len(profiles) != 1:
        raise ValueError("Expected one J72t VM run")
    profile = profiles[0]
    required = tuple("interactive modeset" if profile == INTERACTIVE and name == "portrait modeset"
                     else name for name in REQUIRED)
    if profile == SINGLE:
        required = tuple("one processor" if name == "two processors" else name for name in required)
    if sum(line.startswith("Private guest: ") for line in lines) != 1:
        raise ValueError("Expected one J72t VM run")
    if any(line.startswith("VM only: J72t ADBE userspace,") for line in lines):
        required += ("AR24 launcher frame",)
    if "VM H4 service timer required" in lines:
        if profile != PROFILE:
            raise ValueError("Service timer requires dual portrait mode")
        required += ("dual service timer", "armed recovery")
    seen = {}
    last = 0.0
    for line in lines[lines.index(profile)+1:]:
        match = re.fullmatch(r"(\d+\.\d+)s observed (.+)", line)
        if not match:
            continue
        elapsed = float(match[1])
        if elapsed < last:
            raise ValueError("VM observer time went backwards")
        last = elapsed
        name = match[2].removesuffix(" via logd")
        seen.setdefault(name, elapsed)
    try:
        service = service_timing(log)
    except MissingServiceRecord as exc:
        return str(exc), 2
    except ValueError:
        return "Missing or inconsistent startup service evidence", 2
    if service is not None:
        if service["input_focus_s"] is not None:
            required += ("Launcher3 input focus",)
        required += ("Zygote and SurfaceFlinger running",
                     "boot animation finished", "SystemUI services ready")
    faults = sorted(FAULTS.intersection(seen))
    if ("two processors" if profile == SINGLE else "one processor") in seen:
        faults.append("CPU count contradicts the VM profile")
    missing = [name for name in required if name not in seen]
    if "display pacing failed" in seen or "Looper threshold failed" in seen:
        faults.append("display or Looper readback failed")
    if "VM display pacing check required" in lines and "display pacing verified" not in seen:
        missing.append("60 Hz scheduler period")
    if "VM diagnostic Looper trace required" in lines and (
            "Looper threshold verified" not in seen or "VM Looper scan finished" not in lines):
        missing.append("Looper diagnostics")
    faults.extend(line.removeprefix("VM runtime failure: ") for line in lines
                  if line.startswith("VM runtime failure: "))
    if "fallback overlay failed" in seen:
        faults.append("fallback overlay readback failed")
    if "VM fallback confirmation required" in lines and "fallback overlay enabled" not in seen:
        missing.append("fallback overlay confirmation")
    if "system log retention failed" in seen:
        faults.append("system log retention failed")
    if "VM system log retention required" in lines and "system log retention verified" not in seen:
        missing.append("system log retention verification")
    if "Settings ART failed" in seen:
        faults.append("Settings ART readback failed")
    expected_art = [name for name in ("extra ART verify", "extra ART speed") if "VM " + name + " required" in lines]
    actual_art = [name for name in ("extra ART verify", "extra ART speed") if name in seen]
    if "extra ART failed" in seen or len(expected_art) > 1 or (actual_art and actual_art != expected_art):
        faults.append("app compiler filter mismatch")
    if expected_art and not actual_art:
        missing.append("app compiler filters")
    servers = [line.removeprefix("VM system server image ") for line in lines
               if line.startswith("VM system server image ")]
    probes = [line for line in lines if line.startswith("VM diagnostic system server ")]
    levels = [name for name in seen if name.startswith("system server ART ")]
    if servers or probes or levels:
        if servers not in (["speed"], ["speed-profile"]):
            faults.append("unknown or missing system server image")
        elif probes or levels:
            if (probes != ["VM diagnostic system server " + servers[0] + " required"]
                    or levels != ["system server ART " + servers[0]]):
                faults.append("system server ART mismatch or unavailable")
    sf_modes = ("SF tracing enabled", "SF tracing disabled")
    requested = [name for name in sf_modes if "VM " + name + " required" in lines]
    actual = [name for name in sf_modes if name in seen]
    if "SF tracing failed" in seen or len(requested) > 1 or (actual and actual != requested):
        faults.append("SurfaceFlinger transaction tracing mismatch")
    if requested and not actual:
        missing.append("SurfaceFlinger transaction tracing readback")
    worker_modes = ("SF workers 1", "SF workers 2")
    asked = [line[3:] for line in lines if line.startswith("VM SF workers ")]
    observed = [name for name in seen if name.startswith("SF workers ")]
    if asked or observed:
        if (len(asked) != 1 or asked[0] not in (m + " required" for m in worker_modes)
                or observed != [asked[0].removesuffix(" required")]):
            faults.append("SurfaceFlinger worker count mismatch or unavailable")
    if "VM Settings ART confirmation required" in lines and "Settings ART verified" not in seen:
        missing.append("Settings ART confirmation")
    if "animator setting failed" in seen:
        faults.append("animator setting failed")
    if faults:
        return "Service failure observed – " + ", ".join(faults), 1
    if any(line == "VM primary plane preview enabled" for line in lines) and (
            "VM native signal scan finished" not in lines):
        missing.append("native signal scan")
    if "VM exit scan required" in lines and "VM exit scan finished" not in lines:
        missing.append("VM exit scan")
    if "VM H4 app drawer and Home required" in lines and "VM H4 app drawer and Home verified" not in lines:
        missing.append("H4 touch round trip")
    scales = (lines.count("VM window and transition readback required"),
              len(re.findall(r"^\d+\.\d+s observed animator window and transition verified zero$", log, re.M)))
    if any(scales) and (scales != (1, 1) or "VM animator setting check required" not in lines):
        missing.append("window and transition readback")
    motion = (lines.count("VM animator setting check required"),
              len(re.findall(r"^\d+\.\d+s observed animator duration scale verified zero$", log, re.M)))
    if any(motion) and (motion != (1, 1) or "animator duration scale verified zero" not in seen):
        missing.append("animator setting readback")
    classic = (lines.count("VM classic Z2 touch required"),
               len(re.findall(r"^\d+\.\d+s observed classic Z2 attached$", log, re.M)),
               lines.count("VM classic Z2 swipe verified"))
    packet = lines.count("VM only: Z2 Gen2 packet checks enabled")
    if (packet or any(classic)) and (
            packet > 1 or classic != (1, 1, 1) or "classic Z2 attached" not in seen
            or seen.get("classic Z2 attached", 0) > seen.get("AR24 launcher frame", float("inf"))
            or "VM H4 app drawer and Home verified" not in lines):
        missing.append("classic Z2 slot check, attachment and swipe")
    pinch = [s for s in lines if s.startswith("VM pinch ")]
    if pinch and (pinch != ["VM pinch header required", "VM pinch header enlarged", "VM pinch header restored"]
                  or not packet or lines.count("VM direct shortcuts required") != 1):
        missing.append("Z2 pinch and restore")
    if "VM direct shortcuts required" in lines and not shortcuts_ok(lines):
        missing.append("Home shortcuts")
    if "VM repeated navigation required" in lines:
        gestures = [line.split()[2] for line in lines if line.startswith("VM touch ") and len(line.split()) > 2]
        if gestures != ["drawer", "return", "drawer2", "return2", "drawer3", "back3",
                        "drawer4", "return4", "drawer5", "back5"] or "VM H4 app drawer and Home verified" not in lines:
            missing.append("five navigation round trips")
    if "VM Settings round trip required" in lines:
        apps = [line.split()[2] for line in lines if line.startswith("VM app ") and len(line.split()) > 2]
        if (apps != ["apps", "settings", "leave", "apps2", "settings2", "leave2"]
                or "VM H4 app drawer and Home verified" not in lines):
            missing.append("Settings launch and return to Home")
    if "VM Files round trip required" in lines:
        names = [line.split()[2] for line in lines if line.startswith("VM Files file")]
        if (names != ["filemenu", "files", "fileexit", "filemenu2", "files2", "fileexit2"]
                or "VM H4 app drawer and Home verified" not in lines):
            missing.append("Files launch and return to Home")
    if "VM drawer swipe test required" in lines:
        swipes = [line.split()[2] for line in lines if line.startswith("VM swipe ") and len(line.split()) > 2]
        if swipes != ["open1", "close1", "open2", "close2", "open3", "close3"] or "VM H4 app drawer and Home verified" not in lines:
            missing.append("three drawer swipe round trips")
    if missing:
        return "Awaiting evidence for " + ", ".join(missing), 2
    duration = max(seen[key] for key in required)
    if probes:
        return f"Diagnostic VM milestones observed by {duration:.3f}s with system server ART tracing.", 2
    if "VM diagnostic Looper trace required" in lines:
        return f"Diagnostic VM milestones observed by {duration:.3f}s with Looper logging enabled.", 2
    if "VM diagnostic CPU trace requested" in lines:
        return (f"Diagnostic VM milestones observed by {duration:.3f}s with CPU tracing enabled. "
                "Run without tracing for a timing result."), 2
    label = "Interactive 768x1024 VM. " if profile == INTERACTIVE else ""
    if profile == SINGLE:
        label = "Single-core portrait VM. "
    return (label + f"Boot completion observed at {seen['boot completed']:.3f}s. "
            f"Launcher display reported at {seen['Launcher3 activity displayed']:.3f}s. "
            f"All milestones observed by {duration:.3f}s. "
            + ("Under 30s." if duration < 30 else "30s target missed.")), int(duration >= 30)


if __name__ == "__main__":
    text = Path(sys.argv[1]).read_text()
    report, code = evaluate(text)
    if "VM repeated navigation required" in text and "VM H4 app drawer and Home verified" in text:
        for line in navigation(text.splitlines()):
            print(line)
    print(report)
    sys.exit(code)
