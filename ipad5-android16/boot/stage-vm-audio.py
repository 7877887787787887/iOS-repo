#!/usr/bin/env python3
"""Prepare a separate silent audio policy for the known QEMU vendor image."""
import hashlib
from pathlib import Path
import subprocess
import sys
from xml.etree import ElementTree

SOURCE = "d91efc793f3c301b54b7153c2cb744092a8783fe48d1076f1c43211ebfcdfae9"
SILENT = "cfaff563eac55e84c3b2b95afb6c297174624ffa787a3370988fee774a88294c"
POLICY = "/etc/primary_audio_policy_configuration.xml"


def transform(image):
    if hashlib.sha256(image).hexdigest() != SOURCE:
        raise ValueError("Expected the original pinned SwiftShader VM vendor image")
    # Both addresses are literal IDs in StreamPrimary. Matching either bypasses
    # useStubStream even with the two tinyalsa boot properties set. These edits
    # preserve file length, inode metadata, labels and the signed audio APEX.
    for device in (b"speaker", b"mic"):
        address = b'address="j72s-' + device + b'"'
        if image.count(address) != 1:
            raise ValueError("Unexpected VM audio route count")
        image = image.replace(address, address.replace(b"j72s-", b"qemu-"))
    if hashlib.sha256(image).hexdigest() != SILENT:
        raise ValueError("Unexpected VM audio output")
    return image


def check_policy(xml):
    tree = ElementTree.fromstring(xml)
    for name, direction, address in (("Speaker", "sink", "qemu-speaker"),
                                      ("Built-In Mic", "source", "qemu-mic")):
        ports = tree.findall(f"./devicePorts/devicePort[@tagName='{name}']")
        if len(ports) != 1 or ports[0].get("address") != address or ports[0].get("role") != direction:
            raise ValueError("Invalid VM audio port " + name)
    if tree.findtext("defaultOutputDevice") != "Speaker":
        raise ValueError("Missing default speaker")


def stage(source, destination):
    if not source.is_file() or source.is_symlink():
        raise ValueError("Expected a regular VM image")
    data = transform(source.read_bytes())
    with destination.open("xb") as stream:
        stream.write(data)
    check_policy(subprocess.check_output(["debugfs", "-R", "cat " + POLICY, destination]))
    subprocess.run(["e2fsck", "-fn", destination], check=True)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("Usage: stage-vm-audio.py ORIGINAL_VM_VENDOR NEW_VM_VENDOR")
    stage(Path(sys.argv[1]), Path(sys.argv[2]))
