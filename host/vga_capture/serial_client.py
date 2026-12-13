"""Минимальная обёртка над pyserial."""

from __future__ import annotations

from collections.abc import Iterator

from .protocol import Packet, PacketDecoder


def iter_serial_packets(
    port: str,
    baud_rate: int = 2_000_000,
    *,
    timeout: float = 0.1,
    read_size: int = 4096,
) -> Iterator[Packet]:
    """Читает UART и выдаёт только пакеты с корректной CRC32."""
    try:
        import serial
    except ImportError as exc:  # pragma: no cover - зависит от окружения
        raise RuntimeError(
            "Не установлен pyserial. Выполните: pip install -r requirements.txt"
        ) from exc

    decoder = PacketDecoder()
    try:
        with serial.Serial(port=port, baudrate=baud_rate, timeout=timeout) as connection:
            while True:
                chunk = connection.read(read_size)
                if not chunk:
                    continue
                yield from decoder.feed(chunk)
    except serial.SerialException as exc:
        raise RuntimeError(f"Не удалось открыть/читать порт {port}: {exc}") from exc
