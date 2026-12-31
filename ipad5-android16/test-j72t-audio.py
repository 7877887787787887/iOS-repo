#!/usr/bin/env python3
"""Validate J72t app feature declarations and the merged Android 16 AIDL audio policy on a host."""
import os
from pathlib import Path
import argparse
import re
import tempfile
from lxml import etree as xml

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--aosp", type=Path, default=Path(os.environ.get("J72T_WORK", ".")) / Path("aosp"))
parser.add_argument("--staged", action="store_true", help="Check the pending Windows product overlay")
args = parser.parse_args()
aosp = args.aosp
port = aosp / "device/apple/j72t-port"
overlay = Path(__file__).resolve().parent / "j72t-ui-product" if args.staged else port
aidl = aosp / "hardware/interfaces/audio/aidl/default"
primary = Path("android-stage/audio-primary")
feature = primary / "j72t-audio-features.xml"
xml_parser = xml.XMLParser(no_network=True, resolve_entities=False)
schema = xml.XMLSchema(xml.parse(str(aidl/"config/audioPolicy/audio_policy_configuration.xsd"), xml_parser))

def require(condition, message):
    if not condition:
        raise ValueError(message)

# The software store is a framework HAL. On this product the older HIDL
# declaration is filtered out by the vendor compatibility level.
product = (overlay / "j72t_ui.mk").read_text()
selections = re.findall(r"(?m)^\s*PRODUCT_VENDOR_PROPERTIES\s*\+=\s*media\.c2\.hal\.selection=(\S+)", product)
require(selections == ["aidl"], "Expected J72t AIDL Codec2 selection")
manifest = xml.parse(str(aosp / "frameworks/av/media/mediaserver/manifest_media_c2_software.xml"),
                     xml_parser)
require(any(hal.findtext("name") == "android.hardware.media.c2" and
            hal.findtext("fqname") == "IComponentStore/software"
            for hal in manifest.findall("./hal[@format='aidl']")), "Missing AIDL software codec store")

name = "audio_policy_configuration.xml"
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    for item in [name, "primary_audio_policy_configuration.xml", "r_submix_audio_policy_configuration.xml",
                 "bluetooth_audio_policy_configuration_7_0.xml"]:
        (root/item).write_bytes((port/primary/item).read_bytes())
    for item in ["audio_policy_volumes.xml", "default_volume_tables.xml"]:
        (root/item).write_bytes((aosp/"frameworks/av/services/audiopolicy/config"/item).read_bytes())
    config = xml.parse(str(root/name), xml_parser)
    includes = config.findall(".//{http://www.w3.org/2001/XInclude}include")
    require(sorted(node.get("href") for node in includes) == sorted(x.name for x in root.glob("*.xml") if x.name != name),
            "Unexpected audio policy include")
    config.xinclude()
    schema.assertValid(config)

modules = config.findall("./modules/module")
require(sorted(m.get("name") for m in modules) == ["bluetooth", "primary", "r_submix"], "Missing audio module")
main = config.find("./modules/module[@name='primary']")
require(main.findtext("defaultOutputDevice") == "Speaker", "Missing default speaker route")
require({x.text for x in main.findall("./attachedDevices/item")} == {"Speaker", "Built-In Mic"},
        "Unexpected default input or output")
routes = {(node.get("sources"), node.get("sink")) for node in main.findall("./routes/route")}
require({("primary output", "Speaker"), ("primary output", "Wired Headphones"),
         ("Built-In Mic", "primary input")} <= routes, "Missing physical route")
stream = (aidl/"primary/StreamPrimary.cpp").read_text()
for label, constant, mask in [("Speaker", "Speaker", "OUT"), ("Built-In Mic", "Mic", "IN")]:
    node = main.find(f"./devicePorts/devicePort[@tagName='{label}']")
    address = re.search(rf'kJ72s{constant}Address\[\]\s*=\s*"([^"]+)"', stream)
    require(address and address[1] == node.get("address"), f"{label} address differs from StreamPrimary")
    profile = node.find("profile")
    require(profile.get("format") == "AUDIO_FORMAT_PCM_16_BIT" and profile.get("samplingRates") == "48000"
            and profile.get("channelMasks") == f"AUDIO_CHANNEL_{mask}_STEREO", f"Unexpected {label} profile")
for source, relative in [("alsa_endpoint.c", "android-stage"), ("alsa_controls.c", primary)]:
    require((aidl/"primary"/source).read_bytes() == (port/relative/source).read_bytes(), f"Stale {source}")
require('"iPad5 Speakers"' in (aidl/"primary/alsa_endpoint.c").read_text(), "Incorrect ALSA card")
require("j72s_find_pcm_endpoint(" in stream, "Primary audio stream missing ALSA endpoint discovery")
for flag in ["AUDIO", "WIRELESS"]:
    require(f"J72S_ENABLE_{flag}_MODULES := true" in (port/"vendor-inputs.mk").read_text(), f"{flag} disabled")
features = xml.parse(str(overlay/feature), xml_parser).getroot()
require(features.tag == "permissions" and sorted(n.get("name") for n in features) ==
        ["android.hardware.audio.output", "android.hardware.microphone"], "Unexpected audio feature set")
makefile = (overlay/"j72t_vendor.mk").read_text()
copy = f"$(J72T_DEVICE_PATH)/{feature.as_posix()}:$(TARGET_COPY_OUT_VENDOR)/etc/permissions/{feature.name}"
require(makefile.count(copy) == 1, "Missing or duplicate audio feature copy rule")
print("PASS AIDL software Codec2 selection and framework declaration")
print("PASS Android 16 AIDL schema, 5 includes, 3 modules, speaker, mic, headphones, ALSA sources and 2 app features")
print("Scope:", "staged overlay" if args.staged else "AOSP device tree", "(no runtime playback or capture)")
