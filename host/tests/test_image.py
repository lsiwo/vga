from __future__ import annotations

import pytest

from vga_capture.image import frame_to_image
from vga_capture.protocol import Packet, PacketType, PixelFormat, ProtocolError


def test_rgb_frame_to_image() -> None:
    pytest.importorskip("PIL")
    packet = Packet(
        packet_type=PacketType.FRAME,
        sequence=1,
        width=1,
        height=1,
        samples_per_line=1,
        pixel_format=PixelFormat.RGB24,
        flags=0,
        payload=bytes([255, 0, 10]),
    )
    image = frame_to_image(packet)
    assert image.size == (1, 1)
    assert image.getpixel((0, 0)) == (255, 0, 10)


def test_frame_payload_length_is_checked() -> None:
    packet = Packet(
        packet_type=PacketType.FRAME,
        sequence=1,
        width=2,
        height=2,
        samples_per_line=2,
        pixel_format=PixelFormat.GRAY8,
        flags=0,
        payload=b"\x00",
    )
    with pytest.raises(ProtocolError):
        frame_to_image(packet)
