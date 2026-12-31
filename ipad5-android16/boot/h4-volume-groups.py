"""Derive explicit engine groups from the paired VM vendor audio policy."""
from hashlib import sha256
from xml.etree import ElementTree as ET

PINS = {
    "/etc/audio_policy_configuration.xml": "c6ec27ad112ab61d19f8eb9906bfa6e0fe66886e82b02483cef82f3e5496bec6",
    "/etc/audio_policy_volumes.xml": "6732440a6237e80159e71cd4b861d94b9aed6908070a43786f9e216bfbb3f2c7",
    "/etc/default_volume_tables.xml": "700b3e3979801bc09875e948bfae489d4c488e8b17911e8dcc2eebbfd17bb4ec",
}
TARGET = "/etc/audio_policy_engine_configuration.xml"
# Pre-alias ranges in this Android 16 AudioService. Voice call expands
# to the SCO maximum of 15 during updateIndexFactors on this guest.
LIMITS = {
    "VOICE_CALL": (1, 5), "SYSTEM": (0, 7), "RING": (0, 7), "MUSIC": (0, 15),
    "ALARM": (1, 7), "NOTIFICATION": (0, 7), "BLUETOOTH_SCO": (0, 15),
    "ENFORCED_AUDIBLE": (0, 7), "DTMF": (0, 15), "TTS": (0, 15),
    "ACCESSIBILITY": (1, 15), "ASSISTANT": (0, 15), "REROUTING": (0, 100),
    "PATCH": (0, 100),
}


def compose(curves, references):
    refs = {ref.attrib["name"]: ref for ref in references.findall("reference")}
    groups = {}
    for row in curves.findall("volume"):
        name = row.attrib["stream"]
        kind = row.attrib["deviceCategory"]
        source = refs[row.attrib["ref"]] if "ref" in row.attrib else row
        points = [p.text.strip() for p in source.findall("point")]
        mapping = groups.setdefault(name, {})
        if not name.startswith("AUDIO_STREAM_") or len(points) < 2 or kind in mapping:
            raise ValueError("Invalid legacy curve")
        mapping[kind] = points
    if set(groups) != {"AUDIO_STREAM_" + name for name in LIMITS}:
        raise ValueError("Unexpected stream set")
    # EngineBase copies the PATCH group for this internal stream when absent.
    groups["AUDIO_STREAM_CALL_ASSISTANT"] = groups["AUDIO_STREAM_PATCH"]
    root = ET.Element("configuration", version="1.0")
    parent = ET.SubElement(root, "volumeGroups")
    for name, mapping in groups.items():
        if len(mapping) != 5 or mapping.keys() != groups["AUDIO_STREAM_MUSIC"].keys():
            raise ValueError("Missing device curve")
        low, high = LIMITS.get(name.removeprefix("AUDIO_STREAM_"), LIMITS["PATCH"])
        group = ET.SubElement(parent, "volumeGroup")
        for key, value in (("name", name), ("indexMin", low), ("indexMax", high)):
            ET.SubElement(group, key).text = str(value)
        for category, points in mapping.items():
            volume = ET.SubElement(group, "volume", deviceCategory=category)
            for point in points:
                ET.SubElement(volume, "point").text = point
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def build(read):
    if read(TARGET):
        raise ValueError("Unexpected existing engine configuration")
    data = []
    for name, pin in PINS.items():
        xml = read(name)
        if sha256(xml).hexdigest() != pin:
            raise ValueError("Unrecognized audio policy " + name)
        data.append(xml)
    return compose(ET.fromstring(data[1]), ET.fromstring(data[2]))
