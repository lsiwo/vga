#!/usr/bin/env python3
"""VGA Capture Studio: инженерный монитор и диагностика UART."""
from __future__ import annotations

import argparse
import csv
import os
import queue
import subprocess
import sys
import threading
import time
import tkinter as tk
import traceback
from datetime import datetime, timezone
from pathlib import Path
from tkinter import filedialog, ttk

from PIL import Image, ImageTk
from sdr_panel import SdrPanel
from live_radio import LiveRadio
from viewer import make_demo_packet
from vga_capture.formatting import format_frequency
from vga_capture.image import frame_to_image
from vga_capture.stream_health import StreamHealth
from vga_capture.protocol import (PacketDecoder, PacketType, ProtocolError,
                                  decode_sample_block, decode_telemetry)

VERSION = "0.6.0-rtl-preview.1"
BG, PANEL, INPUT, LINE = "#0d131c", "#151e2a", "#202c3c", "#2d3b4d"
TEXT, MUTED, ACCENT, WARN = "#e9f0f8", "#a0b3c7", "#60dfc4", "#ffd17d"


def default_output() -> Path:
    """У portable-сборки результаты лежат рядом с EXE, а не в рабочем каталоге."""
    base = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path.cwd()
    return base / "captures"


class SerialReader(threading.Thread):
    def __init__(self, port: str, baud: int, events: queue.Queue) -> None:
        super().__init__(daemon=True)
        self.port, self.baud, self.events = port, baud, events
        self.stop_event = threading.Event()
        self.metrics = (0, 0, 0, 0, 0)

    def stop(self) -> None:
        self.stop_event.set()

    def run(self) -> None:
        byte_count = dropped = 0
        decoder = PacketDecoder()
        try:
            import serial
            with serial.Serial(self.port, self.baud, timeout=0.12) as connection:
                self.events.put(("connected", self.port))
                while not self.stop_event.is_set():
                    data = connection.read(min(8192, connection.in_waiting or 1))
                    byte_count += len(data)
                    if data:
                        received_at = time.monotonic()
                        for packet in decoder.feed(data):
                            try:
                                self.events.put_nowait(("packet", (packet, received_at)))
                            except queue.Full:
                                dropped += 1
                        self.metrics = (byte_count, decoder.packets_decoded, decoder.crc_errors,
                                        decoder.malformed_headers, dropped)
        except Exception as exc:
            if not self.stop_event.is_set():
                self.events.put(("error", str(exc)))
        finally:
            self.events.put(("stopped", self.metrics))


class VgaCaptureApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        root.title(f"VGA Capture Studio · {VERSION}")
        root.geometry("1120x720")
        root.minsize(900, 600)
        root.configure(bg=BG)
        self.events = queue.Queue(maxsize=96)
        self.worker = None
        self.image = self.photo = self.packet = None
        self.resize_job = None
        self.frames = 0
        self.health = StreamHealth()
        self.link_state = None
        self.link_open = False
        self.port_map: dict[str, str] = {}
        self.port = tk.StringVar()
        self.baud = tk.StringVar(value="2000000")
        self.output = tk.StringVar(value=str(default_output()))
        self.save_raw = tk.BooleanVar(value=False)
        self.csv_on = tk.BooleanVar(value=False)
        self.status = tk.StringVar(value="Нет подключения")
        self.source = tk.StringVar(value="НЕТ ИСТОЧНИКА")
        self.frame_info = tk.StringVar(value="Кадр не получен")
        self.frame_total = tk.StringVar(value="0")
        self.resolution = tk.StringVar(value="—")
        self.rate = tk.StringVar(value="—")
        self.hsync = tk.StringVar(value="—")
        self.vsync = tk.StringVar(value="—")
        self.adc = tk.StringVar(value="—")
        self.telemetry_status = tk.StringVar(value="Нет телеметрии")
        self.rgb = tk.StringVar(value="—")
        self.uart = [tk.StringVar(value="0") for _ in range(5)]
        self._build()
        root.bind("<Control-s>", lambda _event: self.save_snapshot())
        root.bind("<F5>", lambda _event: self.refresh_ports())
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.refresh_ports()
        root.after(60, self.poll)

    @staticmethod
    def label(parent, text="", *, var=None, fg=TEXT, size=10, bold=False, bg=PANEL, **kw):
        return tk.Label(parent, text=text, textvariable=var, bg=bg, fg=fg,
                        font=("Segoe UI Semibold" if bold else "Segoe UI", size), **kw)

    @staticmethod
    def button(parent, text, command, primary=False):
        return tk.Button(parent, text=text, command=command,
                         bg=ACCENT if primary else INPUT, fg=BG if primary else TEXT,
                         activebackground="#79ead4" if primary else LINE,
                         activeforeground=BG if primary else TEXT, disabledforeground=MUTED,
                         relief="flat", borderwidth=0, padx=13, pady=7,
                         font=("Segoe UI Semibold", 10), cursor="hand2")

    def _build(self) -> None:
        style = ttk.Style(self.root)
        style.theme_use("clam")
        style.configure("TNotebook", background=BG, borderwidth=0, tabmargins=(0, 0, 0, 6))
        style.configure("TNotebook.Tab", background=PANEL, foreground=MUTED, padding=(16, 9))
        style.map("TNotebook.Tab", background=[("selected", INPUT)], foreground=[("selected", ACCENT)])
        style.configure("TCombobox", foreground=TEXT, fieldbackground=INPUT, background=INPUT,
                        arrowcolor=ACCENT, padding=5)
        style.map("TCombobox", fieldbackground=[("readonly", INPUT)],
                  foreground=[("readonly", TEXT)], selectbackground=[("readonly", INPUT)],
                  selectforeground=[("readonly", TEXT)])
        self.root.option_add("*TCombobox*Listbox.background", PANEL)
        self.root.option_add("*TCombobox*Listbox.foreground", TEXT)
        head = tk.Frame(self.root, bg=BG)
        head.pack(fill="x", padx=20, pady=(14, 10))
        self.label(head, "VGA Capture Studio", bg=BG, size=22, bold=True).pack(side="left")
        self.label(head, "  /  UART · ИНЖЕНЕРНЫЙ МОНИТОР", bg=BG, fg=MUTED, size=9).pack(side="left")
        self.label(head, f"v{VERSION}   ·   Windows x64", bg=BG, fg=MUTED, size=9).pack(side="right")

        area = tk.Frame(self.root, bg=BG)
        area.pack(fill="both", expand=True, padx=20)
        area.grid_columnconfigure(0, minsize=275)
        area.grid_columnconfigure(1, weight=1)
        area.grid_rowconfigure(0, weight=1)
        sidebar = tk.Frame(area, bg=PANEL, highlightthickness=1, highlightbackground=LINE)
        sidebar.grid(row=0, column=0, sticky="nsew", padx=(0, 12))

        def section(caption):
            self.label(sidebar, caption, fg=ACCENT, size=9, bold=True).pack(
                anchor="w", padx=14, pady=(16, 7))

        def field(caption):
            self.label(sidebar, caption, fg=MUTED, size=9).pack(anchor="w", padx=14, pady=(4, 4))

        def fill(widget, bottom=6):
            widget.pack(fill="x", padx=14, pady=(0, bottom))

        section("01  /  ПОДКЛЮЧЕНИЕ")
        field("Устройство / COM-порт")
        self.port_combo = ttk.Combobox(sidebar, textvariable=self.port, state="readonly", width=26)
        fill(self.port_combo)
        self.refresh_button = self.button(sidebar, "Обновить порты  ·  F5", self.refresh_ports)
        fill(self.refresh_button)
        field("Скорость UART · бод")
        self.baud_combo = ttk.Combobox(sidebar, textvariable=self.baud, state="readonly",
                                      values=("115200", "460800", "921600", "1500000", "2000000"))
        fill(self.baud_combo, 10)
        self.connect_button = self.button(sidebar, "Подключить", self.toggle_connection, True)
        fill(self.connect_button)
        self.demo_button = self.button(sidebar, "Демо без оборудования", self.demo)
        fill(self.demo_button)

        section("02  /  СОХРАНЕНИЕ")
        field("Папка кадров и замеров")
        out = tk.Frame(sidebar, bg=PANEL)
        fill(out)
        tk.Entry(out, textvariable=self.output, bg=INPUT, fg=TEXT, insertbackground=TEXT,
                 relief="flat", font=("Segoe UI", 9), width=15).pack(side="left", fill="x", expand=True, ipady=6)
        self.button(out, "…", self.choose_output).pack(side="right", padx=(5, 0))
        for name, var in (("PNG + исходный RAW", self.save_raw), ("Записывать замеры ADC в CSV", self.csv_on)):
            tk.Checkbutton(sidebar, text=name, variable=var, bg=PANEL, fg=TEXT, selectcolor=INPUT,
                           activebackground=PANEL, activeforeground=TEXT, anchor="w",
                           font=("Segoe UI", 9)).pack(fill="x", padx=14)
        fill(self.button(sidebar, "Открыть папку", self.open_output), 10)

        self.tabs = ttk.Notebook(area)
        self.tabs.grid(row=0, column=1, sticky="nsew")
        monitor = tk.Frame(self.tabs, bg=BG)
        diag = tk.Frame(self.tabs, bg=PANEL)
        journal = tk.Frame(self.tabs, bg=PANEL)
        self.tabs.add(monitor, text="Монитор")
        self.tabs.add(diag, text="Диагностика")
        self.tabs.add(journal, text="Журнал")
        live = tk.Frame(self.tabs, bg=PANEL)
        self.tabs.add(live, text="Радио / RTL-SDR")
        self.live_radio = LiveRadio(live, self)
        sdr = tk.Frame(self.tabs, bg=PANEL)
        self.tabs.add(sdr, text="Файлы I/Q")
        self.sdr_panel = SdrPanel(sdr, self)
        metrics = tk.Frame(monitor, bg=BG)
        metrics.pack(fill="x", pady=(0, 8))
        for i, (title, value) in enumerate((("РАЗРЕШЕНИЕ", self.resolution),
                ("КАДРЫ UART", self.frame_total), ("ПРИЁМ, КАДР/С", self.rate))):
            tile = tk.Frame(metrics, bg=PANEL, highlightthickness=1, highlightbackground=LINE)
            tile.grid(row=0, column=i, sticky="ew", padx=(0 if i == 0 else 6, 0))
            metrics.grid_columnconfigure(i, weight=1, uniform="tile")
            self.label(tile, title, fg=MUTED, size=9).pack(anchor="w", padx=12, pady=(8, 0))
            self.label(tile, var=value, size=16, bold=True).pack(anchor="w", padx=12, pady=(1, 8))

        panel = tk.Frame(monitor, bg=PANEL, highlightthickness=1, highlightbackground=LINE)
        panel.pack(fill="both", expand=True)
        bar = tk.Frame(panel, bg=PANEL)
        bar.pack(fill="x", padx=12, pady=(7, 4))
        self.label(bar, var=self.source, fg=ACCENT, size=9, bold=True).pack(side="left")
        self.save_button = self.button(bar, "Сохранить кадр  ·  Ctrl+S", self.save_snapshot)
        self.save_button.configure(state="disabled")
        self.save_button.pack(side="right")
        self.preview = tk.Canvas(panel, bg="#080d14", highlightthickness=0, takefocus=0)
        self.preview.pack(fill="both", expand=True, padx=12, pady=(2, 4))
        self.preview.bind("<Configure>", self.schedule_render)
        self.label(panel, var=self.frame_info, fg=MUTED, size=9).pack(anchor="w", padx=12, pady=(3, 9))

        rows = (("HSYNC · частота строк", self.hsync), ("VSYNC · частота кадров источника", self.vsync),
                ("Телеметрия · состояние", self.telemetry_status),
                ("ADC · выборок в секунду", self.adc), ("RGB · диапазоны ADC", self.rgb),
                ("UART · принято байт", self.uart[0]), ("Пакеты с корректным CRC", self.uart[1]),
                ("Ошибки CRC32", self.uart[2]), ("Неверные заголовки", self.uart[3]),
                ("Пакеты, отброшенные очередью приложения", self.uart[4]))
        self.label(diag, "Линия синхронизации и транспорт", size=15, bold=True).pack(
            anchor="w", padx=16, pady=(14, 9))
        for i, (name, var) in enumerate(rows):
            color = INPUT if i % 2 == 0 else PANEL
            line = tk.Frame(diag, bg=color)
            line.pack(fill="x", padx=16)
            self.label(line, name, fg=MUTED, bg=color, size=9).pack(side="left", padx=10, pady=4)
            self.label(line, var=var, bg=color, bold=True, size=9).pack(side="right", padx=10, pady=4)
        self.label(diag, "ESP32-S3: синхронизация и ADC без изображения.\nСчётчики UART не измеряют кадры, пропущенные самой платой.",
                   fg=MUTED, size=9, justify="left", anchor="w").pack(fill="x", padx=16, pady=10)

        log_bar = tk.Frame(journal, bg=PANEL)
        log_bar.pack(fill="x", padx=14, pady=8)
        self.label(log_bar, "Последние 500 событий", fg=MUTED).pack(side="left")
        self.button(log_bar, "Копировать", self.copy_log).pack(side="right")
        log_area = tk.Frame(journal, bg=PANEL)
        log_area.pack(fill="both", expand=True, padx=14, pady=(0, 12))
        scroll = ttk.Scrollbar(log_area)
        scroll.pack(side="right", fill="y")
        self.log = tk.Text(log_area, bg="#080d14", fg=TEXT, relief="flat", wrap="word",
                           font=("Consolas", 10), state="disabled", yscrollcommand=scroll.set)
        self.log.pack(side="left", fill="both", expand=True)
        scroll.configure(command=self.log.yview)
        footer = tk.Frame(self.root, bg=BG)
        footer.pack(fill="x", padx=20, pady=(6, 12))
        self.label(footer, var=self.status, bg=BG, fg=WARN, bold=True).pack(side="left")
        self.label(footer, "UART v1   /   8N1   /   CRC32", bg=BG, fg=MUTED, size=9).pack(side="right")

    def log_message(self, message: str) -> None:
        self.log.configure(state="normal")
        self.log.insert("end", f"[{datetime.now():%H:%M:%S}] {message}\n")
        if int(self.log.index("end-1c").split(".")[0]) > 501:
            self.log.delete("1.0", "2.0")
        self.log.see("end")
        self.log.configure(state="disabled")

    def copy_log(self) -> None:
        self.root.clipboard_clear()
        self.root.clipboard_append(self.log.get("1.0", "end-1c"))

    def refresh_ports(self) -> None:
        if self.worker is not None:
            return
        try:
            from serial.tools import list_ports
            self.port_map = {f"{p.device}  ·  {p.description}": p.device
                             for p in sorted(list_ports.comports())}
        except Exception as exc:
            self.port_map = {}
            self.log_message(f"Не удалось прочитать список портов: {exc}")
        self.port_combo["values"] = list(self.port_map)
        if self.port.get() not in self.port_map:
            self.port.set(next(iter(self.port_map), ""))
        self.log_message(f"COM-порты: {len(self.port_map)}.")

    def output_folder(self) -> Path:
        text = self.output.get().strip()
        if not text:
            raise ValueError("выбери папку сохранения")
        return Path(text).expanduser().resolve()

    def choose_output(self) -> None:
        selected = filedialog.askdirectory(initialdir=self.output.get() or str(Path.cwd()))
        if selected:
            self.output.set(selected)

    def open_output(self) -> None:
        try:
            folder = self.output_folder()
            folder.mkdir(parents=True, exist_ok=True)
            if sys.platform == "win32":
                os.startfile(str(folder))
            else:
                subprocess.Popen(["xdg-open", str(folder)])
        except (OSError, ValueError) as exc:
            self.status.set(f"Папка недоступна: {exc}")
            self.log_message(f"Папка недоступна: {exc}")

    def set_busy(self, busy: bool) -> None:
        for field in (self.port_combo, self.baud_combo):
            field.configure(state="disabled" if busy else "readonly")
        for button in (self.demo_button, self.refresh_button):
            button.configure(state="disabled" if busy else "normal")

    def toggle_connection(self) -> None:
        if self.worker is not None:
            self.worker.stop()
            self.connect_button.configure(state="disabled", text="Отключение…")
            self.status.set("Отключение…")
            return
        port = self.port_map.get(self.port.get())
        if not port:
            self.status.set("Выбери COM-порт. Если его нет, нажми F5.")
            return
        baud = int(self.baud.get())
        self.image = self.packet = self.photo = None
        self.save_button.configure(state="disabled")
        self.frame_info.set("Кадр не получен")
        self.source.set(f"UART / {port}")
        self.frames = 0
        self.health = StreamHealth()
        self.link_state = None
        self.link_open = False
        self.telemetry_status.set("Нет телеметрии")
        self.frame_total.set("0")
        for var in (self.resolution, self.rate, self.hsync, self.vsync, self.adc, self.rgb):
            var.set("—")
        for var in self.uart:
            var.set("0")
        self.render()
        self.set_busy(True)
        self.connect_button.configure(text="Отключить")
        self.status.set(f"Открываю {port} · {baud} бод…")
        self.worker = SerialReader(port, baud, self.events)
        self.worker.start()

    def demo(self) -> None:
        if self.worker is None:
            self.show_frame(make_demo_packet(), demo=True)
            self.tabs.select(0)
            self.status.set("Демо: тестовое изображение, не захват VGA.")
            self.log_message("Открыт синтетический тестовый кадр.")

    def show_frame(self, packet, *, demo: bool) -> None:
        self.image = frame_to_image(packet)
        self.packet = packet
        if not demo:
            self.frames += 1
            self.frame_total.set(str(self.frames))
        self.source.set("ДЕМО / ТЕСТОВЫЙ КАДР" if demo else "UART / ВХОДЯЩИЙ КАДР")
        self.resolution.set(f"{packet.width} × {packet.height}")
        self.frame_info.set(f"{self.image.mode}   ·   пакет №{packet.sequence}   ·   {len(packet.payload):,} байт".replace(",", " "))
        self.save_button.configure(state="normal")
        self.schedule_render()

    def schedule_render(self, _event=None) -> None:
        if self.resize_job is None:
            self.resize_job = self.root.after(24, self.render)

    def render(self) -> None:
        self.resize_job = None
        self.preview.delete("all")
        w, h = self.preview.winfo_width(), self.preview.winfo_height()
        if w < 2 or h < 2:
            return
        if self.image is None:
            self.preview.create_text(w // 2, h // 2, text="Нет видеокадра\n\nПодключи UART или запусти демо",
                                     font=("Segoe UI", 12), fill=MUTED, justify="center")
            return
        scale = min(w / self.image.width, h / self.image.height)
        size = (max(1, int(self.image.width * scale)), max(1, int(self.image.height * scale)))
        fit = self.image.resize(size, Image.Resampling.NEAREST if scale >= 1 else Image.Resampling.LANCZOS)
        self.photo = ImageTk.PhotoImage(fit, master=self.root)
        self.preview.create_image(w // 2, h // 2, image=self.photo)

    def save_snapshot(self) -> None:
        if self.image is None or self.packet is None:
            return
        try:
            folder = self.output_folder()
            folder.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ")
            prefix = "demo" if self.source.get().startswith("ДЕМО") else "frame"
            path = folder / f"{prefix}_{self.packet.sequence:08d}_{stamp}.png"
            self.image.save(path)
            self.log_message(f"PNG: {path}")
            if self.save_raw.get():
                path.with_suffix(".raw").write_bytes(self.packet.payload)
            self.status.set(f"Сохранено: {path.name}")
        except (OSError, ValueError) as exc:
            self.status.set("Не удалось сохранить кадр.")
            self.log_message(f"Ошибка записи: {exc}")

    def set_metrics(self, values) -> None:
        for var, value in zip(self.uart, values):
            var.set(f"{value:,}".replace(",", " "))

    def poll(self) -> None:
        # Ограничиваем работу за один тик, чтобы UI отвечал и при шумном входе.
        try:
            for _ in range(24):
                kind, value = self.events.get_nowait()
                if kind == "connected":
                    if self.worker and not self.worker.stop_event.is_set():
                        self.link_open = True
                        self.status.set(f"{value}: открыт, ожидание данных")
                    self.log_message(f"{value} открыт.")
                elif kind == "packet":
                    self.handle_packet(*value)
                elif kind == "error":
                    self.status.set("Ошибка UART. Подробности в журнале.")
                    self.log_message(f"Ошибка UART: {value}")
                elif kind == "stopped":
                    self.set_metrics(value)
                    self.worker = None
                    self.link_open = False
                    self.set_busy(False)
                    self.connect_button.configure(state="normal", text="Подключить")
                    if not self.status.get().startswith("Ошибка UART"):
                        self.status.set("UART отключён")
                    self.rate.set("—")
                    self.telemetry_status.set("Порт закрыт")
                    if self.health.last_frame is not None:
                        self.source.set("UART / ПОСЛЕДНИЙ КАДР · ПОРТ ЗАКРЫТ")
                    self.log_message("Порт закрыт.")
        except queue.Empty:
            pass
        if self.worker is not None:
            self.set_metrics(self.worker.metrics)
            if self.link_open and not self.worker.stop_event.is_set():
                self.refresh_stream_status(time.monotonic())
        self.root.after(60, self.poll)

    def refresh_stream_status(self, now: float) -> None:
        state = self.health.state(now)
        labels = {
            "live": "Кадры поступают по UART",
            "telemetry": "Телеметрия поступает, свежих видеокадров нет",
            "stalled": "UART открыт, данные перестали поступать",
            "waiting": "UART открыт, ожидание данных",
        }
        if state != self.link_state:
            self.link_state = state
            self.status.set(labels[state])
        if state == "live":
            self.source.set("UART / ВХОДЯЩИЙ КАДР")
        elif self.health.last_frame is not None:
            age = max(0, now - self.health.last_frame)
            self.source.set(f"UART / ПОСЛЕДНИЙ КАДР · {age:.0f} с назад")
        else:
            self.source.set("UART / ТОЛЬКО ДИАГНОСТИКА" if state == "telemetry" else "UART / НЕТ КАДРА")
        last = self.health.last_telemetry
        self.telemetry_status.set(
            "Нет телеметрии" if last is None else
            "Обновляется" if self.health.fresh(last, now) else f"Последние данные {max(0, now - last):.0f} с назад"
        )
        rate = self.health.rate(now)
        self.rate.set(f"{rate:.1f}" if rate is not None else "—")

    def handle_packet(self, packet, received_at: float) -> None:
        try:
            if packet.packet_type == PacketType.FRAME:
                self.show_frame(packet, demo=False)
                self.health.frame(received_at)
            elif packet.packet_type == PacketType.TELEMETRY:
                data = decode_telemetry(packet.payload)
                self.hsync.set(format_frequency(data.hsync_period_us))
                self.vsync.set(format_frequency(data.vsync_period_us))
                self.adc.set(f"{data.sample_rate_hz:,}".replace(",", " "))
                if data.interval_sample_count:
                    self.rgb.set("  /  ".join(f"{lo}–{hi}" if lo <= hi else "—" for lo, hi in
                        ((data.red_min,data.red_max), (data.green_min,data.green_max), (data.blue_min,data.blue_max))))
                else:
                    self.rgb.set("—")
                self.health.telemetry(received_at)
            elif packet.packet_type == PacketType.SAMPLE_BLOCK and self.csv_on.get():
                block = decode_sample_block(packet.payload)
                folder = self.output_folder()
                folder.mkdir(parents=True, exist_ok=True)
                path = folder / "samples.csv"
                new = not path.exists() or path.stat().st_size == 0
                with path.open("a", newline="", encoding="utf-8") as stream:
                    writer = csv.writer(stream)
                    if new:
                        writer.writerow(("host_time_utc", "block_sample_rate_hz", "channel", "value_8bit"))
                    now = datetime.now(timezone.utc).isoformat()
                    writer.writerows((now, block.sample_rate_hz, ch, val) for ch, val in block.samples)
            elif packet.packet_type == PacketType.ERROR:
                code = int.from_bytes(packet.payload[:2], "little") if len(packet.payload) >= 2 else None
                self.log_message(f"Код прошивки 0x{code:04X}." if code is not None else "Неполный код ошибки прошивки.")
        except (ProtocolError, OSError, ValueError) as exc:
            self.log_message(f"Пакет №{packet.sequence}: {exc}")
            if packet.packet_type == PacketType.SAMPLE_BLOCK and isinstance(exc, (OSError, ValueError)):
                self.csv_on.set(False)

    def close(self) -> None:
        if self.live_radio.rx:
            self.live_radio.stop()
            self.live_radio.rx.join(3.8)
        if self.worker is not None:
            self.worker.stop()
        self.root.destroy()


def check_serial_ui(app) -> None:
    """Подставной UART: штатные reader, декодер и виджеты, без COM-устройства."""
    from unittest.mock import patch
    from vga_capture.protocol import TELEMETRY, encode_packet

    telemetry = encode_packet(PacketType.TELEMETRY, TELEMETRY.pack(
        100, 0, 0, 32, 16667, 1000, 0, 1, 0, 2, 0, 3, 10
    ))
    frame = encode_packet(PacketType.FRAME, b"123", sequence=2, width=1, height=1, pixel_format=2)
    damaged = frame[:-1] + bytes((frame[-1] ^ 1,))
    recovered = encode_packet(PacketType.FRAME, b"456", sequence=3, width=1, height=1, pixel_format=2)
    reader = SerialReader("FAKE-COM", 2000000, queue.Queue())
    chunks = iter((telemetry, frame, telemetry, damaged + recovered))

    class FakePort:
        in_waiting = 8192

        def __enter__(self):
            return self

        def __exit__(self, *_exc):
            return False

        def read(self, _size):
            result = next(chunks, b"")
            if not result:
                reader.stop()
            return result

    with patch("serial.Serial", return_value=FakePort()), patch(
            "time.monotonic", side_effect=(10.0, 11.0, 13.0, 14.0)):
        reader.run()
    if reader.metrics[1:] != (4, 1, 0, 0):
        raise AssertionError(f"Неверные счётчики UART: {reader.metrics}")

    app.refresh_stream_status(9)
    if app.link_state != "waiting":
        raise AssertionError("До первого пакета должен быть режим ожидания")
    expected = iter(("telemetry", "live", "telemetry", "live"))
    while not reader.events.empty():
        kind, payload = reader.events.get_nowait()
        if kind == "error":
            raise AssertionError(payload)
        if kind == "packet":
            packet, timestamp = payload
            app.handle_packet(packet, timestamp)
            app.refresh_stream_status(timestamp)
            if app.link_state != next(expected):
                raise AssertionError(f"Неожиданное состояние: {app.link_state}")
            if timestamp == 13.0 and ("ПОСЛЕДНИЙ КАДР" not in app.source.get() or not app.image):
                raise AssertionError("Устаревший кадр не помечен либо исчез")
    if app.packet.sequence != 3 or app.frames != 2:
        raise AssertionError("Кадр после ошибки CRC не принят")
    app.refresh_stream_status(16.0)
    if app.link_state != "stalled" or app.rate.get() != "—":
        raise AssertionError("Остановка входящих данных не обнаружена")


def self_test(report: Path) -> int:
    """Запуск интерфейса и кнопок из собранного EXE без COM-устройства."""
    report = report.resolve()
    report.mkdir(parents=True, exist_ok=True)
    root = None
    try:
        root = tk.Tk()
        app = VgaCaptureApp(root)
        app.output.set(str(report))
        app.save_raw.set(True)
        root.update()
        app.demo_button.invoke()
        app.render()
        if app.photo is None or app.frames != 0 or not app.source.get().startswith("ДЕМО"):
            raise AssertionError("Не появился предпросмотр или демо посчитано за входящий кадр")
        app.save_button.invoke()
        png, = report.glob("demo_*.png")
        with Image.open(png) as saved:
            if saved.size != (160, 120) or saved.mode != "RGB" or saved.tobytes() != app.packet.payload:
                raise AssertionError("Неверное содержимое PNG")
        if png.with_suffix(".raw").read_bytes() != app.packet.payload:
            raise AssertionError("Неверное содержимое RAW")
        import time
        app.tabs.select(3)
        app.live_radio.start(True)
        wait_until = time.monotonic() + 2
        while app.live_radio.latest is None and time.monotonic() < wait_until:
            root.update()
            time.sleep(.01)
        if app.live_radio.latest is None or app.live_radio.latest[0] != 100_100_000:
            raise AssertionError("Демо RTL-SDR не показало первый спектр.")
        app.live_radio.freq.set("100.080")
        app.live_radio.apply()
        wait_until = time.monotonic() + 2
        while app.live_radio.latest[0] != 100_080_000 and time.monotonic() < wait_until:
            root.update()
            time.sleep(.01)
        if app.live_radio.latest[0] != 100_080_000 or not app.live_radio.canvas.find_all():
            raise AssertionError("Демо RTL-SDR не отработало переключение частоты.")
        app.live_radio.stop()
        if app.live_radio.rx:
            app.live_radio.rx.join(2)
        app.tabs.select(4)
        app.sdr_panel.demo()
        root.update()
        spec = app.sdr_panel.spectrum
        if spec is None or spec.peak_hz != 6000 or not app.sdr_panel.plot.find_all():
            raise AssertionError("Не пройдена проверка импорта и спектра демонстрации I/Q.")
        check_serial_ui(app)
        if getattr(sys, "frozen", False) and "--self-test" in sys.argv:
            from vga_capture.radio import ROOT
            required = ("rtl/rtl_tcp.exe", "rtl/rtlsdr.dll", "driver/zadig-2.9.exe")
            for name in required:
                # Обычный CI строит тестовый GUI без USB-пакета.
                if (ROOT / "driver").is_dir() and (ROOT / name).read_bytes()[:2] != b"MZ":
                    raise AssertionError(f"Не прочитан встроенный компонент: {name}")
        (report / "result.txt").write_text(f"OK {VERSION}\n", encoding="utf-8")
        return 0
    except Exception:
        (report / "result.txt").write_text(traceback.format_exc(), encoding="utf-8")
        return 1
    finally:
        if root is not None:
            root.destroy()


def main() -> int:
    cli = argparse.ArgumentParser()
    cli.add_argument("--self-test", type=Path)
    args = cli.parse_args()
    if args.self_test:
        return self_test(args.self_test)
    root = tk.Tk()
    VgaCaptureApp(root)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
