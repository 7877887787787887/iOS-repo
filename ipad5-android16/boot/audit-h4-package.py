"""Verify a private H4 launch package. All extraction is into an empty RAM directory."""
import collections
import gzip
import io
import os
from pathlib import Path
import re
import runpy
import shutil
import struct
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile

HERE = Path(__file__).resolve().parent
d = runpy.run_path(str(HERE / "bind-h4-dual.py"))
require, c = d["require"], d["c"]


def cmd(*args):
    return subprocess.run(args, capture_output=True, check=True).stdout.decode()


def check_dual_boot_arguments(raw):
    try:
        args = raw.decode("ascii").split()
    except (AttributeError, UnicodeDecodeError) as exc:
        raise ValueError("Invalid boot arguments") from exc
    for key, expected in (("nr_cpus", "2"), ("j72t_return", "420-dual")):
        values = [x.split("=", 1)[1] for x in args if x.startswith(key + "=")]
        require(values == [expected], "Wrong or duplicate " + key)
    require(not any(x == "maxcpus" or x.startswith("maxcpus=") for x in args),
            "Unexpected maxcpus restriction")
    print("PASS two-core boot arguments and timed recovery selection")


def extract(image, dest):
    dest.mkdir()
    p = subprocess.run(["debugfs", "-R", f"rdump / {dest}", image], capture_output=True,
                       check=True, text=True, env={**os.environ, "LC_ALL": "C"})
    for line in (p.stdout + p.stderr).splitlines():
        require(line.startswith("debugfs ") or re.match(
                r"^(rdump|dump_file): Operation not permitted while changing ownership of ", line),
                "Incomplete readback: " + line[:140])


def verify_archive(path):
    with zipfile.ZipFile(path) as z:
        require(len(z.namelist()) == len(set(z.namelist())), "Duplicate archive entry " + path.name)
        require(z.testzip() is None, "Bad archive " + path.name)
        if path.suffix == ".capex":
            with zipfile.ZipFile(io.BytesIO(z.read("original_apex"))) as inner:
                require(inner.testzip() is None and "apex_payload.img" in inner.namelist()
                        and "apex_manifest.pb" in inner.namelist(), "Bad inner APEX " + path.name)
        if path.suffix == ".apex":
            require({"apex_manifest.pb", "apex_payload.img"} <= set(z.namelist()), "Bad APEX " + path.name)
        if path.suffix == ".apk":
            require("AndroidManifest.xml" in z.namelist(), "No APK manifest " + path.name)


def apk_libraries(path, target):
    libs = []
    with zipfile.ZipFile(path) as z:
        for item in z.infolist():
            if not item.filename.startswith("lib/") or not item.filename.endswith(".so"):
                continue
            if item.filename.startswith("lib/armeabi-v7a/"):
                counterpart = item.filename.replace("lib/armeabi-v7a/", "lib/arm64-v8a/", 1)
                with z.open(item) as stream:
                    header = stream.read(20)
                require(counterpart in z.namelist() and header[:6] == b"\x7fELF\x01\x01"
                        and header[18:20] == b"\x28\x00", "Missing ARM64 counterpart in " + path.name)
                print("Additional ARM32 ABI with matching ARM64 entry", path.name, Path(item.filename).name)
                continue
            require(re.fullmatch(r"lib/arm64-v8a/[\w.+-]+\.so", item.filename),
                    "Unexpected embedded ABI or path in " + path.name)
            target.mkdir(exist_ok=True)
            output = target / Path(item.filename).name
            with output.open("xb") as f:
                f.write(z.read(item))
            require(elf(output), "Bad native library inside " + path.name)
            libs.append(output)
    return libs


def mount_name(manifest):
    # These pinned APEX manifests start with protobuf field 1, a short name.
    require(len(manifest) > 2 and manifest[0] == 10 and 0 < manifest[1] < 128 and
            2 + manifest[1] <= len(manifest), "Invalid APEX name field")
    name = manifest[2:2 + manifest[1]].decode("ascii")
    require(re.fullmatch(r"[A-Za-z0-9_]+(?:\.[A-Za-z0-9_]+)+", name), "Invalid APEX name")
    return name


def verify_payload(image, key, avb):
    handler = avb["ImageHandler"](str(image), read_only=True)
    footer, header, descriptors, _ = avb["Avb"]()._parse_image(handler)
    require(footer and header.algorithm_type and key and len(key) == header.public_key_size,
            "Missing signed APEX key")
    handler.seek(footer.vbmeta_offset + header.SIZE + header.authentication_data_block_size
                 + header.public_key_offset)
    require(handler.read(len(key)) == key, "Embedded APEX key mismatch")
    trees = [d for d in descriptors if isinstance(d, avb["AvbHashtreeDescriptor"])]
    require(len(trees) == 1 and trees[0].root_digest and not trees[0].partition_name,
            "Missing APEX root digest")
    cmd(sys.executable, "-I", "-B", avb["__file__"], "verify_image", "--image", image)


def unpack_apex(path, directory, avb, originals):
    with zipfile.ZipFile(path) as z:
        name = mount_name(z.read("apex_manifest.pb"))
        if path.suffix == ".capex":
            original = originals / (name + ".apex")
            original.write_bytes(z.read("original_apex"))
            with zipfile.ZipFile(original) as inner:
                require(mount_name(inner.read("apex_manifest.pb")) == name, "CAPEX name mismatch")
                require(len(inner.namelist()) == len(set(inner.namelist())), "Duplicate inner APEX entry")
                key = inner.read("apex_pubkey")
                require(key == z.read("apex_pubkey"), "CAPEX key mismatch")
                payload = inner.read("apex_payload.img")
        else:
            key = z.read("apex_pubkey")
            payload = z.read("apex_payload.img")
    dest = directory / name
    with tempfile.NamedTemporaryFile(dir=directory) as image:
        image.write(payload)
        image.flush()
        verify_payload(Path(image.name), key, avb)
        extract(Path(image.name), dest)
    require(any(dest.iterdir()), "No APEX contents " + path.name)
    require(mount_name((dest / "apex_manifest.pb").read_bytes()) == name, "Payload manifest mismatch")
    return dest


def links(root):
    # Build a guest-only namespace. Never dereference guest links on the host.
    entries = {}
    for tree, prefix in (("system", "/"), ("vendor", "/vendor"), ("apex", "/apex")):
        folder = root / tree
        entries[prefix] = None
        for path in folder.rglob("*"):
            guest = prefix.rstrip("/") + "/" + str(path.relative_to(folder))
            entries[guest] = os.readlink(path) if path.is_symlink() else None
    expected = {
        "/adb_keys": "/product/etc/security/adb_keys",
        "/bugreports": "/data/user_de/0/com.android.shell/files/bugreports",
        "/cache": "/data/cache",
        "/d": "/sys/kernel/debug",
        "/sdcard": "/storage/self/primary",
        "/system/bin/hwservicemanager": "/system/system_ext/bin/hwservicemanager",
        "/odm_dlkm/etc": "/odm/odm_dlkm/etc",
    }
    for child in "app bin firmware framework lib lib64 overlay priv-app usr".split():
        expected["/odm/" + child] = "/vendor/odm/" + child
    count = 0
    absent = {}
    for source, target in sorted(entries.items()):
        if target is None:
            continue
        count += 1
        pending = source.split("/")
        parts = []
        hops = 0
        while pending:
            piece = pending.pop(0)
            if piece in ("", "."):
                continue
            if piece == "..":
                if parts:
                    parts.pop()
                continue
            current = "/" + "/".join(parts + [piece])
            if current not in entries:
                require(expected.get(source) == target, "Unresolved link " + source + " to " + target)
                absent[source] = (target, current)
                break
            destination = entries[current]
            if destination is None:
                parts.append(piece)
                continue
            hops += 1
            require(hops <= 40, "Link loop " + source)
            if destination.startswith("/"):
                parts.clear()
            pending = destination.split("/") + pending
    for source, (target, missing) in absent.items():
        print("OPTIONAL/RUNTIME", source, "->", target, "first missing path", missing)
    print("Guest links", count, "resolved", count - len(absent), "runtime or optional targets absent", len(absent))
    return absent


def hardware_services(vendor, packages):
    services = set()
    fragments = list((vendor / "etc/vintf/manifest").glob("*.xml"))
    for package in packages:
        fragments.extend((package / "etc/vintf").rglob("*.xml"))
        for rc in (package / "etc").glob("*.rc"):
            for name, executable in re.findall(r"^service\s+(\S+)\s+(\S+)", rc.read_text(), re.M):
                prefix = "/apex/" + package.name + "/bin/"
                require(executable.startswith(prefix) and name not in services, "Invalid APEX service " + name)
                path = (package / "bin" / executable[len(prefix):]).resolve(strict=True)
                require(path.is_relative_to(package) and path.stat().st_mode & 0o111 and elf(path),
                        "Invalid APEX executable " + name)
                services.add(name)
    interfaces = set()
    for fragment in fragments:
        for hal in ET.parse(fragment).findall("hal"):
            require(hal.get("format") != "hidl", "Review HIDL compatibility before accepting missing manager")
            for fq in hal.findall("fqname"):
                interfaces.add((hal.findtext("name"), fq.text))
    for name, api in (("graphics.composer3", "IComposer"), ("graphics.allocator", "IAllocator"),
                      ("sensors", "ISensors"), ("health", "IHealth"), ("power", "IPower"),
                      ("light", "ILights"), ("bluetooth", "IBluetoothHci"), ("wifi", "IWifi"),
                      ("wifi.supplicant", "ISupplicant"), ("wifi.hostapd", "IHostapd"),
                      ("security.keymint", "IKeyMintDevice"), ("gatekeeper", "IGatekeeper"),
                      ("audio.core", "IModule"), ("audio.effect", "IFactory")):
        require(("android.hardware." + name, api + "/default") in interfaces, "Missing HAL " + name)
    print("PASS vendor VINTF fragments", len(fragments), "interfaces", len(interfaces),
          "vendor APEX service paths", len(services))


def graphics_symbols(report):
    versions = {}
    provider = None
    for line in report.splitlines():
        if " File: " in line:
            provider = line.split(" File: ")[1].split()[0]
        elif " Name: " in line and " Version: " in line:
            versions[line.split()[-1]] = provider
    imports, exports = set(), set()
    for line in report.splitlines():
        # GNU readelf prints Bionic indirect functions with a multi-word type.
        row = re.sub(r"<OS specific>:\s*10\b", "IFUNC", line).split()
        if len(row) < 8 or row[4] not in ("GLOBAL", "WEAK") or row[5] not in ("DEFAULT", "PROTECTED"):
            continue
        name = row[7]
        if row[6] == "UND":
            if row[4] == "WEAK":
                continue
            source = None
            if "@" in name:
                source = versions.get(row[-1].strip("()"))
                require(source, "Missing symbol version provider " + name)
            imports.add((source, name))
        else:
            exports.add(name.replace("@@", "@"))
            if "@" not in name:
                exports.add(name + "@")  # Unversioned global, distinct from a default version.
            if "@@" in name:
                exports.add(name.split("@")[0])
    return imports, exports


def provides(libraries, source, name):
    if not source:
        return any(name in symbols for symbols, _ in libraries.values())
    # Bionic find_verdef_version_index uses kVersymGlobal if the requested
    # node is absent. A different default version cannot fill this role.
    symbols, definitions = libraries.get(source, (set(), set()))
    base, version = name.split("@", 1)
    return name in symbols or (version not in definitions and base + "@" in symbols)


def graphics_imports(root):
    system = root / "system/system/lib64"
    vendor = root / "vendor/lib64"
    runtime = root / "apex/com.android.runtime/lib64/bionic"
    cache = {}
    for path in (vendor / "hw/vulkan.j72s.so", vendor / "hw/vulkan.pastel.so",
                 vendor / "hw/mapper.minigbm.so", vendor / "hw/gralloc.default.so",
                 vendor / "libminigbm_gralloc.so", vendor / "libminigbm_gralloc4_utils.so",
                 vendor / "libdrm.so",
                 system / "libvulkan.so", system / "libEGL_angle.so",
                 system / "libGLESv2_angle.so", system / "libGLESv1_CM_angle.so"):
        report = cmd("readelf", "-WdV", "--dyn-syms", path)
        imports, exports = graphics_symbols(report)
        require(imports and exports, "Missing graphics symbols " + path.name)
        if path.name in ("vulkan.j72s.so", "vulkan.pastel.so"):
            require("HMI" in exports and re.search(r"\b248\s+OBJECT\s+GLOBAL\s+DEFAULT\s+\d+\s+HMI$", report, re.M),
                    "Missing Vulkan HAL module " + path.name)
        libraries = {}
        for dep in re.findall(r"\(NEEDED\).*?\[(.*?)\]", report):
            require(Path(dep).name == dep, "Invalid graphics dependency")
            dirs = (vendor, system, runtime) if path.is_relative_to(vendor) else (system, runtime)
            lib = next((p for folder in dirs if not (p := folder / dep).is_symlink() and p.is_file()), None)
            require(lib, "Missing graphics provider " + dep)
            if lib not in cache:
                details = cmd("readelf", "-WV", "--dyn-syms", lib)
                definitions = set(re.findall(r"Index:\s+\d+\s+Cnt:\s+\d+\s+Name:\s+(\S+)", details))
                cache[lib] = graphics_symbols(details)[1], definitions
            libraries[dep] = cache[lib]
        missing = sorted(name for source, name in imports if not provides(libraries, source, name))
        require(not missing, f"{path.name} unresolved graphics imports {missing[:5]}")
        print("PASS direct graphics imports", path.name, len(imports))


def dependencies(root, paths, embedded):
    providers = {p.name for p in paths if p.name.endswith(".so")}
    missing = collections.defaultdict(list)
    total = loads = 0
    incompatible = []
    for p in [*paths, *embedded]:
        dynamic = cmd("readelf", "-ldW", p)
        for line in dynamic.splitlines():
            values = line.split()
            if not values or values[0] != "LOAD":
                continue
            loads += 1
            off, va, align = (int(values[i], 16) for i in (1, 2, -1))
            if align < 16384 or (va - off) % 16384:
                incompatible.append(str(p.relative_to(root)))
        for name in re.findall(r"\(NEEDED\).*?\[(.*?)\]", dynamic):
            total += 1
            if name not in providers and not (p in embedded and name in embedded[p]):
                missing[name].append(str(p.relative_to(root)))
    for name, users in sorted(missing.items()):
        print("Missing provider", name, len(users), "first consumer", users[0])
    require(total > 0 and not missing, "Unresolved ELF library filenames")
    print("PASS ELF dependency names", total, "references across", len(paths) + len(embedded), "ARM64 files")
    if incompatible:
        print("Review 16 KiB mappings", len(set(incompatible)), sorted(set(incompatible))[:15])
    require(loads and not incompatible, "Incompatible page alignment")
    print("PASS 16 KiB segment alignment", loads)


def elf(path, *, bpf=False):
    with path.open("rb") as f:
        header = f.read(64)
    if not bpf and not header.startswith(b"\x7fELF"):
        return False
    require(len(header) == 64 and header[:6] == b"\x7fELF\x02\x01" and
            struct.unpack_from("<H", header, 18)[0] == (247 if bpf else 183),
            "Unexpected ELF architecture " + path.name)
    return True


def modules(folder):
    files = {p.name for p in folder.glob("*.ko")}
    index = {}
    for row in (folder / "modules.dep").read_text().splitlines():
        src, deps = row.split(":")
        paths = [src, *deps.split()]
        require(all(p == "/vendor/lib/modules/" + Path(p).name and Path(p).name in files for p in paths),
                "Missing vendor dependency " + row)
        require(Path(src).name not in index, "Duplicate module row")
        index[Path(src).name] = {Path(p).name for p in deps.split()}
    require(set(index) == files, "Unindexed module")
    roots = (folder / "modules.load").read_text().split()
    require(len(roots) == len(set(roots)) and set(roots) <= files, "Bad modules.load")
    visited = set()

    def visit(name, stack):
        require(name not in stack, "Driver cycle " + name)
        if name not in visited:
            for dep in index[name]:
                visit(dep, stack | {name})
            visited.add(name)

    for name in roots:
        visit(name, set())
    for name in sorted(files):
        path = folder / name
        require(cmd("modinfo", "-F", "vermagic", path).split()[0] == "7.3.0-rc1-j72t-android-dev16k",
                "Wrong module release " + name)
        direct = set(cmd("modinfo", "-F", "depends", path).strip().split(",")) - {""}
        known = {Path(p).stem.replace("-", "_") for p in index[name]}
        require({x.replace("-", "_") for x in direct} <= known, "Missing modinfo dependency " + name)
    require({"apple_z2.ko", "powervr.ko", "brcmfmac.ko", "brcmfmac-wcc.ko", "snd-soc-cs42l81.ko", "hci_uart.ko"} <= visited,
            "Missing J72t load targets")
    print("PASS modules indexed", len(files), "load targets", len(roots), "reachable", len(visited))
    require(files == visited, "Modules outside load closure")


def check_firmware_pair(kernel, folder):
    # Linker symbols from fw-h4-dual1/build/System.map apply only to
    # this compressed kernel. A rebuilt kernel requires its own map.
    require(d["sha"](kernel) == "7325b5681056368d4bbca65af459992f832ad65a77fd30cc8516c45f9393c0b1",
            "Unknown H4 kernel firmware layout")
    fw = runpy.run_path(str(HERE / "verify-builtin-firmware.py"))
    data = fw["inputs"](folder)
    base = 0xffff800080000000
    fw["verify"](data, gzip.decompress(kernel),
                 {"_text": base, "__start_builtin_fw": base + 0x14cc6e0,
                  "__end_builtin_fw": base + 0x14cc8d8})
    print("PASS vendor files match embedded H4 firmware", len(data))


def check_wifi_config(vendor):
    configs = list((vendor / "etc/wifi/vendor_hals").glob("*.xml"))
    require(len(configs) == 1 and not configs[0].is_symlink(), "Expected one Wi-Fi HAL selection")
    selection = ET.parse(configs[0]).getroot()
    library = "/vendor/lib64/libwifi-hal-j72s.so"
    require(selection.tag == "WifiVendorHal" and selection.get("version") == "1"
            and [p.text for p in selection.findall("primary")] == ["1"]
            and [p.text for p in selection.findall("path")] == [library], "Wrong primary Wi-Fi HAL")
    path = vendor / library.removeprefix("/vendor/")
    require(not path.is_symlink() and path.is_file() and path.resolve().is_relative_to(vendor.resolve()),
            "Missing Wi-Fi HAL library")
    exports = cmd("readelf", "--dyn-syms", "--wide", path)
    require(re.search(r"\bFUNC\s+GLOBAL\s+DEFAULT\s+\d+\s+init_wifi_vendor_hal_func_table(?:@\S+)?$",
                      exports, re.M), "Missing Wi-Fi HAL factory export")
    for rc, service, binary, api in (
        ("android.hardware.wifi-service", "vendor.wifi_hal_legacy", "android.hardware.wifi-service", "wifi.IWifi"),
        ("android.hardware.wifi.supplicant-service", "wpa_supplicant", "wpa_supplicant", "wifi.supplicant.ISupplicant"),
        ("hostapd.android", "hostapd", "hostapd", "wifi.hostapd.IHostapd"),
    ):
        lines = (vendor / "etc/init" / (rc + ".rc")).read_text().splitlines()
        starts = [i for i, line in enumerate(lines) if line.split()[:3] ==
                  ["service", service, "/vendor/bin/hw/" + binary]]
        require(len(starts) == 1, "Missing Wi-Fi service " + service)
        interfaces = []
        for line in lines[starts[0]+1:]:
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            if not line[0].isspace():
                break
            if line.split()[0] == "interface":
                interfaces.append(line.split())
        require(interfaces == [["interface", "aidl", "android.hardware." + api + "/default"]],
                "Wrong Wi-Fi interface " + service)


def check_wifi(root, blob):
    vendor = root / "vendor"
    node = cmd("fdtget", blob, "/aliases", "wifi0").strip()
    require(node == "/soc/pcie@610000000/pci@1,0/wifi@0,0"
            and cmd("fdtget", blob, node, "compatible").strip() == "pci14e4,43dc"
            and cmd("fdtget", blob, node, "brcm,board-type").strip() == "apple,fearb",
            "Wrong J72t Wi-Fi PCI device or firmware board type")
    for branch in (node, *map(str, Path(node).parents)):
        require(cmd("fdtget", "-d", "okay", blob, branch, "status").strip() in ("okay", "ok"),
                "Disabled Wi-Fi path " + branch)
    aliases = cmd("modinfo", "-F", "alias", vendor / "lib/modules/brcmfmac.ko").split()
    require("pci:v000014E4d000043DCsv*sd*bc02sc80i*" in aliases, "Missing BCM4355 PCI alias")
    check_wifi_config(vendor)
    features = ET.parse(vendor / "etc/permissions/android.hardware.wifi.xml")
    require(any(x.get("name") == "android.hardware.wifi" for x in features.findall("feature"))
            and (root / "system/system/apex/com.android.wifi.capex").is_file(),
            "Missing Wi-Fi feature or framework package")
    print("PASS J72t BCM4355 PCI path, primary HAL, supplicant, hostapd and Wi-Fi framework")


def check_graphics_properties(root):
    # This H4 pair uses SwiftShader via ANGLE. Direct Skia Vulkan aborts
    # during RenderEngine startup on this driver (missing SYNC_FD support).
    system = "system/system/build.prop"
    vendor = "vendor/build.prop"
    expected = {
        "debug.renderengine.backend": (system, "skiaglthreaded"),
        "debug.hwui.renderer": (system, "skiagl"),
        "service.sf.prime_shader_cache": (system, "0"),
        "ro.hardware.vulkan": (vendor, "pastel"),
        "ro.hardware.egl": (vendor, "angle"),
    }
    found = collections.defaultdict(list)
    for name in (system, vendor, "system/system/etc/prop.default", "system/system/etc/build.prop",
                 "system/system/product/etc/build.prop", "system/system/system_ext/etc/build.prop",
                 "vendor/etc/build.prop", "vendor/odm/etc/build.prop", "vendor/default.prop"):
        path = root / name
        if not path.exists() and name not in (system, vendor):
            continue
        require(not path.is_symlink() and path.is_file() and path.resolve().is_relative_to(root.resolve()),
                "Invalid graphics property source " + name)
        for line in path.read_text().splitlines():
            key, eq, value = line.partition("=")
            if eq and key.strip() in expected:
                found[key.strip()].append((name, value.strip()))
    for key, assignment in expected.items():
        require(found[key] == [assignment], "Missing, duplicate or incompatible H4 property " + key)
    print("PASS H4 threaded SkiaGL, HWUI GL, shader startup and ANGLE with SwiftShader")


def inspect(root, initrd, prebuilts, *, extra_overlays=0):
    system, vendor = root / "system/system", root / "vendor"
    props = (vendor / "build.prop").read_text().splitlines()
    for prop in ("ro.product.vendor.device=j72t-port", "ro.board.platform=s8003",
                 "ro.zygote=zygote64", "ro.vendor.product.cpu.abilist=arm64-v8a",
                 "ro.vendor.build.version.sdk=36"):
        require([s for s in props if s.startswith(prop.split("=")[0] + "=")] == [prop], "Wrong " + prop)
    check_graphics_properties(root)
    require((vendor / "etc/fstab.j72t").read_bytes().splitlines() == initrd["fstab.j72t"].splitlines(),
            "First-stage fstab mismatch")
    for rel in ("bin/init", "bin/servicemanager", "bin/app_process64", "bin/surfaceflinger",
                "bin/bootanimation", "bin/vold"):
        require(elf(system / rel), "Invalid " + rel)
    for rel in ("framework/framework.jar", "framework/services.jar", "framework/framework-res.apk",
                "system_ext/priv-app/Launcher3QuickStep/Launcher3QuickStep.apk",
                "system_ext/priv-app/SystemUI/SystemUI.apk", "system_ext/priv-app/Settings/Settings.apk",
                "product/media/bootanimation.zip", "etc/init/hw/init.zygote64.rc"):
        require((system / rel).stat().st_size > 0, "Empty " + rel)
    for rel in ("lib64/hw/vulkan.pastel.so", "lib64/hw/vulkan.j72s.so", "lib64/libminigbm_gralloc.so",
                "etc/selinux/precompiled_sepolicy", "firmware/apple/j72t-fwstart.z2fw",
                "firmware/apple/gfx-s8003.bin", "firmware/apple/aop-ipad6f.bin",
                "firmware/brcm/brcmfmac4355-pcie.apple,fearb.bin"):
        require((vendor / rel).stat().st_size > 0, "Missing vendor " + rel)
    active = (vendor / "etc/boringssl_self_test.zygote64.rc").read_text()
    require("exec_start boringssl_self_test64_vendor" in active and "self_test32" not in active,
            "Unexpected vendor self-test selection")
    count = 0
    for rc in (vendor / "etc/init").glob("*.rc"):
        for name, exe in re.findall(r"^service\s+(\S+)\s+(\S+)", rc.read_text(), re.M):
            if name == "boringssl_self_test32_vendor":
                continue
            target = (root / exe.lstrip("/")).resolve(strict=True)
            require(exe.startswith("/vendor/bin/") and target.is_relative_to(vendor)
                    and target.stat().st_mode & 0o111 and elf(target), "Invalid service " + name)
            count += 1
    print("PASS board, first-stage mounts, framework, firmware paths and vendor service targets", count)
    modules(vendor / "lib/modules")
    counts = collections.Counter()
    paths = []
    apps = []
    embedded = {}
    apex = root / "apex"
    apex.mkdir()
    hardware = []
    originals = root / "originals"
    originals.mkdir()
    avb = runpy.run_path(str(prebuilts.parent / "external/avb/avbtool.py"))
    for partition in (system, vendor):
        for p in sorted((partition / "apex").glob("*")):
            if p.suffix in (".apex", ".capex"):
                dest = unpack_apex(p, apex, avb, originals)
                if partition == vendor:
                    hardware.append(dest)
    print("PASS APEX payload signatures, keys and hash trees", len(list(apex.iterdir())))
    for name in ("framework-wifi.jar", "service-wifi.jar"):
        require((apex / "com.android.wifi/javalib" / name).is_file(), "Missing " + name)
    graphics_imports(root)
    hardware_services(vendor, hardware)
    links(root)
    require(elf(apex / "com.android.runtime/bin/linker64"), "No ARM64 linker")
    bpf_roots = tuple(base / "etc/bpf" for base in (system, vendor, *apex.iterdir()))
    for p in sorted(root.rglob("*")):
        if p.is_symlink() or not p.is_file() or p.parent == originals:
            continue
        counts["files"] += 1
        if p.suffix in (".apk", ".jar", ".apex", ".capex", ".zip"):
            verify_archive(p)
            counts[p.suffix] += 1
            if p.suffix in (".apk", ".apex", ".capex"):
                apps.append(p)
            if p.suffix == ".apk":
                libs = apk_libraries(p, root / ("apk-" + str(counts[".apk"])))
                for lib in libs:
                    embedded[lib] = {v.name for v in libs}
        bpf = p.suffix in (".bpf", ".o") and any(
            p.is_relative_to(folder) for folder in bpf_roots)
        if elf(p, bpf=bpf):
            counts["eBPF" if bpf else "ARM64"] += 1
            if not bpf:
                paths.append(p)
    print("PASS archive CRC and ELF headers", dict(counts))
    expected = {".apk": 118 + extra_overlays, ".capex": 23, ".apex": 15, ".jar": 101, ".zip": 2}
    require(all(counts[k] == v for k, v in expected.items()), "Unexpected H4 package inventory")
    print("Embedded ARM64 libraries", len(embedded))
    dependencies(root, paths, embedded)
    verify = [prebuilts / "jdk/jdk21/linux-x86/bin/java", "-Xmx512m", "-cp",
              prebuilts / "sdk/tools/linux/lib/apksigner.jar", HERE / "VerifyH4Apps.java"]
    subprocess.run([*verify, *apps], check=True)
    subprocess.run([*verify, "--inner", *sorted(originals.glob("*.apex"))], check=True)


def check_audio_board(blob):
    """Follow the native I2S endpoints. VM ALSA playback cannot test these links."""
    def prop(node, key, fmt="s"):
        return cmd("fdtget", "-t" + fmt, blob, node, key).strip()

    card = "/sound/simple-audio-card,"
    spi = "/soc/spi@20a084000"
    chip = spi + "/audio-codec@0"
    mca = "/soc/mca@20a0a0000"
    for node in ("/sound", chip, card + "cpu", card + "codec"):
        if "status" in cmd("fdtget", "-p", blob, node).split():
            require(prop(node, "status") in ("ok", "okay"), "Disabled audio endpoint " + node)
    require(prop("/", "compatible").split()[0] == "apple,j72t"
            and prop("/sound", "compatible") == "simple-audio-card"
            and prop("/sound", "simple-audio-card,name") == "iPad5 Speakers"
            and prop("/sound", "simple-audio-card,format") == "i2s",
            "Wrong J72t ALSA card or bus")
    require(prop(spi, "status") == prop(mca, "status") == "okay"
            and prop(chip, "compatible") == "cirrus,cs42l81"
            and prop(mca, "compatible") == "apple,s8000-mca", "Missing J72t audio endpoints")
    for endpoint, device in (("cpu", mca), ("codec", chip)):
        handle = prop(device, "phandle", "u")
        require(handle.isdecimal() and 0 < int(handle) < 0xffffffff and
                prop(card + endpoint, "sound-dai", "u") == handle, "Wrong audio link " + endpoint)
    for clock in ("bitclock-master", "frame-master"):
        require(prop("/sound", "simple-audio-card," + clock, "u") ==
                prop(card + "codec", "phandle", "u"), "Wrong I2S clock " + clock)
    require(prop("/sound", "simple-audio-card,pin-switches") == "Speakers Headphones"
            and prop("/sound", "simple-audio-card,routing") ==
            "Speakers SPKOUT Headphones HPOUT DMIC1A Internal Mic DMIC1B Internal Mic",
            "Missing physical speaker, headphone or mic routing")


def check_packaged_audio(root, blob, aosp):
    check_audio_board(blob)
    vendor = root / "vendor"
    primary = aosp / "device/apple/j72t-port/android-stage/audio-primary"
    config = aosp / "frameworks/av/services/audiopolicy/config"
    for source, names in ((primary, ("audio_policy_configuration.xml", "primary_audio_policy_configuration.xml",
                                     "r_submix_audio_policy_configuration.xml", "bluetooth_audio_policy_configuration_7_0.xml",
                                     "j72t-audio-features.xml")),
                          (config, ("audio_policy_volumes.xml", "default_volume_tables.xml"))):
        for name in names:
            path = vendor / ("etc/permissions" if name == "j72t-audio-features.xml" else "etc") / name
            require(path.read_bytes() == (source / name).read_bytes(), "Different packaged audio policy " + name)
    # The paired ARM64 HAL compares the route IDs and card name using
    # immediate constants. A literal string search misses these comparisons.
    service = root / "apex/com.android.hardware.audio/bin/hw/android.hardware.audio.service-aidl.example"
    require(d["sha"](service.read_bytes()) == "e720bb329a5aebd8230914f9b37dfe1fcb3d6298a55e10dba92bed916a16585a",
            "Different primary audio service")
    selectors = [line for line in (vendor / "build.prop").read_text().splitlines()
                 if line.startswith("media.c2.hal.selection=")]
    require(selectors == ["media.c2.hal.selection=aidl"], "Missing or conflicting Codec2 selector")
    print("PASS packaged Codec2 selector, seven audio XML files, primary HAL and J72t MCA to CS42L81 links")


def check_operating_points(blob):
    # Inspect the packaged template, never the host or QEMU's generated tree.
    def get(node, key):
        return cmd("fdtget", blob, node, key).split()

    def cells(node, key):
        return tuple(map(int, cmd("fdtget", "-tu", blob, node, key).split()))

    def enabled(node):
        props = cmd("fdtget", "-p", blob, node).split()
        require("status" not in props or get(node, "status") in (["ok"], ["okay"]),
                "Disabled hardware node " + node)

    def table(node, names, rates):
        enabled(node)
        require(get(node, "compatible") == ["operating-points-v2"]
                and sorted(cmd("fdtget", "-l", blob, node).split()) == names,
                "Wrong J72t operating point table " + node)
        for index, (name, mhz) in enumerate(zip(names, rates, strict=True), 1):
            child = node + "/" + name
            enabled(child)
            require(cells(child, "opp-level") == (index,)
                    and cells(child, "opp-hz") == (0, mhz * 1000000), "Wrong operating point " + child)
        return cells(node, "phandle")

    require(get("/", "compatible") == ["apple,j72t", "apple,s8003", "apple,arm-platform"]
            and "j72t-vm-policy-khz" not in cmd("fdtget", "-p", blob, "/").split(),
            "Expected native J72t template")
    cluster = "/soc/performance-controller@202220000"
    gpu = "/soc/gpu@201000000"
    enabled(cluster)
    enabled(gpu)
    require("apple,t8103-cluster-cpufreq" in get(cluster, "compatible")
            and cells(cluster, "reg") == (2, 0x2220000, 0, 0x1000)
            and cells(cluster, "#performance-domain-cells") == (0,), "Wrong cluster controller")
    controller = cells(cluster, "phandle")
    cpu_table = table("/opp-table", [f"opp0{i}" for i in range(1, 8)], [300, 396, 600, 912, 1200, 1512, 1800])
    gpu_table = table("/opp-table-gpu", [f"opp{i}" for i in range(1, 5)], [340, 474, 550, 723])
    handles = {controller, cpu_table, gpu_table}
    require(len(handles) == 3 and all(len(h) == 1 and 0 < h[0] < 0xffffffff for h in handles),
            "Invalid operating point references")
    require(sorted(n for n in cmd("fdtget", "-l", blob, "/cpus").split() if n.startswith("cpu@"))
            == ["cpu@0", "cpu@1"], "Wrong J72t CPU count")
    for index in range(2):
        node = f"/cpus/cpu@{index}"
        enabled(node)
        require(get(node, "compatible") == ["apple,twister"] and cells(node, "reg") == (0, index)
                and get(node, "enable-method") == ["spin-table"]
                and cells(node, "performance-domains") == controller
                and cells(node, "operating-points-v2") == cpu_table, "Wrong CPU table or controller " + node)
    require(get(gpu, "compatible") == ["apple,s8003-gpu"]
            and get(gpu, "firmware-name") == ["apple/gfx-s8003.bin"]
            and cells(gpu, "operating-points-v2") == gpu_table, "Wrong GPU table or firmware reference")
    print("PASS native J72t template, two Twister cores, seven CPU and four GPU operating points")


def diagnostic_export(startup, preopt=False, panel=False, revalidate=False, bands=False, shade=False, lift=False, fade=False, rows=False, workspace=False, opaque=False, flat_fade=False, restore=False, bar_blend=False, scroll_tiles=False, launch_rows=False):
    if launch_rows:
        require(not any((startup, preopt, panel, revalidate, bands, shade, lift, fade, rows,
                         workspace, opaque, flat_fade, restore, bar_blend, scroll_tiles)),
                "Cannot mix launch row profiles")
        return runpy.run_path(str(HERE / "export-h4-launch-rows.py"))
    if scroll_tiles:
        require(not any((startup, preopt, panel, revalidate, bands, shade, lift, fade, rows,
                         workspace, opaque, flat_fade, restore, bar_blend)), "Cannot mix scroll tile profiles")
        return runpy.run_path(str(HERE / "export-h4-scroll-tiles.py"))
    if bar_blend:
        require(not any((startup, preopt, panel, revalidate, bands, shade, lift, fade, rows,
                         workspace, opaque, flat_fade, restore)), "Cannot mix bar blend profiles")
        return runpy.run_path(str(HERE / "export-h4-bar-blend.py"))
    if restore:
        require(not any((startup, preopt, panel, revalidate, bands, shade, lift, fade, rows,
                         workspace, opaque, flat_fade)), "Cannot mix restore profiles")
        return runpy.run_path(str(HERE / "export-h4-restore.py"))
    if flat_fade:
        require(not (startup or preopt or panel or revalidate or bands or shade or lift or fade or rows or workspace or opaque),
                "Cannot mix flat fade profiles")
        return runpy.run_path(str(HERE / "export-h4-flat-fade.py"))
    if opaque:
        require(not (startup or preopt or panel or revalidate or bands or shade or lift or fade or rows or workspace),
                "Cannot mix opaque profiles")
        return runpy.run_path(str(HERE / "export-h4-opaque.py"))
    if workspace:
        require(not (startup or preopt or panel or revalidate or bands or shade or lift or fade or rows),
                "Cannot mix workspace profiles")
        return runpy.run_path(str(HERE / "export-h4-workspace.py"))
    if rows:
        require(not (startup or preopt or panel or revalidate or bands or shade or lift or fade),
                "Cannot mix row compositor profiles")
        return runpy.run_path(str(HERE / "export-h4-rows.py"))
    if fade:
        require(not (startup or preopt or panel or revalidate or bands or shade or lift), "Cannot mix splash profiles")
        return runpy.run_path(str(HERE / "export-h4-fade.py"))
    if lift:
        require(not (startup or preopt or panel or revalidate or bands or shade), "Cannot mix lift compositor profiles")
        return runpy.run_path(str(HERE / "export-h4-lift.py"))
    if shade:
        require(not (startup or preopt or panel or revalidate or bands), "Cannot mix shade compositor profiles")
        return runpy.run_path(str(HERE / "export-h4-shade.py"))
    if bands:
        require(not (startup or preopt or panel or revalidate), "Cannot mix band compositor profiles")
        return runpy.run_path(str(HERE / "export-h4-bands.py"))
    if revalidate:
        require(not (startup or preopt or panel), "Cannot mix revalidation profiles")
        return runpy.run_path(str(HERE / "export-h4-revalidate.py"))
    if panel:
        require(not (startup or preopt), "Cannot mix panel profiles")
        return runpy.run_path(str(HERE / "export-h4-panel.py"))
    if preopt:
        require(not startup, "Cannot mix startup profiles")
        return runpy.run_path(str(HERE / "export-h4-preopt.py"))
    return runpy.run_path(str(HERE / ("export-h4-startup.py" if startup else "export-h4-search.py")))


def audit_search(archive, prebuilts, *, startup=False, preopt=False, panel=False, revalidate=False, bands=False, shade=False, lift=False, fade=False, rows=False, workspace=False, opaque=False, flat_fade=False, restore=False, bar_blend=False, scroll_tiles=False, launch_rows=False):
    variant = diagnostic_export(startup, preopt, panel, revalidate, bands, shade, lift, fade, rows, workspace, opaque, flat_fade, restore, bar_blend, scroll_tiles, launch_rows)
    require(shutil.disk_usage("/dev/shm").free > 4 << 30, "Insufficient memory for full archive audit")
    with tempfile.TemporaryDirectory(dir="/dev/shm", prefix="j72t-search-audit-") as tmp:
        root = Path(tmp)
        with archive.open("rb") as stream:
            variant["verify"](stream)
            with zipfile.ZipFile(stream) as source:
                # Never use archive-supplied names as filesystem paths.
                for name, (size, pin) in variant["inventory"]().items():
                    target = root / name
                    target.parent.mkdir(exist_ok=True)
                    info = source.getinfo(variant["PREFIX"] + name)
                    require(info.file_size == size, "Changed archive size")
                    with source.open(info) as src, target.open("xb") as dest:
                        shutil.copyfileobj(src, dest, 4 << 20)
                    require(variant["images"]["digest"](target) == pin, "Changed archive member")
        audit(root, prebuilts, search=not (startup or preopt or panel or revalidate or bands or shade or lift or fade or rows or workspace or opaque or flat_fade or restore or bar_blend or scroll_tiles or launch_rows), startup=startup,
              preopt=preopt, panel=panel, revalidate=revalidate, bands=bands, shade=shade, lift=lift, fade=fade, rows=rows, workspace=workspace, opaque=opaque, flat_fade=flat_fade, restore=restore, bar_blend=bar_blend, scroll_tiles=scroll_tiles, launch_rows=launch_rows)


def audit(package, prebuilts, *, tablet=False, codec=False, yuv_source=None, yuv_allocator=None,
          search=False, startup=False, preopt=False, panel=False, revalidate=False, bands=False, shade=False, lift=False, fade=False, rows=False, workspace=False, opaque=False, flat_fade=False, restore=False, bar_blend=False, scroll_tiles=False, launch_rows=False):
    require((yuv_source is None) == (yuv_allocator is None),
            "YUV audit requires both tablet321 source and allocator")
    diagnostic = None
    extra_overlays = any((bands, shade, lift, fade, rows, workspace, opaque, flat_fade,
                          restore, bar_blend, scroll_tiles, launch_rows))
    check_display = panel or revalidate or extra_overlays
    if search or startup or preopt or check_display:
        require(yuv_source is None and not tablet and sum((search, startup, preopt, panel, revalidate, bands, shade, lift, fade, rows, workspace, opaque, flat_fade, restore, bar_blend, scroll_tiles, launch_rows)) == 1,
                "Cannot mix diagnostic images")
        updated = diagnostic_export(startup, preopt, panel, revalidate, bands, shade, lift, fade, rows, workspace, opaque, flat_fade, restore, bar_blend, scroll_tiles, launch_rows)
        diagnostic = {name: updated[name] for name in ("INITRD", "PREINIT", "STAGE", "SYSTEM")}
        diagnostic["VENDOR"] = updated["VENDOR"] if preopt or check_display else updated["package"]["VENDOR"]
        diagnostic["LIST"] = updated["inventory"]()["trial/SHA256SUMS"][1]
        codec = True
    elif yuv_source is not None:
        diagnostic = runpy.run_path(str(HERE / "h4-yuv-diagnostic-package.py"))["config"]
        diagnostic["verify"](yuv_source, yuv_allocator, package)
        codec = True
    tablet = tablet or codec
    module = "h4-tablet-codec.py" if codec else "h4-tablet-package.py"
    variant = runpy.run_path(str(HERE / module)) if tablet else None
    expected = variant["PAIR"] if tablet else d["LAUNCH"]
    listing_pin = variant["LIST"] if tablet else d["LAUNCH_LIST"]
    initrd_pin = variant["INITRD"] if tablet else d["LAUNCH_INITRD"]
    if diagnostic:
        expected = {"system.img": diagnostic["SYSTEM"], "vendor.img": diagnostic["VENDOR"]}
        listing_pin, initrd_pin = diagnostic["LIST"], diagnostic["INITRD"]
    trial = package / "trial"
    listing = (trial / "SHA256SUMS").read_bytes()
    require(d["sha"](listing) == listing_pin, "Wrong launch manifest")
    for line in listing.decode().splitlines():
        pin, name = line.split()
        require(not (trial / name).is_symlink() and d["sha"]((trial / name).read_bytes()) == pin,
                "Wrong trial file " + name)
    check_operating_points(trial / "s8003-j72t.dtb")
    if scroll_tiles or launch_rows:
        display = runpy.run_path(str(HERE / "check-h4-display-tree.py"))
        display["check"](trial / "s8003-j72t.dtb", runtime=False)
    check_dual_boot_arguments((trial / "required-args.txt").read_bytes())
    kernel = (trial / "linux").read_bytes()
    hashes, initrd, _ = c["verify_inputs"](kernel, (trial / "initrd").read_bytes(),
                                          d["KERNEL"], initrd_pin)
    require(hashes == expected and initrd["images.sha256"] == (trial / "images.sha256").read_bytes(),
            "Wrong image binding")
    if diagnostic:
        require(d["sha"](initrd["j72t-preinit"]) == diagnostic["PREINIT"]
                and initrd["j72t-preinit"].count(diagnostic["STAGE"].encode()) == 4,
                "Wrong diagnostic preinit staging paths")
    elif tablet:
        variant["image_root"](initrd["j72t-preinit"], hashes)
    runpy.run_path(str(HERE / "test-orchard-android.py"))["check_kernel_config"](kernel, require)
    require(shutil.disk_usage("/dev/shm").free > 2 << 30, "Not enough temporary memory")
    with tempfile.TemporaryDirectory(dir="/dev/shm", prefix="j72t-audit-") as work:
        for name, pin in hashes.items():
            image = package / "pair" / name
            if yuv_source is not None:
                image = yuv_source / "pair/system.img" if name == "system.img" else package / "vendor.img"
            require(image.is_file() and not image.is_symlink(), "Invalid image")
            with image.open("rb") as f:
                c["verify_image"](f, pin, name)
            cmd("e2fsck", "-fn", image)
            extract(image, Path(work) / Path(name).stem)
        check_firmware_pair(kernel, Path(work) / "vendor/firmware")
        check_wifi(Path(work), trial / "s8003-j72t.dtb")
        inspect(Path(work), initrd, prebuilts, extra_overlays=len(updated["OVERLAYS"]) if extra_overlays else 0)
        if check_display:
            updated["check_extracted"](Path(work))
        if codec:
            check_packaged_audio(Path(work), trial / "s8003-j72t.dtb", prebuilts.parent)


if __name__ == "__main__":
    os.umask(0o077)
    if sys.argv[1:2] in (["--search-diagnostic"], ["--startup-diagnostic"], ["--preopt-diagnostic"],
                         ["--panel-diagnostic"], ["--revalidate-diagnostic"], ["--bands-diagnostic"], ["--shade-diagnostic"],
                         ["--lift-diagnostic"], ["--fade-diagnostic"], ["--rows-diagnostic"], ["--workspace-diagnostic"], ["--opaque-diagnostic"], ["--flat-fade-diagnostic"], ["--restore-diagnostic"], ["--bar-blend-diagnostic"], ["--scroll-tiles-diagnostic"], ["--launch-rows-diagnostic"]):
        if len(sys.argv) != 4:
            raise SystemExit("Expected " + sys.argv[1] + " ARCHIVE AOSP_PREBUILTS")
        audit_search(Path(sys.argv[2]), Path(sys.argv[3]), startup=sys.argv[1] == "--startup-diagnostic",
                     preopt=sys.argv[1] == "--preopt-diagnostic", panel=sys.argv[1] == "--panel-diagnostic",
                     revalidate=sys.argv[1] == "--revalidate-diagnostic", bands=sys.argv[1] == "--bands-diagnostic",
                     shade=sys.argv[1] == "--shade-diagnostic", lift=sys.argv[1] == "--lift-diagnostic",
                     fade=sys.argv[1] == "--fade-diagnostic", rows=sys.argv[1] == "--rows-diagnostic",
                     workspace=sys.argv[1] == "--workspace-diagnostic",
                     opaque=sys.argv[1] == "--opaque-diagnostic", flat_fade=sys.argv[1] == "--flat-fade-diagnostic",
                     restore=sys.argv[1] == "--restore-diagnostic",
                     bar_blend=sys.argv[1] == "--bar-blend-diagnostic",
                     scroll_tiles=sys.argv[1] == "--scroll-tiles-diagnostic",
                     launch_rows=sys.argv[1] == "--launch-rows-diagnostic")
        sys.exit(0)
    if sys.argv[1:2] == ["--yuv-diagnostic"]:
        if len(sys.argv) != 6:
            raise SystemExit("Expected --yuv-diagnostic CANDIDATE TABLET321 ALLOCATOR AOSP_PREBUILTS")
        audit(Path(sys.argv[2]), Path(sys.argv[5]),
              yuv_source=Path(sys.argv[3]), yuv_allocator=Path(sys.argv[4]))
        sys.exit(0)
    tablet = sys.argv[1:2] in (["--tablet"], ["--codec-tablet"])
    args = sys.argv[1 + int(tablet):]
    if len(args) != 2:
        raise SystemExit("Expected [--tablet|--codec-tablet] H4_LAUNCH_PACKAGE AOSP_PREBUILTS")
    audit(Path(args[0]), Path(args[1]), tablet=tablet, codec=sys.argv[1] == "--codec-tablet")
