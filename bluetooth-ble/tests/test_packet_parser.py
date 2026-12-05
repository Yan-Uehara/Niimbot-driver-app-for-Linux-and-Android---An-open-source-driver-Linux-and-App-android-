import importlib.machinery
import importlib.util
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1] / "backend" / "niimbotble"
loader = importlib.machinery.SourceFileLoader("niimbotble_backend", str(BACKEND))
spec = importlib.util.spec_from_loader(loader.name, loader)
module = importlib.util.module_from_spec(spec)
loader.exec_module(module)

def test_split_sync_header_is_retained():
    p = module.B1BLE("00:00:00:00:00:00")
    frame = module.packet(0x48, b"\x10\x00")
    p.notification(None, frame[:1])
    assert p.pop_packet() is None
    assert p.buf == b"\x55"
    p.notification(None, frame[1:])
    assert p.pop_packet() == (0x48, b"\x10\x00")


def test_split_frame_body_is_retained():
    p = module.B1BLE("00:00:00:00:00:00")
    frame = module.packet(0xB3, b"\x00\x01\x64\x64")
    p.notification(None, frame[:5])
    assert p.pop_packet() is None
    assert p.buf == frame[:5]
    p.notification(None, frame[5:])
    assert p.pop_packet() == (0xB3, b"\x00\x01\x64\x64")


def test_garbage_before_frame_is_discarded():
    p = module.B1BLE("00:00:00:00:00:00")
    frame = module.packet(0x48, b"\x10\x00")
    p.notification(None, b"\x01\x02\x03" + frame)
    assert p.pop_packet() == (0x48, b"\x10\x00")


def test_bad_frame_does_not_hide_following_valid_frame():
    p = module.B1BLE("00:00:00:00:00:00")
    bad = bytearray(module.packet(0x48, b"\x10\x00"))
    bad[-3] ^= 0xFF
    good = module.packet(0x48, b"\x10\x00")
    p.notification(None, bytes(bad) + good)
    assert p.pop_packet() == (0x48, b"\x10\x00")


def test_cups_uri_uses_hyphenated_mac():
    address = "08:06:04:5A:C0:23"
    cups_uri = "niimbotble://" + address.replace(":", "-")
    import re
    match = re.fullmatch(r"niimbotble://([0-9A-Fa-f]{2}(?:[:-][0-9A-Fa-f]{2}){5})", cups_uri)
    assert match is not None
    assert match.group(1).replace("-", ":") == address
