"""Бинарный протокол VGA Capture (версия 1)."""

from __future__ import annotations

import struct
import zlib
from dataclasses import dataclass
from enum import IntEnum

MAGIC = b"\xAA\x55"
PROTOCOL_VERSION = 1
HEADER = struct.Struct("<2sBBHIIHHHBBI")
HEADER_SIZE = HEADER.size
MAX_PAYLOAD_SIZE = 1_048_576
TELEMETRY = struct.Struct("<IIIIIIHHHHHHI")
SAMPLE_BLOCK_PREFIX = struct.Struct("<IHBB")


class PacketType(IntEnum):
    """Типы пакетов протокола."""

    FRAME = 0x01
    TELEMETRY = 0x02
    SAMPLE_BLOCK = 0x03
    ERROR = 0x04


class PixelFormat(IntEnum):
    """Форматы пикселей кадрового пакета."""

    NONE = 0x00
    GRAY8 = 0x01
    RGB24 = 0x02


@dataclass(frozen=True, slots=True)
class Packet:
    """Проверенный пакет после синхронизации и проверки CRC32."""

    packet_type: int
    sequence: int
    width: int
    height: int
    samples_per_line: int
    pixel_format: int
    flags: int
    payload: bytes


@dataclass(frozen=True, slots=True)
class Telemetry:
    uptime_ms: int
    hsync_count: int
    vsync_count: int
    hsync_period_us: int
    vsync_period_us: int
    sample_rate_hz: int
    red_min: int
    red_max: int
    green_min: int
    green_max: int
    blue_min: int
    blue_max: int
    interval_sample_count: int


@dataclass(frozen=True, slots=True)
class SampleBlock:
    sample_rate_hz: int
    channel_count: int
    samples: tuple[tuple[int, int], ...]


class ProtocolError(ValueError):
    """Некорректный payload пакета."""


class PacketDecoder:
    """Инкрементальный декодер: поддерживает разрывы и склейку UART-чанков."""

    def __init__(self, max_payload_size: int = MAX_PAYLOAD_SIZE) -> None:
        if max_payload_size < 0:
            raise ValueError("max_payload_size должен быть неотрицательным")
        self.max_payload_size = max_payload_size
        self._buffer = bytearray()
        self.discarded_bytes = 0
        self.malformed_headers = 0
        self.crc_errors = 0
        self.packets_decoded = 0

    def feed(self, data: bytes | bytearray | memoryview) -> list[Packet]:
        """Добавляет произвольный фрагмент потока и возвращает готовые пакеты."""
        if data:
            self._buffer.extend(data)

        packets: list[Packet] = []
        while True:
            magic_index = self._buffer.find(MAGIC)
            if magic_index < 0:
                # Оставляем последний байт, если он может быть началом magic.
                keep = 1 if self._buffer.endswith(MAGIC[:1]) else 0
                drop_count = len(self._buffer) - keep
                if drop_count:
                    del self._buffer[:drop_count]
                    self.discarded_bytes += drop_count
                break

            if magic_index:
                del self._buffer[:magic_index]
                self.discarded_bytes += magic_index

            if len(self._buffer) < HEADER_SIZE:
                break

            (
                magic,
                version,
                packet_type,
                header_length,
                payload_length,
                sequence,
                width,
                height,
                samples_per_line,
                pixel_format,
                flags,
                payload_crc,
            ) = HEADER.unpack_from(self._buffer)

            if (
                magic != MAGIC
                or version != PROTOCOL_VERSION
                or header_length != HEADER_SIZE
                or payload_length > self.max_payload_size
            ):
                del self._buffer[0]
                self.malformed_headers += 1
                self.discarded_bytes += 1
                continue

            total_length = header_length + payload_length
            if len(self._buffer) < total_length:
                break

            payload = bytes(self._buffer[header_length:total_length])
            if (zlib.crc32(payload) & 0xFFFFFFFF) != payload_crc:
                # Сдвиг на один байт позволяет повторно найти следующий magic.
                del self._buffer[0]
                self.crc_errors += 1
                self.discarded_bytes += 1
                continue

            del self._buffer[:total_length]
            packets.append(
                Packet(
                    packet_type=packet_type,
                    sequence=sequence,
                    width=width,
                    height=height,
                    samples_per_line=samples_per_line,
                    pixel_format=pixel_format,
                    flags=flags,
                    payload=payload,
                )
            )
            self.packets_decoded += 1

        return packets


def encode_packet(
    packet_type: int | PacketType,
    payload: bytes = b"",
    *,
    sequence: int = 0,
    width: int = 0,
    height: int = 0,
    samples_per_line: int = 0,
    pixel_format: int | PixelFormat = PixelFormat.NONE,
    flags: int = 0,
) -> bytes:
    """Собирает пакет протокола; используется тестами и генератором примера."""
    if len(payload) > MAX_PAYLOAD_SIZE:
        raise ValueError("payload превышает MAX_PAYLOAD_SIZE")
    for name, value, limit in (
        ("sequence", sequence, 0xFFFFFFFF),
        ("width", width, 0xFFFF),
        ("height", height, 0xFFFF),
        ("samples_per_line", samples_per_line, 0xFFFF),
        ("flags", flags, 0xFF),
    ):
        if not 0 <= value <= limit:
            raise ValueError(f"{name} вне допустимого диапазона")

    header = HEADER.pack(
        MAGIC,
        PROTOCOL_VERSION,
        int(packet_type),
        HEADER_SIZE,
        len(payload),
        sequence,
        width,
        height,
        samples_per_line,
        int(pixel_format),
        flags,
        zlib.crc32(payload) & 0xFFFFFFFF,
    )
    return header + payload


def decode_telemetry(payload: bytes) -> Telemetry:
    """Декодирует телеметрию firmware; все поля little-endian."""
    if len(payload) != TELEMETRY.size:
        raise ProtocolError(
            f"Неверная длина telemetry: {len(payload)}, ожидалось {TELEMETRY.size}"
        )
    return Telemetry(*TELEMETRY.unpack(payload))


def decode_sample_block(payload: bytes) -> SampleBlock:
    """Декодирует пары (channel_id, value) из SAMPLE_BLOCK."""
    if len(payload) < SAMPLE_BLOCK_PREFIX.size:
        raise ProtocolError("SAMPLE_BLOCK короче фиксированного префикса")
    sample_rate_hz, sample_count, channel_count, _reserved = (
        SAMPLE_BLOCK_PREFIX.unpack_from(payload)
    )
    expected = SAMPLE_BLOCK_PREFIX.size + sample_count * 2
    if len(payload) != expected:
        raise ProtocolError(
            f"Неверная длина SAMPLE_BLOCK: {len(payload)}, ожидалось {expected}"
        )
    pairs = payload[SAMPLE_BLOCK_PREFIX.size:]
    samples = tuple((pairs[i], pairs[i + 1]) for i in range(0, len(pairs), 2))
    if any(channel >= channel_count for channel, _value in samples):
        raise ProtocolError("SAMPLE_BLOCK содержит неизвестный номер канала")
    return SampleBlock(sample_rate_hz, channel_count, samples)


def encode_telemetry(telemetry: Telemetry) -> bytes:
    """Сериализует телеметрию; полезно для unit-тестов и host-инструментов."""
    return TELEMETRY.pack(
        telemetry.uptime_ms,
        telemetry.hsync_count,
        telemetry.vsync_count,
        telemetry.hsync_period_us,
        telemetry.vsync_period_us,
        telemetry.sample_rate_hz,
        telemetry.red_min,
        telemetry.red_max,
        telemetry.green_min,
        telemetry.green_max,
        telemetry.blue_min,
        telemetry.blue_max,
        telemetry.interval_sample_count,
    )
