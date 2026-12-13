"""Преобразование кадровых пакетов в изображения Pillow."""

from __future__ import annotations

from .protocol import Packet, PacketType, PixelFormat, ProtocolError


def frame_to_image(packet: Packet):
    """Создаёт PIL.Image из корректного FRAME-пакета."""
    if packet.packet_type != PacketType.FRAME:
        raise ProtocolError("Передан пакет не типа FRAME")
    if packet.width <= 0 or packet.height <= 0:
        raise ProtocolError("Размер кадра должен быть положительным")

    try:
        from PIL import Image
    except ImportError as exc:  # pragma: no cover - зависит от окружения
        raise RuntimeError("Для работы с PNG установите Pillow: pip install Pillow") from exc

    if packet.pixel_format == PixelFormat.RGB24:
        expected = packet.width * packet.height * 3
        if len(packet.payload) != expected:
            raise ProtocolError(
                f"RGB24 payload имеет {len(packet.payload)} байт, ожидалось {expected}"
            )
        return Image.frombytes("RGB", (packet.width, packet.height), packet.payload)

    if packet.pixel_format == PixelFormat.GRAY8:
        expected = packet.width * packet.height
        if len(packet.payload) != expected:
            raise ProtocolError(
                f"GRAY8 payload имеет {len(packet.payload)} байт, ожидалось {expected}"
            )
        return Image.frombytes("L", (packet.width, packet.height), packet.payload)

    raise ProtocolError(f"Неизвестный pixel_format: {packet.pixel_format}")
