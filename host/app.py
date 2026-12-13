#!/usr/bin/env python3
"""VGA Capture Studio desktop GUI."""
from __future__ import annotations

import csv
import queue
import threading
from datetime import datetime, timezone
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, ttk

from PIL import ImageTk
from viewer import make_demo_packet
from vga_capture.formatting import format_frequency
from vga_capture.image import frame_to_image
from vga_capture.protocol import Packet, PacketType, ProtocolError, decode_sample_block, decode_telemetry

BG = "#0b1018"
PANEL = "#121b27"
PANEL2 = "#1a2939"
TEXT = "#edf4fb"
MUTED = "#91a4b8"
ACCENT = "#59d6a5"
WARN = "#f3bf68"


class SerialReader(threading.Thread):
    """UART reader; never touches Tk widgets from its worker thread."""

    def __init__(self, port: str, baud: int, events: queue.Queue) -> None:
        super().__init__(daemon=True)
        self.port, self.baud, self.events = port, baud, events
        self.stop_event = threading.Event()
        self.connection = None

    def stop(self) -> None:
        self.stop_event.set()
        if self.connection is not None:
            try:
                self.connection.close()
            except Exception:
                pass

    def run(self) -> None:
        try:
            import serial
            from vga_capture.protocol import PacketDecoder
            decoder = PacketDecoder()
            with serial.Serial(self.port, self.baud, timeout=0.2) as connection:
                self.connection = connection
                self.events.put(("connected", self.port))
                while not self.stop_event.is_set():
                    data = connection.read(8192)
                    if data:
                        for packet in decoder.feed(data):
                            self.events.put(("packet", packet))
        except Exception as exc:
            if not self.stop_event.is_set():
                self.events.put(("error", str(exc)))
        finally:
            self.connection = None
            self.events.put(("stopped", self.port))


class VgaCaptureApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        root.title("VGA Capture Studio")
        root.geometry("1160x760")
        root.minsize(920, 620)
        root.configure(bg=BG)
        self.events = queue.Queue()
        self.worker = None
        self.photo = None
        self.frames = 0
        self.port = tk.StringVar()
        self.baud = tk.StringVar(value="2000000")
        self.output = tk.StringVar(value=str(Path.cwd() / "captures"))
        self.save_raw = tk.BooleanVar(value=True)
        self.status = tk.StringVar(value="Не подключено")
        self.hsync = tk.StringVar(value="—")
        self.vsync = tk.StringVar(value="—")
        self.adc = tk.StringVar(value="—")
        self.frame_total = tk.StringVar(value="0")
        self._build()
        self.refresh_ports()
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.after(80, self.poll)

    def _build(self) -> None:
        header = tk.Frame(self.root, bg=BG)
        header.pack(fill="x", padx=22, pady=(18, 12))
        tk.Label(header, text="VGA Capture", bg=BG, fg=TEXT,
                 font=("Segoe UI Semibold", 23)).pack(side="left")
        tk.Label(header, text="STUDIO · ALPHA", bg=BG, fg=ACCENT,
                 font=("Segoe UI", 10, "bold")).pack(side="left", padx=14, pady=(8, 0))
        tk.Label(header, text="Диагностика · захват · просмотр", bg=BG, fg=MUTED,
                 font=("Segoe UI", 10)).pack(side="right", pady=(10, 0))

        body = tk.Frame(self.root, bg=BG)
        body.pack(fill="both", expand=True, padx=22, pady=(0, 12))
        body.grid_columnconfigure(0, minsize=285)
        body.grid_columnconfigure(1, weight=1)
        body.grid_rowconfigure(0, weight=1)

        left = tk.Frame(body, bg=PANEL, highlightthickness=1, highlightbackground="#26384b")
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        tk.Label(left, text="Подключение", bg=PANEL, fg=TEXT,
                 font=("Segoe UI Semibold", 13)).pack(anchor="w", padx=16, pady=(18, 12))
        self._label(left, "COM-порт")
        row = tk.Frame(left, bg=PANEL)
        row.pack(fill="x", padx=16, pady=(4, 12))
        self.port_combo = ttk.Combobox(row, textvariable=self.port, state="readonly")
        self.port_combo.pack(side="left", fill="x", expand=True)
        self._button(row, "↻", self.refresh_ports).pack(side="left", padx=(6, 0))
        self._label(left, "Скорость UART")
        ttk.Combobox(left, textvariable=self.baud, state="readonly",
                     values=("115200", "460800", "921600", "1500000", "2000000")
                     ).pack(fill="x", padx=16, pady=(4, 12))
        self._label(left, "Папка сохранения")
        outrow = tk.Frame(left, bg=PANEL)
        outrow.pack(fill="x", padx=16, pady=(4, 10))
        tk.Entry(outrow, textvariable=self.output, bg=PANEL2, fg=TEXT,
                 insertbackground=TEXT, relief="flat", font=("Segoe UI", 9)
                 ).pack(side="left", fill="x", expand=True, ipady=7)
        self._button(outrow, "…", self.choose_output).pack(side="left", padx=(6, 0))
        tk.Checkbutton(left, text="Сохранять RAW вместе с PNG", variable=self.save_raw,
                       bg=PANEL, fg=MUTED, activebackground=PANEL, activeforeground=TEXT,
                       selectcolor=PANEL2, font=("Segoe UI", 9)
                       ).pack(anchor="w", padx=16, pady=(0, 12))
        self.connect_button = tk.Button(left, text="Подключить устройство",
            command=self.toggle_connection, bg=ACCENT, fg="#07130f",
            activebackground="#79e8bd", relief="flat", font=("Segoe UI Semibold", 10),
            cursor="hand2", pady=10)
        self.connect_button.pack(fill="x", padx=16, pady=(0, 8))
        tk.Button(left, text="Запустить демонстрацию", command=self.demo,
            bg=PANEL2, fg=TEXT, activebackground="#24364a", relief="flat",
            font=("Segoe UI", 9), cursor="hand2", pady=9
            ).pack(fill="x", padx=16)
        self._label(left, "Состояние")
        tk.Label(left, textvariable=self.status, bg=PANEL, fg=WARN,
                 font=("Segoe UI Semibold", 10), wraplength=250, justify="left"
                 ).pack(anchor="w", padx=16, pady=(4, 16))
        tk.Label(left, text="ESP32-S3 сейчас передаёт телеметрию и низкочастотные RGB-выборки. Полный видеокадр требует внешнего ADC/FPGA тракта.",
                 bg=PANEL, fg=MUTED, wraplength=250, justify="left",
                 font=("Segoe UI", 8)).pack(side="bottom", anchor="w", padx=16, pady=16)

        right = tk.Frame(body, bg=BG)
        right.grid(row=0, column=1, sticky="nsew")
        right.grid_columnconfigure(0, weight=1)
        right.grid_rowconfigure(1, weight=1)
        stats = tk.Frame(right, bg=BG)
        stats.grid(row=0, column=0, sticky="ew", pady=(0, 12))
        for i in range(4):
            stats.grid_columnconfigure(i, weight=1)
        self._stat(stats, 0, "КАДРЫ", self.frame_total)
        self._stat(stats, 1, "HSYNC", self.hsync)
        self._stat(stats, 2, "VSYNC", self.vsync)
        self._stat(stats, 3, "ADC", self.adc)

        preview = tk.Frame(right, bg=PANEL, highlightthickness=1, highlightbackground="#26384b")
        preview.grid(row=1, column=0, sticky="nsew")
        preview.grid_columnconfigure(0, weight=1)
        preview.grid_rowconfigure(1, weight=1)
        tk.Label(preview, text="ПРЕДПРОСМОТР", bg=PANEL, fg=MUTED,
                 font=("Segoe UI Semibold", 9)).grid(row=0, column=0, sticky="w", padx=16, pady=(14, 6))
        self.preview = tk.Label(preview, text="Нет входящего видеокадра\n\nЗапусти демонстрацию для проверки интерфейса",
            bg="#080d13", fg=MUTED, font=("Segoe UI", 12), justify="center")
        self.preview.grid(row=1, column=0, sticky="nsew", padx=14, pady=8)
        self.frame_info = tk.StringVar(value="Ожидание изображения")
        tk.Label(preview, textvariable=self.frame_info, bg=PANEL, fg=MUTED,
                 font=("Segoe UI", 9)).grid(row=2, column=0, sticky="w", padx=16, pady=(5, 14))

        log_panel = tk.Frame(self.root, bg=PANEL, highlightthickness=1, highlightbackground="#26384b")
        log_panel.pack(fill="x", padx=22, pady=(0, 18))
        tk.Label(log_panel, text="ЖУРНАЛ СОБЫТИЙ", bg=PANEL, fg=MUTED,
                 font=("Segoe UI Semibold", 9)).pack(anchor="w", padx=14, pady=(9, 3))
        self.log = tk.Text(log_panel, height=5, bg="#080d13", fg="#b8c9d9",
            insertbackground=TEXT, relief="flat", wrap="word",
            font=("Consolas", 9), state="disabled")
        self.log.pack(fill="x", padx=12, pady=(0, 10))
        self.log_message("Приложение запущено. Физическое устройство не проверялось.")

    @staticmethod
    def _label(parent, text):
        tk.Label(parent, text=text, bg=PANEL, fg=MUTED,
                 font=("Segoe UI", 9)).pack(anchor="w", padx=16)

    @staticmethod
    def _button(parent, text, command):
        return tk.Button(parent, text=text, command=command, width=3, bg=PANEL2,
                         fg=TEXT, activebackground="#24364a", relief="flat", cursor="hand2")

    @staticmethod
    def _stat(parent, column, title, variable):
        card = tk.Frame(parent, bg=PANEL, highlightthickness=1, highlightbackground="#26384b")
        card.grid(row=0, column=column, sticky="ew", padx=(0 if column == 0 else 6, 0))
        tk.Label(card, text=title, bg=PANEL, fg=MUTED,
                 font=("Segoe UI Semibold", 8)).pack(anchor="w", padx=12, pady=(10, 2))
        tk.Label(card, textvariable=variable, bg=PANEL, fg=TEXT,
                 font=("Segoe UI Semibold", 13)).pack(anchor="w", padx=12, pady=(0, 10))

    def log_message(self, message: str) -> None:
        self.log.configure(state="normal")
        self.log.insert("end", f"[{datetime.now():%H:%M:%S}] {message}\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def refresh_ports(self) -> None:
        try:
            from serial.tools import list_ports
            ports = [p.device for p in list_ports.comports()]
        except Exception as exc:
            ports = []
            self.log_message(f"Не удалось прочитать список портов: {exc}")
        self.port_combo["values"] = ports
        if ports and self.port.get() not in ports:
            self.port.set(ports[0])
        elif not ports:
            self.port.set("")
        self.log_message(f"Найдено COM/serial портов: {len(ports)}")

    def choose_output(self) -> None:
        selected = filedialog.askdirectory(initialdir=self.output.get() or str(Path.cwd()))
        if selected:
            self.output.set(selected)

    def toggle_connection(self) -> None:
        if self.worker is not None:
            self.worker.stop()
            self.connect_button.configure(state="disabled", text="Отключение…")
            self.status.set("Отключение…")
            return
        if not self.port.get():
            self.status.set("COM-порт не выбран")
            self.log_message("Выбери COM-порт и обнови список устройств.")
            return
        try:
            baud = int(self.baud.get())
        except ValueError:
            self.log_message("Некорректная скорость UART.")
            return
        self.worker = SerialReader(self.port.get(), baud, self.events)
        self.worker.start()
        self.connect_button.configure(state="disabled", text="Подключение…")
        self.status.set(f"Подключение к {self.port.get()}…")
        self.log_message(f"Открываю {self.port.get()} на {baud} бод.")

    def demo(self) -> None:
        if self.worker is not None:
            self.log_message("Сначала отключи устройство для запуска демонстрации.")
            return
        self.handle_packet(make_demo_packet())
        self.status.set("ДЕМО — синтетическое изображение, не VGA")
        self.log_message("Синтетический RGB24 кадр создан; физический источник не подключался.")

    def poll(self) -> None:
        try:
            while True:
                kind, value = self.events.get_nowait()
                if kind == "connected":
                    self.status.set(f"Подключено: {value}")
                    self.connect_button.configure(state="normal", text="Отключить устройство")
                    self.log_message(f"Порт {value} открыт.")
                elif kind == "packet":
                    self.handle_packet(value)
                elif kind == "error":
                    self.status.set("Ошибка подключения")
                    self.log_message(f"Ошибка UART: {value}")
                elif kind == "stopped":
                    self.worker = None
                    self.connect_button.configure(state="normal", text="Подключить устройство")
                    if self.status.get().startswith("Отключение"):
                        self.status.set("Не подключено")
                    self.log_message(f"Порт {value} закрыт.")
        except queue.Empty:
            pass
        self.root.after(80, self.poll)

    def handle_packet(self, packet: Packet) -> None:
        try:
            if packet.packet_type == PacketType.FRAME:
                image = frame_to_image(packet)
                folder = Path(self.output.get()).expanduser()
                folder.mkdir(parents=True, exist_ok=True)
                stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ")
                stem = f"frame_{packet.sequence:08d}_{stamp}"
                image.save(folder / f"{stem}.png")
                if self.save_raw.get():
                    (folder / f"{stem}.raw").write_bytes(packet.payload)
                self.frames += 1
                self.frame_total.set(str(self.frames))
                image.thumbnail((1024, 560))
                self.photo = ImageTk.PhotoImage(image)
                self.preview.configure(image=self.photo, text="")
                self.frame_info.set(f"{packet.width} × {packet.height} · seq {packet.sequence} · {folder}")
                self.log_message(f"Кадр {packet.sequence}: {packet.width}×{packet.height}, PNG сохранён.")
            elif packet.packet_type == PacketType.TELEMETRY:
                data = decode_telemetry(packet.payload)
                self.hsync.set(format_frequency(data.hsync_period_us))
                self.vsync.set(format_frequency(data.vsync_period_us))
                self.adc.set(f"{data.sample_rate_hz:,} s/s".replace(",", " "))
                self.status.set("Телеметрия поступает")
            elif packet.packet_type == PacketType.SAMPLE_BLOCK:
                block = decode_sample_block(packet.payload)
                folder = Path(self.output.get()).expanduser()
                folder.mkdir(parents=True, exist_ok=True)
                path = folder / "samples.csv"
                new_file = not path.exists() or path.stat().st_size == 0
                with path.open("a", newline="", encoding="utf-8") as stream:
                    writer = csv.writer(stream)
                    if new_file:
                        writer.writerow(("host_time_utc", "block_sample_rate_hz", "channel", "value_8bit"))
                    now = datetime.now(timezone.utc).isoformat()
                    writer.writerows((now, block.sample_rate_hz, ch, val) for ch, val in block.samples)
            elif packet.packet_type == PacketType.ERROR:
                code = int.from_bytes(packet.payload[:2], "little") if len(packet.payload) >= 2 else -1
                self.log_message(f"Firmware сообщила об ошибке 0x{code:04X}.")
            else:
                self.log_message(f"Неизвестный тип пакета: 0x{packet.packet_type:02X}.")
        except (ProtocolError, OSError, ValueError) as exc:
            self.log_message(f"Пакет {packet.sequence} отклонён: {exc}")

    def close(self) -> None:
        if self.worker is not None:
            self.worker.stop()
        self.root.destroy()


def main() -> None:
    root = tk.Tk()
    VgaCaptureApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
