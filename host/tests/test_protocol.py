from __future__ import annotations

import struct

import pytest

from vga_capture.protocol import (
    HEADER,
    HEADER_SIZE,
    PacketDecoder,
    PacketType,
    PixelFormat,
    ProtocolError,
    SampleBlock,
    Telemetry,
    decode_sample_block,
    decode_telemetry,
    encode_packet,
    encode_telemetry,
)


def test_frame_packet_round_trip() -> None:
    payload = bytes(range(64))
    wire = encode_packet(
        PacketType.FRAME,
        payload,
        sequence=42,
        width=8,
        height=8,
        samples_per_line=8,
        pixel_format=PixelFormat.GRAY8,
    )
    packets = PacketDecoder().feed(wire)
    assert len(packets) == 1
    packet = packets[0]
    assert packet.packet_type == PacketType.FRAME
    assert packet.sequence == 42
    assert packet.width == 8
    assert packet.height == 8
    assert packet.payload == payload


def test_decoder_handles_partial_chunks_and_noise() -> None:
    wire = encode_packet(PacketType.ERROR, b"\x01\x00", sequence=7)
    decoder = PacketDecoder()
    assert decoder.feed(b"noise" + wire[:5]) == []
    packets = decoder.feed(wire[5:])
    assert len(packets) == 1
    assert packets[0].sequence == 7
    assert decoder.discarded_bytes == 5


def test_decoder_skips_bad_crc_and_recovers_next_packet() -> None:
    broken = bytearray(encode_packet(PacketType.ERROR, b"\x02\x00", sequence=1))
    broken[-1] ^= 0xFF
    valid = encode_packet(PacketType.ERROR, b"\x03\x00", sequence=2)
    decoder = PacketDecoder()
    packets = decoder.feed(bytes(broken) + valid)
    assert len(packets) == 1
    assert packets[0].sequence == 2
    assert decoder.crc_errors == 1


def test_decoder_rejects_oversized_header_and_resynchronizes() -> None:
    oversized = HEADER.pack(
        b"\xAA\x55", 1, 4, HEADER_SIZE, 9999, 0, 0, 0, 0, 0, 0, 0
    )
    valid = encode_packet(PacketType.ERROR, b"\x04\x00", sequence=9)
    decoder = PacketDecoder(max_payload_size=128)
    packets = decoder.feed(oversized + valid)
    assert len(packets) == 1
    assert packets[0].sequence == 9
    assert decoder.malformed_headers >= 1


def test_telemetry_pack_unpack() -> None:
    telemetry = Telemetry(
        uptime_ms=1000,
        hsync_count=31500,
        vsync_count=60,
        hsync_period_us=32,
        vsync_period_us=16667,
        sample_rate_hz=80000,
        red_min=10,
        red_max=3000,
        green_min=20,
        green_max=3100,
        blue_min=30,
        blue_max=3200,
        interval_sample_count=40000,
    )
    assert decode_telemetry(encode_telemetry(telemetry)) == telemetry


def test_sample_block_decode() -> None:
    payload = struct.pack("<IHBB", 5000, 3, 3, 0) + bytes([0, 10, 1, 20, 2, 30])
    block = decode_sample_block(payload)
    assert block == SampleBlock(5000, 3, ((0, 10), (1, 20), (2, 30)))


def test_sample_block_rejects_invalid_channel() -> None:
    payload = struct.pack("<IHBB", 5000, 1, 3, 0) + bytes([3, 10])
    with pytest.raises(ProtocolError):
        decode_sample_block(payload)


def test_encoder_rejects_invalid_dimensions() -> None:
    with pytest.raises(ValueError):
        encode_packet(PacketType.FRAME, b"", width=70000)
