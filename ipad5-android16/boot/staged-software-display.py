"""Swap Vulkan only in the staged VM's disposable ext4 copy. No hardware export."""
from pathlib import Path
import hashlib
import runpy
import subprocess

VENDOR = "1a98dccd1d599d770ac16c66a74c3b23706b1d072fa5305bf721203e4800a33d"
FIXED_VENDOR = "98d32674324b52833557a7c9eb48f31edde54a80555ca445e74f4362b4d24ab3"
DONOR = "d91efc793f3c301b54b7153c2cb744092a8783fe48d1076f1c43211ebfcdfae9"
DRIVER = "6a29cffd058ebfdf16245a0d73d66eba12cafe0652b70f64ed70d88420e4f580"


STATIC_PROGRESS = "49ab44e8c0d7a3dbc288123c2e7b3242e249ae3b915bb6d64a201031bbf7c4c5"
LAUNCH_SAMPLER = "308009d6f8552da0c9eb45ede291ca117c3901723dc260dd6a4112b87ebdfa58"
BOARD_ALLOCATOR = "c022dc83f2767b9912907c1348692fdb3db319a67473f9f389efd030f26c7473"
VM_ALLOCATOR = "a81acdf0b86ce80f8526b3d7d49344ddf88064568c5fcfa7245b349dc58cceef"


def digest(data):
    return hashlib.sha256(data).hexdigest()


ALL_QUEUES = "9311d42cd74281044178eef0b6493d75712691c1a1a8439c9f4e24a8b982a1eb"
SHORT_SPIN = "9a63d0e19c0531c46e9ea93d71b802ad49e6e3695ea5bdfb4ada2a4c84af05d1"
UI_GEOMETRY = "21bee070f999c6f778346d118bd5c01441e860569289319fbd29bde6e166586d"
UI_TIMING = "e6c7c0ac0fc93577ec1b46dfad60f5cbc65a9565355fec3b86e38539253b3580"
UI_TIMING_LEGACY = "d7bfc9b5d2661a8d6d03ddad505c13ad04f409354dbf09da51a7af5e7d154ffa"
UI_CODEGEN = "f4e04148ac7d13a3d247dd52de3fa388084ac2a081f05385db3610254e3a8abc"
SWIZZLE = "c4f54e61f9872e75077c55c58b8604dff581ddf1b55aec8e2032f15888f850fe"
TIMING = "2124f3875043654de46dbf7c9092aa4837ec724a720d510f927409346acea79d"
SMALL = "408d49909aaeb115309cebb390667373d7061d2aabf053a02ab5a2ffd4082b03"
GEOMETRY = "834ee63a0fcd73ccaeda51530e6c6723fbaf814d546d439dfa4a68496a6f48d3"
FAIR = "b1ec17daf23190ec720389bb1d3bc5c8cbce244e6966124d47460195b26963c8"
TWO_CLUSTERS = "ddd712a709777cc4d22088aba5cbdeae86f2d1af4d93fa34e72dd1ff100781f0"
SF_WORKERS = {
    "4ddb008999082cf62624580538a2c760c1f613508744ee722323bacc131c67b5": 1,
    "05c17f1c15f4db8f1916af6e4ebfda7440b8b0bcb4eeb0d7dac916b61f5582f6": 2,
}
VM_DRIVER_LEVELS = {
    TIMING: 1,
    UI_CODEGEN: 1,
    UI_TIMING: 1,
    UI_TIMING_LEGACY: 1,
    UI_GEOMETRY: 1,
    SHORT_SPIN: 1,
    GEOMETRY: 1,
    SMALL: 1,
    **dict.fromkeys(SF_WORKERS, 1),
    TWO_CLUSTERS: 1,
    FAIR: 1,
    SWIZZLE: 1,
    ALL_QUEUES: 1,
    "d495feb95ce5ec7d23dac5817a92f5f96949968e2d50f21c4b17484ff80bdc97": 1,
}


def load_dual_driver(path):
    if path.is_symlink() or not path.is_file() or path.stat().st_size not in (27109216, 27125600):
        raise ValueError("Expected the ARM64 VM queue driver")
    data = path.read_bytes()
    key = digest(data)
    level = VM_DRIVER_LEVELS.get(key)
    if level is None:
        raise ValueError("Wrong VM queue driver")
    profile = "two queues for all clients" if key == ALL_QUEUES else "per-instance queues"
    print(f"VM only: verified {profile} and JIT level {level}")
    print("VM only: cross-queue semaphore fix")
    if key == FAIR:
        print("VM only: normal nice level requested for SF software workers")
    if key == TWO_CLUSTERS:
        print("VM only: two raster clusters")
    if key == TIMING:
        print("VM diagnostic SwiftShader timings enabled")
    if key == SMALL:
        print("VM only: LLVM fast geometry and small single-sample targets")
    if key == GEOMETRY:
        print("VM only: LLVM fast vertex and setup code generation")
    if key in (SHORT_SPIN, UI_GEOMETRY, UI_TIMING, UI_TIMING_LEGACY, UI_CODEGEN, SWIZZLE, FAIR, TWO_CLUSTERS, TIMING, GEOMETRY, SMALL) or key in SF_WORKERS:
        print("VM only: full image RGBA/BGRA conversion enabled")
    return data


def static_progress_apk(path):
    apk = Path(path)
    if apk.is_symlink() or not apk.is_file() or apk.stat().st_size > 65536:
        raise ValueError("Expected a regular startup layout APK")
    data = apk.read_bytes()
    if digest(data) != STATIC_PROGRESS:
        raise ValueError("Unexpected startup layout")
    return data


def prepare(image, donor, manifest, *, display_donor=None, kms_allocator=False, home=False, tablet=False,
            interactive=False, motion=False, adbe=None, panel_props=False, dual_driver=None, reduced_motion=False,
            settings_probe=False, cpu_trace=False, fallback=None, retain_system=False, packaged=False,
            pacing="off", app_art=None, sf_trace=None, server_probe=None, tablet_style=False,
            static_progress=None, service_check=False, power_probe=False, lights_probe=False, pcm_probe=None,
            video_probe=None, layer_probe=False, ui_sample=False, ui_driver=None, ui_control=False, ui_timing=False,
            ui_geometry=False, ui_spin=False, composer=None, yv12=None, format_service=None, wake_policy=None, input_policy=False,
            volume_groups=False, sf_phase=None, tour_trace=None, hwc_predict=None, layer_cache="default", six_burst=False, check_motion=False, sf_overlap=False, sleep_audit=False, tap=None, tap_dex=None,
            bounded_pcm=False, repeat_pcm=False, pattern_pcm=False, stream_pcm=False, dma_pcm=None,
            clock_pcm=False, timing_pcm=False, resume_pcm=False, submitted_pcm=False, steady_pcm=False, active_pcm=False,
            reprime_pcm=False):
    def check(ok, detail):
        if not ok:
            raise ValueError(detail)

    check(not lights_probe or power_probe, "Backlight exercise requires VM power")
    check(not power_probe or service_check, "VM power requires service checks")
    check(not sleep_audit or (packaged and lights_probe and not volume_groups),
          "Sleep log audit requires a dedicated tablet power sampler")
    cache_trial = layer_cache != "default"
    check(sf_phase is None or (sf_phase in ("1", "6") and six_burst and reprime_pcm
          and packaged and reduced_motion and tap == "packaged-pcm" and not cache_trial
          and not sf_overlap and hwc_predict is None and tour_trace is None), "Invalid SF phase profile")
    check(tour_trace is None or (tour_trace in ("0", "1") and six_burst and reprime_pcm
          and packaged and reduced_motion and tap == "packaged-pcm" and not cache_trial
          and not sf_overlap and hwc_predict is None), "Invalid transaction trace profile")
    check(hwc_predict is None or (hwc_predict in ("0", "1") and six_burst and reprime_pcm
          and not cache_trial and not sf_overlap and tap == "packaged-pcm" and reduced_motion),
          "Unexpected HWC prediction profile")
    check(not cache_trial or (layer_cache in ("on", "off") and not sf_overlap and not check_motion
                               and tap == "packaged-pcm" and reprime_pcm and reduced_motion), "Invalid layer cache trial")
    check(not (sf_overlap or cache_trial) or (packaged and pcm_probe and lights_probe and not ui_driver
                             and not composer and not dual_driver and pacing == "check"),
          "Expected the packaged graphics stack for SurfaceFlinger overlap")
    check(pacing == "off" or (pacing in ("check", "trace") and packaged and retain_system
          and settings_probe and panel_props and adbe and home), "Unexpected H4 timing probe")
    if tablet_style:
        check(packaged and pacing in ("check", "trace") and not fallback and sf_trace is None
              and app_art is None and server_probe is None and not cpu_trace,
              "Unexpected tablet style profile")
    if static_progress is not None:
        check(tablet_style and pacing == "check" and not dual_driver and display_donor,
              "Static progress requires packaged tablet graphics")
        progress_apk = static_progress_apk(static_progress)
    if server_probe is not None:
        check(pacing == "check" and not dual_driver and not fallback and sf_trace is None and app_art is None
              and server_probe in ("speed-profile", "speed"), "Unexpected system server probe")
    if sf_trace is not None:
        check(pacing == "check" and not dual_driver and not fallback and app_art is None
              and sf_trace in ("enabled", "disabled"), "Unexpected H4 compositor probe")
    if app_art is not None:
        check(pacing == "check" and not dual_driver and not fallback and app_art,
              "Unexpected precompiled apps profile")
    if fallback is not None:
        check(settings_probe and display_donor, "Fallback overlay requires guarded H4 Settings")
    if retain_system:
        check(panel_props and adbe, 'Log retention requires H4')
    if cpu_trace:
        check(panel_props and adbe, "CPU trace requires H4")
    if settings_probe:
        check(panel_props and adbe, "Settings probe requires H4")
    if service_check:
        check(packaged and reduced_motion and pacing == "check" and static_progress and tablet_style,
              "Expected packaged tablet service timing")
    if input_policy:
        check(wake_policy and tablet and home, "HID labels require the wake and touchscreen guest")
    if wake_policy:
        check(packaged and format_service and power_probe and lights_probe,
              "Wake labels require the packaged VM power and backlight profiles")
    if format_service:
        check(yv12, "Format queries require the YV12 disposable guest")
    if composer is not None:
        check(composer and layer_probe and volume_groups and packaged and pcm_probe and format_service
              and not (dual_driver or ui_driver or ui_sample), "Unexpected composer test profile")
    if ui_timing or ui_geometry or ui_spin:
        check(ui_driver and not ui_control and not ui_sample and service_check
              and sum(map(bool, (ui_timing, ui_geometry, ui_spin))) == 1,
              "Expected one dedicated SystemUI driver")
    if ui_control:
        check(ui_driver, "Missing control driver")
    if ui_driver is not None:
        check(ui_driver and not dual_driver and layer_probe and volume_groups and packaged
              and static_progress and tablet_style and pacing == "check", "Unexpected UI driver test")
    if ui_sample:
        check(layer_probe and volume_groups and packaged, "UI timing requires the H4 layer guest")
    if layer_probe:
        check(yv12 and video_probe and format_service, "Layer test requires paired H4 components")
    if yv12:
        check(packaged and video_probe and pcm_probe, "YV12 requires the H4 VM pixel test")
    check(not check_motion or (reduced_motion and packaged and tablet), "Unexpected scale audit")
    if reduced_motion:
        check(panel_props and adbe, "Motion test requires H4")
    if adbe:
        check(home and tablet and kms_allocator and motion and not interactive, "Wrong ADBE guest profile")
    work = Path.cwd()
    check(not image.is_symlink(), "Unexpected guest symlink")
    image = image.resolve()
    check(work.parent == Path("/dev/shm") and work.name.startswith("j72t-staged-")
          and image.parent.parent == work / "fs" and image.name == "vendor.img"
          and image.stat().st_nlink == 1, "Expected a disposable guest copy")
    pin = digest(image.read_bytes())
    allowed = ("8aefed483b76bc23e75d1df80025a9ee9fb39cc7c013a138c6b5a1ce38debbad",) if packaged else (VENDOR, FIXED_VENDOR)
    bound_pcm = tap == "packaged-pcm"
    check(not bounded_pcm or bound_pcm, "Expected Tablet321 PCM")
    check(not repeat_pcm or bounded_pcm, "Repeated playback requires the counter module")
    check(not six_burst or (reprime_pcm and dma_pcm == "reserve"), "Six bursts require restart reserve")
    check(not reprime_pcm or active_pcm, "Restart reserve requires active playback")
    check(not active_pcm or steady_pcm, "Active playback requires steady mode")
    check(not steady_pcm or submitted_pcm, "Steady playback requires submission tracking")
    check(not submitted_pcm or dma_pcm == "reserve", "Submission tracking requires reserved DMA")
    check(dma_pcm != "reserve" or resume_pcm, "Reserved DMA requires timed resume")
    check(not resume_pcm or timing_pcm, "Resume test requires refill timing")
    check(not timing_pcm or clock_pcm, "Timed playback requires the clocked writer")
    check(not clock_pcm or dma_pcm in ("fine", "reserve"), "Clock pacing requires fine DMA observation")
    check(dma_pcm is None or (dma_pcm in ("1", "fine", "reserve") and stream_pcm), "DMA observation requires the stream probe")
    check(not stream_pcm or pattern_pcm, "Stream test requires stereo markers")
    check(not pattern_pcm or repeat_pcm, "Stereo markers require the repeated playback probe")
    if tap == "packaged" or bound_pcm:
        spec = runpy.run_path(str(Path(__file__).with_name("h4-tablet-codec.py")))
        allowed = (spec["PAIR"]["vendor.img"],)
        check(spec["c"]["manifest"](manifest) == spec["PAIR"]
              and image.parent.name == spec["stage_name"](spec["PAIR"]), "Wrong Codec2 pair or path")
    check(pin in allowed and manifest.count(pin.encode()) == 1,
          "Unexpected native vendor")
    check(donor.is_file() and digest(donor.read_bytes()) == DONOR, "Unexpected VM donor")
    if tap is not None:
        check(packaged and sleep_audit and not video_probe and tablet_style and pacing == "check"
              and ((tap in ("stock", "aidl", "packaged") and not pcm_probe and tap_dex)
                   or (bound_pcm and pcm_probe and not tap_dex and not sf_overlap and not wake_policy
                       and not format_service and not composer and not volume_groups)),
              "Expected an isolated tablet tap test")
        if tap == "aidl":
            candidate = runpy.run_path(str(Path(__file__).with_name("h4-codec-candidate.py")))
            candidate["stage"](image)
            print("VM offline Codec2 candidate verified", candidate["TARGET"])
    reserved = ("vulkan.pastel.so", "build.prop", "same_process_hal_file", "vendor_file",
                "same_process_hal_file.check", "vendor_file.check", "display.commands",
                "vendor_sepolicy.cil", "vendor_configs_file", "vendor_configs_file.check")
    check(not any(Path(name).exists() or Path(name).is_symlink() for name in reserved),
          "Guest graphics scratch paths already occupied")

    def run(*args):
        return subprocess.run(args, check=True, capture_output=True).stdout

    def read(path, source=image):
        return run("debugfs", "-R", "cat " + path, source)

    worker_count = None
    if packaged:
        check(adbe and panel_props, "Require packaged H4 panel")
        protected = ("/lib64/hw/vulkan.j72s.so", "/lib64/hw/vulkan.pastel.so",
                     "/lib64/libminigbm_gralloc.so", "/bin/hw/android.hardware.composer.hwc3-service.drm",
                     "/bin/hw/android.hardware.graphics.allocator-service.minigbm",
                     "/etc/selinux/precompiled_sepolicy", "/build.prop")
        original = {path: digest(read(path)) for path in protected}
        if tap:
            audio = runpy.run_path(str(Path(__file__).with_name("build-h4-pcm-apex.py")))
            original[audio["APEX"]] = audio["OLD"]
            if tap == "packaged" or bound_pcm:
                check(original["/build.prop"] == "49288292a170314691e9ad658ad1578002589245e531a8ba8cef676a7f2dfefb"
                      and read("/build.prop").splitlines().count(b"media.c2.hal.selection=aidl") == 1,
                      "Missing packaged Codec2 setting")
                print("VM bound Codec2 vendor verified", pin)
        check(digest(b"") not in original.values(), "Missing H4 graphics or policy input")
        cmds, files = [], []
        if wake_policy:
            wake = runpy.run_path(str(Path(__file__).with_name("h4-wakeup-policy.py")))
            cil = "/etc/selinux/vendor_sepolicy.cil"
            binary = "/etc/selinux/precompiled_sepolicy"
            changes = wake["replacement"](read(cil), read(binary), Path(wake_policy), hid=input_policy)
            for path, data in zip((cil, binary), changes, strict=True):
                original[path] = digest(data)
                cmds.append("rm " + path)
                files.append((path, data, "vendor_configs_file"))
        if yv12:
            path = "/lib64/libminigbm_gralloc.so"
            binary = Path(yv12)
            check(binary.is_file() and not binary.is_symlink() and binary.stat().st_size < 2 << 20,
                  "Expected private YV12 allocator")
            allocator = binary.read_bytes()
            key = digest(allocator)
            fp16 = key == "28e952c72166ac35120856ab03ee501c6a28e7026e96e50db1b524fdfb967eac"
            allowed_allocator = (key == "edf67adfe44c0b445eb5c87afdd2f66355c978d60c75409539f8785c58f6a767" if layer_probe
                                 else fp16 or key == "da3c1d21eb843ec2cb753c73d8e7bee3ea281e1038bb75474bfa60dc0c1b661b")
            check(original[path] == "56d08ffbb9427607b9da0586e6e608f5cda6abe6ea918780d2f1fd54d9e555cd"
                  and allowed_allocator,
                  "Unexpected H4 YV12 allocator pair")
            original[path] = digest(allocator)
            cmds.append("rm " + path)
            files.append((path, allocator, "same_process_hal_file"))
        if dual_driver or ui_driver:
            target = "/lib64/hw/vulkan.pastel.so"
            check(original[target] == DRIVER and
                  read("/build.prop").splitlines().count(b"ro.hardware.vulkan=pastel") == 1,
                  "Unexpected packaged SwiftShader input")
            candidate = load_dual_driver(Path(ui_driver or dual_driver))
            key = digest(candidate)
            if ui_driver:
                if ui_spin:
                    label, expected = "shortspin", SHORT_SPIN
                elif ui_geometry:
                    label, expected = "geometry", UI_GEOMETRY
                elif ui_timing:
                    label, expected = "spans", UI_TIMING_LEGACY if key == UI_TIMING_LEGACY else UI_TIMING
                elif ui_control:
                    label, expected = "control", SWIZZLE
                else:
                    label, expected = "codegen", UI_CODEGEN
                check(key == expected, "Unexpected SystemUI driver")
                print("VM only: testing the CPU driver with two-queue support")
                print(f"VM SystemUI {label} required")
            elif tablet_style:
                check((key == GEOMETRY and pacing == "check") or (key == TIMING and pacing == "trace"),
                      "Unexpected driver for styled Home")
                if key == GEOMETRY:
                    print("VM only: verified tablet style geometry pairing")
            worker_count = SF_WORKERS.get(key)
            check((ui_driver and key in (UI_CODEGEN, UI_TIMING, UI_TIMING_LEGACY, UI_GEOMETRY, SHORT_SPIN)) or
                  (key == TIMING and pacing == "trace") or (key == SWIZZLE and pacing != "trace") or
                  ((key in (TWO_CLUSTERS, GEOMETRY, SMALL) or worker_count) and pacing == "check"),
                  "Require the reviewed H4 conversion driver")
            original[target] = key
            cmds.append("rm " + target)
            files.append((target, candidate, "same_process_hal_file"))
            print("VM only: H4 conversion experiment with packaged policy and composer")
        else:
            print("VM only: packaged graphics, virtual touch and launcher overlays, no Bluetooth HCI")
        image.chmod(0o600)
    else:
        target = "/lib64/hw/vulkan.pastel.so"
        driver = read(target, donor)
        check(digest(driver) == DRIVER, "Wrong SwiftShader binary")
        if dual_driver:
            check(panel_props and adbe, "Two queues require the VM H4 panel")
            driver = load_dual_driver(Path(dual_driver))
            check(digest(driver) not in (SHORT_SPIN, UI_GEOMETRY, UI_TIMING, UI_TIMING_LEGACY, TIMING, GEOMETRY, SMALL), "Driver experiment requires the bound H4 VM")
            check(digest(driver) != TWO_CLUSTERS, "Two raster clusters require the bound H4 test")
            check(digest(driver) not in SF_WORKERS, "Worker comparison requires the bound H4 test")
        props = read("/build.prop")
        check(props.count(b"\nro.hardware.vulkan=j72s\n") == 1, "Unexpected graphics properties")
        props = props.replace(b"\nro.hardware.vulkan=j72s\n", b"\nro.hardware.vulkan=pastel\n")
        if interactive:
            check(home and tablet and props.count(b"\nro.sf.lcd_density=320\n") == 1, "Unexpected VM density")
            props = props.replace(b"\nro.sf.lcd_density=320\n", b"\nro.sf.lcd_density=160\n")
        if motion:
            check(home and tablet, "Short motion requires the input profile")
        vm_props = read("/build.prop", donor).splitlines()
        if panel_props:
            check(adbe, "Panel properties require the ADBE guest")
            vm_props = [line for line in vm_props if line.startswith(b"ro.hw_timeout_multiplier=")]
        props += b"\n".join(line for line in vm_props if line.startswith((
            b"ro.hw_timeout_multiplier=", b"debug.renderengine.backend=",
            b"debug.hwui.renderer=", b"debug.sf.prime_shader_cache."))) + b"\n"
        # Match the offline reference VM's two SwiftShader JIT domains. Keep
        # the J72t board rules and let enforcing Android init rebuild its policy.
        cil = "/etc/selinux/vendor_sepolicy.cil"
        compiled = "/etc/selinux/precompiled_sepolicy"
        policy = read(cil)
        rules = (b"(allow surfaceflinger self (process (execmem)))\n"
                 b"(allow bootanim self (process (execmem)))\n")
        check(policy.endswith(b"\n") and read(cil, donor).endswith(rules),
              "Unexpected VM graphics policy")
        image.chmod(0o600)
        run("resize2fs", image, "128M")
        cmds = ["rm /lib64/hw/vulkan.j72s.so", "rm /build.prop"]
        cmds += ["rm " + cil, "rm " + compiled]
        files = [(target, driver, "same_process_hal_file"), ("/build.prop", props, "vendor_file"),
                 (cil, policy + rules, "vendor_configs_file")]
    if volume_groups:
        check(input_policy and packaged and pcm_probe and reduced_motion and lights_probe,
              "Explicit groups require the silent H4 input guest")
        groups = runpy.run_path(str(Path(__file__).with_name("h4-volume-groups.py")))
        engine = groups["build"](read)
        check(digest(engine) == "ae4cfcfffc271e5aa4163a82e01e8875ac11f6e05e1a0e5d0b0a8a4431894c40",
              "Unexpected VM engine configuration")
        files.append((groups["TARGET"], engine, "vendor_configs_file"))
    # The VM has no Bluetooth HCI. Match the VM donor's capabilities
    # so Android does not repeatedly launch the physical adapter service.
    unsupported = ("/etc/permissions/android.hardware.bluetooth.xml",
                   "/etc/permissions/android.hardware.bluetooth_le.xml")
    for path in unsupported:
        check(read(path) and not read(path, donor), "Unexpected Bluetooth declarations")
        cmds.append("rm " + path)
    if kms_allocator and not packaged:
        # VKMS exposes a primary DRM node. When the allocator is first to open
        # it, hand DRM master back before Android's HWC tries to modeset.
        path = "/lib64/libminigbm_gralloc.so"
        allocator = read(path, donor)
        check(digest(read(path)) == BOARD_ALLOCATOR and digest(allocator) == VM_ALLOCATOR,
              "Wrong allocator pair")
        check(not Path("libminigbm_gralloc.so").exists() and not Path("libminigbm_gralloc.so").is_symlink(),
              "Occupied allocator path")
        if adbe:
            binary = Path(adbe)
            check(binary.is_file() and not binary.is_symlink(), "Regular ADBE allocator required")
            allocator = binary.read_bytes()
            check(digest(allocator) == "56d08ffbb9427607b9da0586e6e608f5cda6abe6ea918780d2f1fd54d9e555cd",
                  "Unexpected local allocator")
            check(digest(read("/bin/hw/android.hardware.composer.hwc3-service.drm")) ==
                  "fddd5330d3deec37c995763a817a72cf88ef152635600c4a88273549e40884a8",
                  "Unexpected physical compositor")
        cmds.append("rm " + path)
        files.append((path, allocator, "same_process_hal_file"))
    if tablet:
        # Match the VM direct-touch device. Keep the iPad IDC.
        files.append(("/usr/idc/J72t_VM_Touchscreen.idc",
                      b"device.internal = 1\ntouch.deviceType = touchScreen\ntouch.orientationAware = 1\n",
                      "vendor_idc_file"))
    if home:
        check(display_donor and kms_allocator, "Home test requires the virtual display inputs")
        # Read-only milestones. These actions do not set Android properties.
        marker = (b"on property:init.svc.surfaceflinger=running\n"
                  b"    write /dev/kmsg J72VM-surfaceflinger-running\n\n"
                  b"on property:sys.boot_completed=1\n"
                  b"    write /dev/kmsg J72VM-boot-finished\n")
        if sf_phase is not None:
            marker += (b'\non property:init.svc.surfaceflinger=running && property:ro.surface_flinger.vsync_sf_event_phase_offset_ns='
                       + sf_phase.encode() + b'000000\n    write /dev/kmsg J72VM-sf-phase-' + sf_phase.encode()
                       + b'\n\non property:sys.boot_completed=1\n')
        if tour_trace is not None:
            marker += (b'\non property:init.svc.surfaceflinger=running && property:debug.sf.enable_transaction_tracing='
                       + tour_trace.encode() + b'\n    write /dev/kmsg J72VM-tour-trace-' + tour_trace.encode()
                       + b'\n\non property:sys.boot_completed=1\n')
        if hwc_predict is not None:
            marker += (b'\non property:init.svc.surfaceflinger=running && property:debug.sf.predict_hwc_composition_strategy='
                       + hwc_predict.encode() + b'\n    write /dev/kmsg J72VM-hwc-predict-' + hwc_predict.encode()
                       + b'\n\non property:sys.boot_completed=1\n')
        if cache_trial:
            value = b"true" if layer_cache == "on" else b"false"
            marker += (b'\non property:init.svc.surfaceflinger=running && property:debug.sf.enable_layer_caching='
                       + value + b'\n    write /dev/kmsg J72VM-layer-cache-' + value
                       + b'\n\non property:sys.boot_completed=1\n')
        if sf_overlap:
            marker += (b'\non property:init.svc.surfaceflinger=running && property:debug.sf.enable_gl_backpressure=false\n'
                       b'    write /dev/kmsg J72VM-sf-no-gl-backpressure\n\n'
                       b'on property:sys.boot_completed=1\n')
        if reduced_motion:
            # Read the SettingsProvider defaults without rewriting either scale.
            verify = (b"cmd settings get global window_animation_scale | grep -Exq '0([.]0+)?' && "
                      b"cmd settings get global transition_animation_scale | grep -Exq '0([.]0+)?' && "
                      if check_motion else b"")
            extra = b'    write /dev/kmsg J72VM-scales-zero\n' if check_motion else b''
            marker += (b'    exec_background u:r:shell:s0 shell shell -- /system/bin/sh -c "'
                       b'cmd settings put global animator_duration_scale 0 && '
                       b'cmd settings get global animator_duration_scale | grep -qx 0 && ' + verify +
                       b'setprop debug.j72vm.motion confirmed || setprop debug.j72vm.motion failed"\n\n'
                       b'on property:debug.j72vm.motion=confirmed\n'
                       b'    write /dev/kmsg J72VM-animator-zero\n' + extra + b'\n'
                       b'on property:debug.j72vm.motion=failed\n'
                       b'    write /dev/kmsg J72VM-animator-error\n')
        if service_check:
            # Sample init state without setting properties or delaying services.
            marker += (b'\non property:sys.boot_completed=1 && property:init.svc.zygote=running'
                       b' && property:init.svc.surfaceflinger=running\n'
                       b'    write /dev/kmsg J72VM-runtime-running\n')
        if service_check:
            # Both PID and StartServices must stay readable through the
            # shortcut checks. Include the events buffer to keep focus
            # requests and grants together before logd compresses chunks.
            marker += (b'\non property:init.svc.surfaceflinger=running\n'
                       b'    exec_background u:r:shell:s0 shell shell log -- /system/bin/sh -c "'
                       b'logcat -b system -G 16777216 && logcat -b main -G 16777216 && '
                       b'logcat -b events -G 4194304 && '
                       b"logcat -b events -g | grep -F 'events: ring buffer is 4 MiB (' >/dev/null && "
                       b"logcat -b system -g | grep -F 'system: ring buffer is 16 MiB (' >/dev/null && "
                       b"logcat -b main -g | grep -F 'main: ring buffer is 16 MiB (' >/dev/null && "
                       b'setprop debug.j72vm.retention confirmed || setprop debug.j72vm.retention failed"\n\n'
                       b'on property:debug.j72vm.retention=confirmed\n'
                       b'    write /dev/kmsg J72VM-retention-both-16m\n\n'
                       b'on property:debug.j72vm.retention=failed\n'
                       b'    write /dev/kmsg J72VM-retention-error\n')
        elif retain_system:
            marker += (b'\non property:init.svc.surfaceflinger=running\n'
                       b'    exec_background u:r:shell:s0 shell shell log -- /system/bin/sh -c "'
                       b'logcat -b system -G 4194304 && logcat -b system -g | '
                       b"grep -F 'system: ring buffer is 4 MiB (' >/dev/null && "
                       b'setprop debug.j72vm.retention confirmed || setprop debug.j72vm.retention failed"\n\n'
                       b'on property:debug.j72vm.retention=confirmed\n'
                       b'    write /dev/kmsg J72VM-retention-4m\n\n'
                       b'on property:debug.j72vm.retention=failed\n'
                       b'    write /dev/kmsg J72VM-retention-error\n')
        if pacing != "off":
            # Sample Android's scheduler after the boot measurement, not the
            # boot animation's independent content frame rate.
            marker += (b'\non property:sys.boot_completed=1\n'
                       b'    exec_background u:r:shell:s0 shell shell -- /system/bin/sh -c "'
                       b'sleep 17; dumpsys SurfaceFlinger --latency | head -n 1 | '
                       b"grep -Ex '166[56][0-9]{4}' >/dev/null && "
                       b'setprop debug.j72vm.pacing confirmed || setprop debug.j72vm.pacing failed"\n\n'
                       b'on property:debug.j72vm.pacing=confirmed\n'
                       b'    write /dev/kmsg J72VM-display-60hz\n\n'
                       b'on property:debug.j72vm.pacing=failed\n'
                       b'    write /dev/kmsg J72VM-display-error\n')
        if server_probe:
            # Require both ART's eligibility check and executable ODEX choice.
            # Reduce the log to fixed status markers inside the VM.
            level = server_probe.encode("ascii")
            marker += (b'\non property:init.svc.surfaceflinger=running\n'
                       b'    exec_background u:r:shell:s0 shell shell log -- /system/bin/sh -c "'
                       b'logcat -b main -G 4194304 && sleep 10 && '
                       b"logcat -b main -d -v raw | grep -F '/system/framework/oat/arm64/services.odex' | "
                       b"grep -E 'is kOatUpToDate with filter ." + level + b". executable .true.' >/dev/null && "
                       b"logcat -b main -d -v raw | grep -F 'OatFileAssistant(/system/framework/services.jar)"
                       b".GetBestOatFile()=/system/framework/oat/arm64/services.odex' | "
                       b"grep -E 'executable=(1|true)' >/dev/null && "
                       b'setprop debug.j72vm.server confirmed || setprop debug.j72vm.server failed"\n\n'
                       b'on property:debug.j72vm.server=confirmed\n'
                       b'    write /dev/kmsg J72VM-server-' + level + b'\n\n'
                       b'on property:debug.j72vm.server=failed\n'
                       b'    write /dev/kmsg J72VM-server-error\n')
        if worker_count:
            # Sample the actual named workers after Home. Return a number
            # only for the compositor, and never retain a process listing.
            print(f"VM SF workers {worker_count} required")
            marker += (b'\non property:sys.boot_completed=1\n'
                       b'    exec_background u:r:shell:s0 shell shell readproc -- /system/bin/sh -c "'
                       b'sleep 19; ps -A -T -o CMD:15,NAME | '
                       b"grep -Exc '[[:space:]]*J72tSFRender[[:space:]]+surfaceflinger[[:space:]]*' | "
                       b'grep -qx ' + str(worker_count).encode() + b' && '
                       b'setprop debug.j72vm.workers confirmed || setprop debug.j72vm.workers failed"\n\n'
                       b'on property:debug.j72vm.workers=confirmed\n'
                       b'    write /dev/kmsg J72VM-sf-workers-' + str(worker_count).encode() + b'\n\n'
                       b'on property:debug.j72vm.workers=failed\n'
                       b'    write /dev/kmsg J72VM-sf-workers-error\n')
        if sf_trace:
            # Verify the state inside SF after Home. Both comparison arms
            # execute the same dump and keep only a fixed result marker.
            expected = sf_trace.encode("ascii")
            marker += (b'\non property:sys.boot_completed=1\n'
                       b'    exec_background u:r:shell:s0 shell shell -- /system/bin/sh -c "'
                       b'sleep 19; dumpsys SurfaceFlinger | '
                       b"grep -Fx 'Transaction tracing: " + expected + b"' >/dev/null && "
                       b'setprop debug.j72vm.sftrace confirmed || setprop debug.j72vm.sftrace failed"\n\n'
                       b'on property:debug.j72vm.sftrace=confirmed\n'
                       b'    write /dev/kmsg J72VM-sf-trace-' + expected + b'\n\n'
                       b'on property:debug.j72vm.sftrace=failed\n'
                       b'    write /dev/kmsg J72VM-sf-trace-error\n')
        if tap and not bound_pcm:
            probe = Path(tap_dex)
            check(probe.is_absolute() and probe.is_file() and not probe.is_symlink()
                  and probe.stat().st_size < 65536, "Expected private tap probe")
            data = probe.read_bytes()
            check(digest(data) == "bf36a0f2dc0aeac717e17ec6327af518d86708f61fdc0870f3c15a44aa100520",
                  "Unexpected tap DEX")
            files.append(("/etc/j72vm-tap.dex", data, "vendor_configs_file"))
            marker += (b'\non property:sys.boot_completed=1\n'
                       b'    exec_background u:r:shell:s0 shell shell log -- /system/bin/sh -c "'
                       b'sleep 37; CLASSPATH=/vendor/etc/j72vm-tap.dex /system/bin/app_process64 '
                       b'/system/bin H4TapProbe j72t-vm-decode | grep -Fx J72T-tap-decoded >/dev/null && '
                       b'setprop debug.j72vm.tap confirmed || setprop debug.j72vm.tap failed"\n\n'
                       b'on property:debug.j72vm.tap=confirmed\n'
                       b'    write /dev/kmsg J72VM-tap-decoded\n\n'
                       b'on property:debug.j72vm.tap=failed\n'
                       b'    write /dev/kmsg J72VM-tap-error\n')
        if video_probe:
            dex = Path(video_probe)
            check(pcm_probe and lights_probe and dex.is_absolute() and dex.is_file()
                  and not dex.is_symlink() and dex.stat().st_size < 65536, "Expected HEVC test DEX")
            payload = dex.read_bytes()
            expected_dex = ("9a806c4427c1ac89311aa032bd0a7dc1fe9e90c4732cfab734146eb195efedc6" if layer_probe
                            else "9772fed140bd911dce7df5feb25e09f4facdbfc5d6d460e5af5dce54cd5970c5")
            check(digest(payload) == expected_dex, "Unexpected HEVC test DEX")
            entry = b"H4LayerProbe" if layer_probe else b"H4VideoProbe"
            files.append(("/etc/j72vm-video.dex", payload, "vendor_configs_file"))
            marker += (b'\non property:sys.boot_completed=1\n'
                       b'    exec_background u:r:shell:s0 shell shell log -- /system/bin/sh -c "'
                       b'sleep 65; CLASSPATH=/vendor/etc/j72vm-video.dex /system/bin/app_process64 '
                       b'/system/bin ' + entry + b' j72t-vm-hevc || log -p e -t J72Video launch-failed"\n')
            print("VM HEVC release probe staged")
        if pcm_probe:
            probe = Path(pcm_probe).with_name("h4-pcm.dex")
            check(lights_probe and probe.is_absolute() and probe.is_file() and not probe.is_symlink()
                  and probe.stat().st_size < 65536, "Expected the H4 silent PCM probe")
            data = probe.read_bytes()
            expected_probe = ("e32b9f22df771ea50fe62912bb5975f178f66888c2049bfe3b8e936bdba2a268" if bounded_pcm
                              else "07c3b2126d5df911f3552176586fc3412de380c7fb074a3aa4ce5653729bebb0")
            if repeat_pcm:
                expected_probe = "1e2b2a4c30c4274d42ce5934fc870927575946a912645dd928b995e3c2f63e62"
            if stream_pcm:
                expected_probe = "60368418257cb13d418fd3d8dc58391395acca76ef406eed65fcd2d006c65b44"
                if active_pcm:
                    expected_probe = runpy.run_path(str(Path(__file__).with_name("check-h4-pcm.py")))["ACTIVE_PROBE"]
            elif pattern_pcm:
                expected_probe = "cb36a36e60d6e33859c997c36f1043fa581cb5d99086fbe7d2ed8017a6379c5b"
            check(digest(data) == expected_probe,
                  "Unexpected H4 PCM probe DEX")
            files.append(("/etc/j72vm-pcm.dex", data, "vendor_configs_file"))
            marker += (b'\non property:sys.boot_completed=1\n'
                       b'    exec_background u:r:shell:s0 shell shell log -- /system/bin/sh -c "'
                       b'sleep 37; CLASSPATH=/vendor/etc/j72vm-pcm.dex /system/bin/app_process64 '
                       b'/system/bin H4PcmProbe j72t-vm-pcm || log -p e -t J72PCM launch-failed"\n')
        if lights_probe:
            sample = Path(__file__).with_name("sample-h4-lights.sh").read_bytes().replace(b"\r\n", b"\n")
            check(digest(sample) == "83fe851da3405350661aa205ab9de5197d61fff36084eccba4704e5be24bd2c4",
                  "Unexpected VM backlight sampler")
            if volume_groups:
                light_script = sample
            else:
                files.append(("/etc/j72vm-lights.sh", sample, "vendor_configs_file"))
            marker += (b'\non property:sys.boot_completed=1\n'
                       b'    exec_background u:r:shell:s0 shell shell log readproc -- /system/bin/sh '
                       b'/vendor/etc/j72vm-lights.sh j72t-kvm-lights\n')
        if power_probe:
            sample = Path(__file__).with_name("sample-h4-power.sh").read_bytes().replace(b"\r\n", b"\n")
            check(digest(sample) == "0a8cce961a21545b7232155447c73d64545d06c675c2394b9ef362128785fe19",
                  "Unexpected VM power sampler")
            # The 128 MiB vendor has only 12 spare inodes. Share script storage
            # while retaining separate processes, groups and sampling schedules.
            if volume_groups:
                sample = (b'#!/system/bin/sh\ncase "$1" in\nj72t-kvm-lights)\n' + light_script
                          + b'\n;;\nj72t-kvm-power)\n' + sample + b'\n;;\n*) exit 2 ;;\nesac\n')
                if ui_sample:
                    script = Path(__file__).with_name("sample-h4-ui.sh").read_bytes().replace(b"\r\n", b"\n")
                    check(digest(script) == "be9729a04091ddbe4b6459c64e31d5ddc0a53aa30a625c816408d4d05ac5f1e6",
                          "Unexpected UI timing sampler")
                    branch = b'j72t-kvm-ui)\n' + script + b'\n;;\n'
                    sample = sample.replace(b'case "$1" in\n', b'case "$1" in\n' + branch, 1)
                    check(sample.count(branch) == 1, "Missing UI timing branch")
                    marker += (b'\non property:init.svc.surfaceflinger=running\n'
                               b'    exec_background u:r:shell:s0 shell shell readproc readtracefs -- '
                               b'/system/bin/sh /vendor/etc/j72vm-lights.sh j72t-kvm-ui\n')
                    print("VM SystemUI timing diagnostic requested")
                files.append(("/etc/j72vm-lights.sh", sample, "vendor_configs_file"))
                command = b"/vendor/etc/j72vm-lights.sh j72t-kvm-power"
            else:
                if sleep_audit:
                    audit = Path(__file__).with_name("sample-h4-sleep.sh").read_bytes().replace(b"\r\n", b"\n")
                    check(digest(audit) == "9cce4a0a7961a43a29d434674d429008ed63094a0685f49bcd4205e42e275529",
                          "Unexpected Android power log sampler")
                    sample += b"\n" + audit
                    print("VM Android sleep audit required")
                    print("VM Android compositor audit required")
                files.append(("/etc/j72vm-power.sh", sample, "vendor_configs_file"))
                command = b"/vendor/etc/j72vm-power.sh"
            groups_arg = b" log readproc" if sleep_audit else b" log"
            marker += (b'\non property:sys.boot_completed=1\n'
                       b'    exec_background u:r:shell:s0 shell shell' + groups_arg + b' -- /system/bin/sh ' + command + b'\n')
        if pacing == "trace":
            sample = Path(__file__).with_name("sample-h4-launch.sh").read_bytes().replace(b"\r\n", b"\n")
            check(digest(sample) == LAUNCH_SAMPLER, "Unexpected VM thread sampler")
            files.append(("/etc/j72vm-launch.sh", sample, "vendor_configs_file"))
            marker += (b'\non property:init.svc.surfaceflinger=running\n'
                       b'    exec_background u:r:shell:s0 shell shell readproc readtracefs -- '
                       b'/system/bin/sh /vendor/etc/j72vm-launch.sh\n')
            # logd compresses main in chunks one quarter of the ring size.
            # Keep a longer contiguous interval through the launcher callback.
            marker += (b'\non property:init.svc.surfaceflinger=running\n'
                       b'    exec_background u:r:shell:s0 shell shell log -- /system/bin/sh -c "'
                       b'logcat -b main -G 16777216 && logcat -b main -g | '
                       b"grep -F 'main: ring buffer is 16 MiB (' >/dev/null && "
                       b'setprop log.tag.TaskbarManager D && '
                       b'setprop log.tag.TouchInteractionService D && '
                       b'setprop log.looper.any.main.slow 150 && '
                       b'getprop log.looper.any.main.slow | grep -qx 150 && '
                       b'setprop debug.j72vm.looper confirmed || setprop debug.j72vm.looper failed"\n\n'
                       b'on property:debug.j72vm.looper=confirmed\n'
                       b'    write /dev/kmsg J72VM-looper-150\n\n'
                       b'on property:debug.j72vm.looper=failed\n'
                       b'    write /dev/kmsg J72VM-looper-error\n')
        if settings_probe:
            marker += (b'\non property:sys.boot_completed=1\n'
                       b'    exec_background u:r:shell:s0 shell shell -- /system/bin/sh -c "'
                       b'sleep 25; cmd package art dump com.android.settings | '
                       b"grep -F 'arm64: [status=speed] [reason=prebuilt] [primary-abi]' >/dev/null && "
                       b'setprop debug.j72vm.art confirmed || setprop debug.j72vm.art failed"\n\n'
                       b'on property:debug.j72vm.art=confirmed\n'
                       b'    write /dev/kmsg J72VM-settings-prebuilt\n\n'
                       b'on property:debug.j72vm.art=failed\n'
                       b'    write /dev/kmsg J72VM-settings-art-error\n')
        if app_art:
            # Verify the runtime's chosen compiler filter for every requested app.
            # Run the same commands and delay in the baseline/control guest.
            level = b"verify" if app_art == "baseline" else b"speed"
            packages = (b"com.android.providers.contacts", b"com.android.documentsui",
                        b"com.android.providers.downloads", b"com.android.externalstorage",
                        b"com.android.inputmethod.latin", b"com.android.networkstack",
                        b"com.android.settings.intelligence")
            commands = b"".join(
                b"cmd package art dump " + package + b" | grep -F 'arm64: [status=" + level +
                b"] [reason=prebuilt] [primary-abi]' >/dev/null && " for package in packages)
            marker += (b'\non property:sys.boot_completed=1\n'
                       b'    exec_background u:r:shell:s0 shell shell -- /system/bin/sh -c "'
                       b'sleep 62; ' + commands +
                       b'setprop debug.j72vm.apps confirmed || setprop debug.j72vm.apps failed"\n\n'
                       b'on property:debug.j72vm.apps=confirmed\n'
                       b'    write /dev/kmsg J72VM-apps-' + level + b'\n\n'
                       b'on property:debug.j72vm.apps=failed\n'
                       b'    write /dev/kmsg J72VM-apps-error\n')
        if fallback is not None or static_progress is not None:
            marker += (b'\non property:sys.boot_completed=1\n'
                       b'    exec_background u:r:shell:s0 shell shell -- /system/bin/sh -c "'
                       b'sleep 26; cmd overlay list --user 0 com.android.settings | '
                       b"grep -Fx '[x] org.j72t.vm.fallback' >/dev/null && "
                       b'setprop debug.j72vm.fallback confirmed || setprop debug.j72vm.fallback failed"\n\n'
                       b'on property:debug.j72vm.fallback=confirmed\n'
                       b'    write /dev/kmsg J72VM-fallback-enabled\n\n'
                       b'on property:debug.j72vm.fallback=failed\n'
                       b'    write /dev/kmsg J72VM-fallback-error\n')
        if cpu_trace:
            marker += (b'\non property:sys.boot_completed=1\n'
                       b'    exec_background u:r:shell:s0 shell shell readproc -- /system/bin/sh -c "'
                       b'top -b -H -n 7 -m 10 -d 2 -s 1 -o %CPU,NI,CMD:15,NAME 2>&1 | log -t J72VMCPU"\n')
        files.append(("/etc/init/j72vm-clock.rc", marker, "vendor_configs_file"))
    if display_donor:
        # Import only reviewed resources from the retained VM.
        pins = {
            "display": "358f2e5aa3e906c75741aa0e20c891eebca76cc31ee1b4548974adb87b477a15",
            "idle": "f356183e4ebd6e58fa905a81b8b0d755753998d09ac1f089185ace5509c4aba3",
            "minimum": "5393879342352bc700d88e6823db81fb4e75b2e7671016d25a9d5105712fe434",
        }
        if motion:
            pins["motion"] = "20dc610a646063645303f8d33b41490bd15a0a42400348d6af2052f8f2df76c6"
        if home:
            # SwiftShader task snapshot work runs in system_server. Avoid
            # requesting executable memory there. Preserve enforcing policy.
            pins["previews"] = "14361fa017155660c330aa08fd388f4b4ab9d393828aa092b07cc77b0d5d0939"
            # Default to the home screen on a fresh, credential-free guest.
            pins["home"] = "f089f03a62bcfae06777459ca3c798e84fa37fe60d42d5826f14569e03ed1485"
        check(b"/overlay/" not in run("debugfs", "-R", "ls -p /", image),
              "Existing VM overlays")
        cmds += ["mkdir /overlay", "sif /overlay mode 040755",
                 "ea_set -f vendor_overlay_file /overlay security.selinux"]
        if fallback is not None:
            overlay = Path(fallback)
            check(overlay.is_file() and not overlay.is_symlink(), "Expected fallback APK")
            payload = overlay.read_bytes()
            check(digest(payload) == "11d2303be7084d20459a6e73f455f92a4daa4dea9b6db63c66fd95d4cd283be8",
                  "Unexpected fallback APK")
            files.append(("/overlay/J72tVmfallback.apk", payload, "vendor_overlay_file"))
        if static_progress is not None:
            files.append(("/overlay/J72tVmfallback.apk", progress_apk, "vendor_overlay_file"))
            print("VM only: verified static startup layout")
        for suffix, expected in pins.items():
            path = f"/overlay/J72tVm{suffix}.apk"
            source = Path(display_donor)
            apk = ((source / Path(path).name).read_bytes() if source.is_dir()
                   else read(path, source))
            check(digest(apk) == expected, "Unexpected display overlay")
            files.append((path, apk, "vendor_overlay_file"))
    for path, data, context in files:
        name = Path(path).name
        check(not Path(name).exists() and not Path(name).is_symlink(), "Occupied guest scratch name")
        Path(name).write_bytes(data)
        Path(context).write_bytes(f"u:object_r:{context}:s0\0".encode())
        cmds += [f"write {name} {path}", f"sif {path} mode 0100644", f"sif {path} uid 0",
                 f"sif {path} gid 0", f"ea_set -f {context} {path} security.selinux"]
    Path("display.commands").write_text("\n".join(cmds) + "\n")
    run("debugfs", "-w", "-f", "display.commands", image)
    image.chmod(0o400)
    run("e2fsck", "-fn", image)
    if bounded_pcm:
        package = Path(pcm_probe).with_name("h4-audio.apex")
        check(package.is_file() and not package.is_symlink() and package.stat().st_size < 24 << 20,
              "Expected private bounded audio archive")
        replacement = package.read_bytes()
        mode = "RESUMED" if resume_pcm else "CLOCKED" if clock_pcm else "BOUNDED"
        audio_pin = audio["REPRIME" if reprime_pcm else "STEADY" if steady_pcm else "SUBMITTED" if submitted_pcm else mode]
        check(digest(replacement) == audio_pin, "Unrecognized bounded audio archive")
        audio["images"]["update"](image, audio["APEX"], "vendor_apex_file", audio["OLD"],
                                    lambda _: replacement)
        original[audio["APEX"]] = audio_pin
        # The primary stream sends a full 4096-frame burst. Leave room
        # for the next burst while the first drains on the virtual card.
        prop = "/build.prop"
        source = read(prop)
        end = b"# end of file\n"
        key = b"ro.hardware.audio.tinyalsa.period_size_multiplier"
        count = b"ro.hardware.audio.tinyalsa.period_count"
        check(source.endswith(end) and key not in source and count not in source,
              "Unexpected tablet PCM settings")
        # With half-buffer autostart the two-burst version starts on
        # the first write. Prime two whole bursts for streaming and
        # report each half burst so the virtual sink can wake sooner.
        # The shorter ring keeps the 2048-frame period. The fine profile
        # retains four bursts and reports each quarter burst instead.
        # With five bursts a half-full start needs a third complete
        # write. Keep the 1024-frame callback cadence unchanged.
        multiplier = {"1": 3, "reserve": 6 if six_burst else 5}.get(dma_pcm, 4) if stream_pcm else 2
        periods = multiplier * (4 if dma_pcm in ("fine", "reserve") else 2)
        settings = key + f"={multiplier}\n".encode()
        if stream_pcm:
            settings += count + f"={periods}\n".encode()
        if sf_phase is not None:
            phase_key = b"ro.surface_flinger.vsync_sf_event_phase_offset_ns"
            check(phase_key not in source and b"debug.sf.use_phase_offsets_as_durations" not in source,
                  "Conflicting phase configuration")
            settings += phase_key + b"=" + sf_phase.encode() + b"000000\n"
            print("VM SF phase ms requested", sf_phase)
        if tour_trace is not None:
            trace_key = b"debug.sf.enable_transaction_tracing"
            check(trace_key not in source, "Conflicting transaction trace property")
            settings += trace_key + b"=" + tour_trace.encode() + b"\n"
            print("VM SF transaction trace requested", tour_trace)
        if hwc_predict is not None:
            key_hwc = b"debug.sf.predict_hwc_composition_strategy"
            check(key_hwc not in source, "Conflicting HWC prediction property")
            settings += key_hwc + b"=" + hwc_predict.encode() + b"\n"
            print("VM HWC prediction requested", hwc_predict)
        if cache_trial:
            check(b"debug.sf.enable_layer_caching" not in source, "Conflicting layer cache property")
            settings += b"debug.sf.enable_layer_caching=" + value + b"\n"
            print("VM SurfaceFlinger layer cache requested", value.decode())
        updated = source[:-len(end)] + settings + end
        audio["images"]["update"](image, prop, "vendor_file", original[prop],
                                    lambda _: updated, mode="0600")
        original[prop] = digest(updated)
    if pcm_probe and not bound_pcm:
        package = Path(pcm_probe).with_name("h4-audio.apex")
        audio = runpy.run_path(str(Path(__file__).with_name("build-h4-pcm-apex.py")))
        check(package.is_file() and not package.is_symlink() and package.stat().st_size < 24 << 20,
              "Expected private H4 VM audio archive")
        replacement = package.read_bytes()
        check(digest(replacement) == audio["NEW"], "Unrecognized paced audio archive")
        audio["images"]["update"](image, audio["APEX"], "vendor_apex_file", audio["OLD"],
                                    lambda _: replacement)
        print("VM silent PCM paced APEX verified")
        if format_service:
            path = "/bin/hw/android.hardware.graphics.allocator-service.minigbm"
            binary = Path(format_service)
            check(binary.is_absolute() and binary.is_file() and not binary.is_symlink()
                  and binary.stat().st_size <= 128 << 10, "Expected H4 allocator service")
            service = binary.read_bytes()
            check(original[path] == "61469b590e25199d26125632cdb1152dcbadd759512062ca5299b5943e28cd3e"
                  and digest(service) == "08c0c1e9f33018327b3757307eab69faff583d5cbac37f5c553a1cffb556e0a5",
                  "Unexpected H4 allocator service pair")
            audio["images"]["update"](image, path, "hal_graphics_allocator_default_exec",
                                       original[path], lambda _: service, mode="0755")
            original[path] = digest(service)
            print("VM H4 format service verified")
        if composer:
            path = "/bin/hw/android.hardware.composer.hwc3-service.drm"
            binary = Path(composer)
            check(binary.is_absolute() and not binary.is_symlink() and binary.is_file()
                  and binary.stat().st_size < 512 << 10, "Expected private VM composer")
            payload = binary.read_bytes()
            check(original[path] == "fddd5330d3deec37c995763a817a72cf88ef152635600c4a88273549e40884a8"
                  and digest(payload) == "ce79a2c19b9588dfc0b8341dfdcc6f3453ec133746d6ab576972d35a388a5221",
                  "Unexpected H4 composer pair")
            audio["images"]["update"](image, path, "hal_graphics_composer_default_exec",
                                       original[path], lambda _: payload, mode="0755")
            original[path] = digest(payload)
            print("VM H4 composer replacement verified")
        # H4 targets 202504. Its framework manifest limits the HIDL
        # software store to level 8, but HalSelection defaults to HIDL.
        prop = "/build.prop"
        pin_props = "95d615784d559b1fea069665277850ba82a26117bccc4bd15f992b347596d17d"
        source = read(prop)
        check(original[prop] == pin_props and source.endswith(b"# end of file\n")
              and b"media.c2.hal.selection" not in source, "Unexpected H4 codec settings")
        settings = b"media.c2.hal.selection=aidl\n"
        if sf_overlap:
            check(b"debug.sf.enable_gl_backpressure" not in source, "Conflicting SurfaceFlinger setting")
            settings += b"debug.sf.enable_gl_backpressure=false\n"
            print("VM SurfaceFlinger overlap required")
        updated = source[:-len(b"# end of file\n")] + settings + b"# end of file\n"
        audio["images"]["update"](image, prop, "vendor_file", pin_props, lambda _: updated, mode="0600")
        original[prop] = digest(updated)
        print("VM selected AIDL Codec2 software store")
    compiled = b"/precompiled_sepolicy/" in run("debugfs", "-R", "ls -p /etc/selinux", image)
    check(compiled == packaged, "Unexpected compiled VM policy state")
    if packaged:
        check(all(digest(read(path)) == pin for path, pin in original.items()),
              "Packaged graphics, policy or properties changed")
        if bounded_pcm:
            print("VM silent PCM bounded APEX verified", audio_pin)
            print("VM silent PCM period multiplier verified", multiplier)
            if stream_pcm:
                print("VM silent PCM period count verified", periods)
                if dma_pcm:
                    driver = "05824c482999cc2c861d1d20933274d19dc7daeb57895232e3c09b9b5bc62dfa"
                    if timing_pcm:
                        driver = runpy.run_path(str(Path(__file__).with_name("check-h4-pcm.py")))["TIMING_MODULE"]
                    print("VM silent PCM DMA required", driver)
                print("VM silent PCM continuous stream required", expected_probe)
            elif pattern_pcm:
                print("VM silent PCM stereo markers required", expected_probe)
            elif repeat_pcm:
                print("VM silent PCM repeated playback required", expected_probe)
        elif bound_pcm:
            print("VM silent PCM original APEX verified")
        elif tap:
            print(f"VM tap {tap} original audio APEX verified")
        print("PASS H4 conversion driver, companion graphics, policy and property digests"
              if dual_driver or ui_driver else "PASS packaged graphics, policy and property digests")
    for path, data, context in files:
        check(read(path) == data, f"Guest readback mismatch at {path}")
        run("debugfs", "-R", f"ea_get -f {context}.check {path} security.selinux", image)
        check(Path(context + ".check").read_bytes() == Path(context).read_bytes(), "Bad guest label")
    if volume_groups:
        print("VM explicit engine volume groups staged")
    check(all(not read(path) for path in unsupported), "Unexpected VM Bluetooth hardware")
    if wake_policy:
        print("VM H4 four wakeup labels verified")
        if input_policy:
            print("VM H4 two HID country labels verified")
    if yv12:
        print("VM H4 YV12 allocator verified")
        if fp16 or layer_probe:
            print("VM H4 FP16 client allocator verified")
        if layer_probe:
            print("VM H4 RGB10_A2 windows required")
    return manifest.replace(pin.encode(), digest(image.read_bytes()).encode())
