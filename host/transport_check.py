"""Проверка протокола VGA v1 на синтетическом потоке, без платы и COM-порта."""
from __future__ import annotations

import argparse
import json
from time import perf_counter

from vga_capture.protocol import PacketDecoder, PacketType, PixelFormat, encode_packet

WIDTH, HEIGHT = 640, 480


def pattern(seq: int) -> bytes:
    """Маркер кадра и горизонтальные полосы; ровно WIDTH*HEIGHT*3 байт."""
    line = bytes((seq & 127, 32, 96)) * (WIDTH // 2)
    line += bytes((16, (seq >> 7) & 127, 64)) * (WIDTH // 2)
    return seq.to_bytes(4, "little") + (line * HEIGHT)[4:]


def run(frames: int = 120, chunk_size: int = 65536, inject: bool = True) -> dict:
    if frames < 5 or not 1 <= chunk_size <= 1_048_576:
        raise ValueError("Нужно минимум 5 кадров и блок от 1 байта до 1 МиБ")
    decoder = PacketDecoder()
    missing, damaged = frames // 3, frames // 3 + 1
    received: list[int] = []
    wire_bytes = 0
    start = perf_counter()
    for seq in range(frames):
        if inject and seq == missing:
            continue
        rgb = pattern(seq)
        packet = encode_packet(PacketType.FRAME, rgb, sequence=seq, width=WIDTH,
                               height=HEIGHT, samples_per_line=WIDTH, pixel_format=PixelFormat.RGB24)
        if inject and seq == damaged:
            packet = packet[:-1] + bytes((packet[-1] ^ 1,))
        wire_bytes += len(packet)
        for offset in range(0, len(packet), chunk_size):
            for decoded in decoder.feed(packet[offset:offset + chunk_size]):
                if (decoded.packet_type, decoded.width, decoded.height,
                    decoded.samples_per_line, decoded.pixel_format) != (
                    PacketType.FRAME, WIDTH, HEIGHT, WIDTH, PixelFormat.RGB24):
                    raise RuntimeError("Неверный заголовок принятого кадра")
                if decoded.payload != pattern(decoded.sequence):
                    raise RuntimeError("Принятый кадр не совпал с эталонным шаблоном")
                received.append(decoded.sequence)
    sec = perf_counter() - start
    dropped = [missing, damaged] if inject else []
    if received != [i for i in range(frames) if i not in dropped]:
        raise RuntimeError("Неверная последовательность принятых кадров")
    if decoder.crc_errors != int(inject):
        raise RuntimeError("Неверное число ошибок CRC")
    return {"mode": "synthetic-memory", "frames_generated": frames,
            "frames_accepted": len(received), "missing_sequences": dropped,
            "crc_errors": decoder.crc_errors, "wire_bytes": wire_bytes,
            "seconds": round(sec, 6), "decoded_fps_local": round(len(received) / sec, 2),
            "wire_mb_s_local": round(wire_bytes / sec / 1e6, 2),
            "uncompressed_60_required_mbps": WIDTH * HEIGHT * 3 * 60 * 8 / 1e6}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--frames", type=int, default=120)
    cli.add_argument("--chunk-size", type=int, default=65536)
    cli.add_argument("--clean", action="store_true", help="Не пропускать и не портить кадры")
    args = cli.parse_args()
    print(json.dumps(run(args.frames, args.chunk_size, not args.clean), indent=2))
