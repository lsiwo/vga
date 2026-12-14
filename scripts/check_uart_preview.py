"""Проверка потока из симуляции VGA → RTL → UART → декодер Python."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "host"))

from vga_capture.image import frame_to_image
from vga_capture.protocol import PacketDecoder, PacketType, PixelFormat


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("stream", type=Path)
    cli.add_argument("--png", type=Path)
    args = cli.parse_args()
    decoder = PacketDecoder()
    packets = []
    with args.stream.open("rb") as source:
        for chunk in iter(lambda: source.read(129), b""):
            packets.extend(decoder.feed(chunk))
    if (len(packets) != 2 or args.stream.stat().st_size != 28_852
            or decoder.crc_errors or decoder.malformed_headers or decoder.discarded_bytes):
        cli.error("Ожидались ровно два кадра без ошибок CRC и лишних байтов.")
    for seq, (packet, rgb) in enumerate(zip(packets, (b"\x12\x34\x56", b"\x89\xab\xcd"))):
        if (packet.packet_type, packet.sequence, packet.width, packet.height,
            packet.samples_per_line, packet.pixel_format, packet.payload) != (
            PacketType.FRAME, seq, 80, 60, 80, PixelFormat.RGB24, rgb * 4800
        ):
            cli.error(f"Кадр {seq}: неверный заголовок или пиксели.")
    if args.png:
        frame_to_image(packets[0]).save(args.png)
    print("PASS: 2 × RGB24 80×60, все пиксели, sequence и CRC32 совпали.")


if __name__ == "__main__":
    main()
