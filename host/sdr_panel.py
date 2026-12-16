"""Интерфейс между VGA Studio и SDR++: локальный запуск и обмен I/Q WAV."""
from __future__ import annotations

import subprocess
import sys
import tkinter as tk
import wave
from pathlib import Path
from tkinter import filedialog
from vga_capture.iq import analyze_wav, write_demo


def radio_executable() -> Path:
    base = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[1]
    return base / "program" / "sdrpp" / "sdrpp.exe"


def launch_radio() -> subprocess.Popen:
    path = radio_executable()
    if sys.platform != "win32":
        raise OSError("Этот комплект рассчитан на Windows x64.")
    if not path.is_file():
        raise FileNotFoundError("Нет program/sdrpp/sdrpp.exe. Распакуй полный комплект.")
    # Никаких загружаемых команд и запуска через оболочку; SDR++ ищет res и modules рядом.
    return subprocess.Popen([str(path)], cwd=path.parent, shell=False)


class SdrPanel:
    def __init__(self, parent, app):
        self.app = app
        self.capture_dir = None
        self.spectrum = None
        self.process = None
        self.status = tk.StringVar(value="Открой запись I/Q или создай тестовый сигнал.")
        self.info = tk.StringVar(value="Показана относительная частота; центр приёма не угадывается.")
        app.label(parent, "SDR++  /  радиолаборатория", size=16, bold=True).pack(anchor="w", padx=16, pady=(14,6))
        app.label(parent, "VGA идёт через COM. Здесь отдельный спектр RTL-SDR из файла I/Q.",
                  fg="#a0b3c7", anchor="w", wraplength=480, justify="left").pack(fill="x", padx=16)
        bar = tk.Frame(parent, bg="#151e2a")
        bar.pack(fill="x", padx=16, pady=9)
        for title, action in (("Запустить SDR++", self.launch), ("Открыть I/Q WAV", self.open_file),
                              ("Создать демо I/Q", self.demo)):
            app.button(bar, title, action).pack(side="left", padx=(0,5))
        app.label(parent, var=self.status, anchor="w", wraplength=500, justify="left").pack(fill="x", padx=16)
        self.plot = tk.Canvas(parent, bg="#080d14", highlightthickness=0)
        self.plot.pack(fill="both", expand=True, padx=16, pady=9)
        self.plot.bind("<Configure>", lambda _event: self.draw())
        app.label(parent, var=self.info, fg="#a0b3c7", size=9, anchor="w", wraplength=500,
                  justify="left").pack(fill="x", padx=16, pady=(0,10))

    def launch(self):
        if self.process is not None and self.process.poll() is None:
            self.status.set("SDR++ уже запущен в своём окне.")
            return
        try:
            self.process = launch_radio()
            self.status.set("SDR++ запущен. Для записи выбери «Recorder → Baseband».")
        except OSError as exc:
            self.status.set(str(exc))

    def open_file(self):
        initial = self.capture_dir or self.app.output.get()
        selected = filedialog.askopenfilename(initialdir=initial, filetypes=[("WAV", "*.wav")])
        if selected:
            path = Path(selected)
            self.capture_dir = path.parent
            self.load(path)

    def demo(self):
        try:
            path = self.app.output_folder() / "SDR-DEMO_100000000Hz.wav"
            if not path.exists():
                write_demo(path)
            self.capture_dir = path.parent
            self.load(path)
        except (ValueError, OSError) as exc:
            self.status.set(f"Не удалось записать демо: {exc}")

    def load(self, path: Path):
        try:
            self.spectrum = analyze_wav(path)
            spec = self.spectrum
            self.status.set(path.name)
            self.info.set(f"{spec.sample_rate:,} отсч./с  ·  {spec.duration:.2f} с  ·  "
                          f"пик {spec.peak_hz:+.1f} Гц  ·  {spec.peak_dbfs:.1f} dBFS"
                          .replace(",", " "))
        except (ValueError, OSError, EOFError, wave.Error) as exc:
            self.spectrum = None
            self.status.set(f"Не удалось открыть I/Q WAV: {exc}")
            self.info.set("Поддерживается стерео PCM16: I в левом канале, Q в правом.")
        self.draw()

    def draw(self):
        canvas = self.plot
        canvas.delete("all")
        w, h = canvas.winfo_width(), canvas.winfo_height()
        if w < 150 or h < 75:
            return
        spec = self.spectrum
        if spec is None:
            canvas.create_text(w//2,h//2,text="Нет записи I/Q",fill="#a0b3c7")
            return
        left, right, top, bottom = 47, w-16, 12, h-26
        for level in (0,-20,-40,-60,-80):
            y = top - level * (bottom-top)/80
            canvas.create_line(left,y,right,y,fill="#26384a")
            canvas.create_text(left-4,y,text=str(level),fill="#a0b3c7",anchor="e")
        canvas.create_line((left+right)//2,top,(left+right)//2,bottom,fill="#26384a")
        for x, label, anchor in ((left,f"−{spec.sample_rate/2000:g} кГц","nw"),
                                 ((left+right)//2,"0","n"),(right,f"+{spec.sample_rate/2000:g} кГц","ne")):
            canvas.create_text(x,bottom+4,text=label,anchor=anchor,fill="#a0b3c7")
        count = right-left
        coords = []
        for column in range(count):
            low, high = column*len(spec.bins)//count, (column+1)*len(spec.bins)//count
            db = max(spec.bins[low:max(low+1,high)])
            coords.extend((left+column, top - max(-80,min(0,db))*(bottom-top)/80))
        canvas.create_line(*coords,fill="#60dfc4",width=1)
