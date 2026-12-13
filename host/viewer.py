#!/usr/bin/env python3
"""Приём VGA Capture по UART, сохранение кадров и диагностических выборок."""

from __future__ import annotations

import argparse
import csv
import logging
import sys
from datetime import datetime, timezone
from pathlib import Path

from vga_capture.image import frame_to_image
from vga_capture.protocol import (
    Packet,
    PacketType,
    ProtocolError,
    decode_sample_block,
    decode_telemetry,
    encode_packet,
)
from vga_capture.serial_client import iter_serial_packets

LOG = logging.getLogger("vga-viewer")


class TkPreview:
    """Неблокирующее окно предпросмотра на Tkinter (если доступен GUI)."""

    def __init__(self) -> None:
        import tkinter as tk
        from PIL import ImageTk

        self._image_tk = ImageTk
        self.root = tk.Tk()
        self.root.title("VGA Capture — preview")
        self.label = tk.Label(self.root, text="Ожидание кадра…")
        self.label.pack(padx=12, pady=12)
        self._photo = None

    def show(self, image) -> None:
        self._photo = self._image_tk.PhotoImage(image)
        self.label.configure(image=self._photo, text="")
        self.root.update_idletasks()
        self.root.update()


class CaptureWriter:
    """Сохраняет кадры и sample-блоки без потери исходного payload."""

    def __init__(self, output_dir: Path, save_raw: bool) -> None:
        self.output_dir = output_dir
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.save_raw = save_raw
        self.frame_count = 0
        self.sample_file = self.output_dir / "samples.csv"
        self._sample_stream = self.sample_file.open("a", newline="", encoding="utf-8")
        self._sample_writer = csv.writer(self._sample_stream)
        if self.sample_file.stat().st_size == 0:
            self._sample_writer.writerow(
                ["host_time_utc", "block_sample_rate_hz", "channel", "value_8bit"]
            )

    def close(self) -> None:
        self._sample_stream.close()

    def save_frame(self, packet: Packet, preview: TkPreview | None) -> None:
        image = frame_to_image(packet)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ")
        stem = f"frame_{packet.sequence:08d}_{stamp}"
        png_path = self.output_dir / f"{stem}.png"
        image.save(png_path)
        if self.save_raw:
            raw_path = self.output_dir / f"{stem}.raw"
            raw_path.write_bytes(packet.payload)
        self.frame_count += 1
        LOG.info(
            "Кадр %s: %dx%d, format=%d, PNG=%s",
            packet.sequence,
            packet.width,
            packet.height,
            packet.pixel_format,
            png_path,
        )
        if preview is not None:
            preview.show(image)

    def save_samples(self, packet: Packet) -> None:
        block = decode_sample_block(packet.payload)
        now = datetime.now(timezone.utc).isoformat()
        self._sample_writer.writerows(
            (now, block.sample_rate_hz, channel, value)
            for channel, value in block.samples
        )
        self._sample_stream.flush()


def print_telemetry(packet: Packet) -> None:
    telemetry = decode_telemetry(packet.payload)

    def period_hz(period_us: int) -> str:
        return f"{1_000_000 / period_us:.2f} Hz" if period_us else "нет сигнала"

    LOG.info(
        "SYNC: H=%s (%d имп.), V=%s (%d имп.); ADC=%d samp/s; "
        "RGB raw min/max R=%s/%s G=%s/%s B=%s/%s; samples=%d",
        period_hz(telemetry.hsync_period_us),
        telemetry.hsync_count,
        period_hz(telemetry.vsync_period_us),
        telemetry.vsync_count,
        telemetry.sample_rate_hz,
        telemetry.red_min,
        telemetry.red_max,
        telemetry.green_min,
        telemetry.green_max,
        telemetry.blue_min,
        telemetry.blue_max,
        telemetry.interval_sample_count,
    )


def make_demo_packet(sequence: int = 1) -> Packet:
    """Создаёт тестовый RGB24 кадр для проверки host без аппаратуры."""
    from vga_capture.protocol import PacketDecoder

    width, height = 160, 120
    payload = bytearray(width * height * 3)
    for y in range(height):
        for x in range(width):
            i = (y * width + x) * 3
            payload[i] = (x * 255) // max(1, width - 1)
            payload[i + 1] = (y * 255) // max(1, height - 1)
            payload[i + 2] = 220 if ((x // 10 + y // 10) % 2) else 32
    wire = encode_packet(
        PacketType.FRAME,
        bytes(payload),
        sequence=sequence,
        width=width,
        height=height,
        samples_per_line=width,
        pixel_format=2,
    )
    decoded = PacketDecoder().feed(wire)
    if len(decoded) != 1:
        raise RuntimeError("Внутренняя ошибка: тестовый пакет не декодировался")
    return decoded[0]


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="VGA Capture viewer: UART telemetry, samples and frame packets."
    )
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--port", help="UART/USB-serial порт, например COM5")
    source.add_argument("--simulate", action="store_true", help="Сохранить тестовый кадр без платы")
    parser.add_argument("--baud", type=int, default=2_000_000, help="Скорость UART (по умолчанию 2 Мбит/с)")
    parser.add_argument("--out", type=Path, default=Path("captures"), help="Каталог результатов")
    parser.add_argument("--no-window", action="store_true", help="Не открывать окно предпросмотра")
    parser.add_argument("--no-raw", action="store_true", help="Не сохранять дополнительный RAW-файл кадра")
    parser.add_argument("--max-frames", type=int, default=0, help="Завершить после N кадров; 0 — без ограничения")
    parser.add_argument("--log-level", default="INFO", choices=["DEBUG", "INFO", "WARNING", "ERROR"])
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(asctime)s %(levelname)s %(message)s",
    )
    writer = CaptureWriter(args.out, save_raw=not args.no_raw)
    preview: TkPreview | None = None

    try:
        if not args.no_window:
            try:
                preview = TkPreview()
            except Exception as exc:  # GUI необязателен: сохраняем файлы и без него.
                LOG.warning("Окно предпросмотра недоступно: %s", exc)

        if args.simulate:
            packet = make_demo_packet()
            writer.save_frame(packet, preview)
            LOG.info("Тестовый кадр создан. Аппаратное подключение не выполнялось.")
            return 0

        LOG.info("Открываю %s на %d бод; выход: %s", args.port, args.baud, args.out)
        for packet in iter_serial_packets(args.port, args.baud):
            try:
                if packet.packet_type == PacketType.FRAME:
                    writer.save_frame(packet, preview)
                    if args.max_frames and writer.frame_count >= args.max_frames:
                        break
                elif packet.packet_type == PacketType.TELEMETRY:
                    print_telemetry(packet)
                elif packet.packet_type == PacketType.SAMPLE_BLOCK:
                    writer.save_samples(packet)
                    LOG.debug("Sample block: %d пар", packet.width)
                elif packet.packet_type == PacketType.ERROR:
                    code = int.from_bytes(packet.payload[:2], "little") if len(packet.payload) >= 2 else -1
                    LOG.error("Ошибка firmware, код 0x%04X", code)
                else:
                    LOG.warning("Неизвестный тип пакета: 0x%02X", packet.packet_type)
            except (ProtocolError, OSError, ValueError) as exc:
                LOG.error("Пакет %d отклонён: %s", packet.sequence, exc)
    except KeyboardInterrupt:
        LOG.info("Остановлено пользователем")
    except RuntimeError as exc:
        LOG.error("%s", exc)
        return 2
    finally:
        writer.close()

    return 0


if __name__ == "__main__":
    sys.exit(main())
