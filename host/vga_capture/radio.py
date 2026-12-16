"""Локальный RTL-TCP и базовый DSP для приёмного радиотракта."""
from __future__ import annotations

import math
import queue
import socket
import struct
import subprocess
import sys
import threading
import time
import wave
from dataclasses import dataclass
from pathlib import Path

import numpy as np

SAMPLE_RATE = 1_152_000
AUDIO_RATE = 48_000
BLOCK = 23_040  # 20 мс и кратно обоим коэффициентам децимации
FFT = 4096
ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2]))


@dataclass(frozen=True)
class Tuning:
    hz: int = 100_100_000
    gain: float | None = None
    ppm: int = 0


def command(code: int, value: int) -> bytes:
    return struct.pack(">BI", code, value & 0xffffffff)


def settings(value: Tuning) -> bytes:
    commands = [(1, value.hz), (5, value.ppm), (3, int(value.gain is not None))]
    if value.gain is not None:
        commands.append((4, round(value.gain * 10)))
    return b"".join(command(key, x) for key, x in commands)


def read_exact(sock: socket.socket, n: int) -> bytes:
    data = bytearray(n)
    offset = 0
    while offset < n:
        count = sock.recv_into(memoryview(data)[offset:])
        if not count:
            raise ConnectionError("RTL-SDR прекратил передачу.")
        offset += count
    return bytes(data)


def tuner_header(sock: socket.socket) -> int:
    magic, tuner, _ = struct.unpack(">4sII", read_exact(sock, 12))
    if magic != b"RTL0":
        raise ConnectionError("Некорректный ответ RTL-TCP.")
    return tuner


def u8_iq(data: bytes) -> np.ndarray:
    parts = (np.frombuffer(data, dtype=np.uint8).astype(np.float32) - 127.5) / 127.5
    return parts[::2] + 1j * parts[1::2]


def test_signal(sample_index: int, center: int) -> np.ndarray:
    t = (sample_index + np.arange(BLOCK)) / SAMPLE_RATE
    offset = 100_130_000 - center
    carrier = (0.55 * np.exp(2j * np.pi * (offset*t + 12*np.sin(2*np.pi*1000*t))))
    if abs(offset) > SAMPLE_RATE/2 - 100_000:
        carrier = np.zeros(BLOCK)
    return (carrier + 0.015*np.exp(2j*np.pi*6101*t)).astype(np.complex64)


def spectrum(iq: np.ndarray) -> np.ndarray:
    area = iq[:FFT]
    win = np.hanning(FFT)
    spec = np.fft.fftshift(np.fft.fft((area - area.mean()) * win))
    return 20*np.log10(np.maximum(abs(spec) / win.sum(), 1e-7))


def lowpass(cut: float, rate: int, taps: int) -> np.ndarray:
    x = np.arange(taps) - (taps - 1) / 2
    kernel = (2*cut/rate) * np.sinc((2*cut/rate)*x) * np.hamming(taps)
    return kernel/kernel.sum()


class FIR:
    def __init__(self, kernel):
        self.kernel = kernel
        self.history = np.zeros(len(kernel)-1, dtype=np.complex64)
        self.cache = {}

    def apply(self, block):
        full = np.concatenate((self.history, block))
        self.history = full[-len(self.history):]
        n = 1 << (len(full)+len(self.kernel)-2).bit_length()
        if n not in self.cache:
            self.cache[n] = np.fft.fft(self.kernel, n)
        y = np.fft.ifft(np.fft.fft(full, n) * self.cache[n])
        return y[len(self.history):len(self.history)+len(block)]


class Demod:
    """Моно WFM, NFM и AM; полоса и аудиофильтр переключаются вместе с режимом."""
    def __init__(self, mode):
        self.mode = mode
        cut = {"WFM": 95000, "NFM": 8500, "AM": 7500}[mode]
        self.channel = FIR(lowpass(cut, SAMPLE_RATE, 513))
        self.last = 0j
        rate = 192000
        out = lowpass(14500 if mode == "WFM" else 3500, rate, 113)
        if mode == "WFM":
            emphasis = np.exp(-np.arange(64) / (rate*50e-6))
            out = np.convolve(out, emphasis/emphasis.sum())
        self.audio = FIR(out)

    def samples(self, iq):
        band = self.channel.apply(iq)[::6]
        if self.mode == "AM":
            data = abs(band)
            data -= data.mean()
            scale = 2
        else:
            prev = np.concatenate(([self.last], band[:-1]))
            data = np.angle(band * np.conj(prev))
            self.last = band[-1]
            scale = 192000/(2*math.pi*(75000 if self.mode == "WFM" else 5000))
        return (self.audio.apply(data).real[::4] * scale).astype(np.float32)


def open_recording(path: Path) -> wave.Wave_write:
    fd = wave.open(str(path), "wb")
    fd.setparams((2, 2, SAMPLE_RATE, 0, "NONE", ""))
    return fd


def iq_pcm16(iq):
    stereo = np.column_stack((iq.real, iq.imag))
    return (np.clip(stereo, -1, 1)*32767).astype("<i2").tobytes()


class Receiver(threading.Thread):
    def __init__(self, value: Tuning, demo: bool, mode: str = "Без звука"):
        super().__init__(daemon=True)
        self.initial, self.demo, self.mode = value, demo, mode
        self.events: queue.SimpleQueue = queue.SimpleQueue()
        self.changes: queue.SimpleQueue = queue.SimpleQueue()
        self.stop_event = threading.Event()
        self.view = None
        self.volume = 0.35

    def stop(self):
        self.stop_event.set()

    def run(self):
        process = sock = audio = recording = None
        audio_fifo: queue.Queue = queue.Queue(maxsize=8)
        demod = None
        run_mode = None
        value = self.initial
        count = 0

        def audio_callback(outdata, frames, _t, _status):
            outdata.fill(0)
            try:
                mono = audio_fifo.get_nowait()
            except queue.Empty:
                return
            if len(mono) == frames:
                outdata[:, 0] = mono

        def choose_audio(mode):
            nonlocal audio, demod, run_mode
            if audio is not None:
                audio.close()
                audio = None
            while not audio_fifo.empty():
                try:
                    audio_fifo.get_nowait()
                except queue.Empty:
                    break
            run_mode = mode
            demod = None
            if mode != "Без звука":
                try:
                    import sounddevice
                    demod = Demod(mode)
                    audio = sounddevice.OutputStream(samplerate=AUDIO_RATE, channels=1,
                        dtype="float32", blocksize=BLOCK//24, callback=audio_callback)
                    audio.start()
                except Exception as exc:
                    demod = None
                    self.events.put(("hint", f"Звук недоступен: {exc}. Спектр продолжает работать."))

        try:
            if not self.demo:
                helper = ROOT / "rtl" / "rtl_tcp.exe"
                if not helper.is_file() or sys.platform != "win32":
                    raise FileNotFoundError("Нужен полный EXE для Windows с компонентом RTL-SDR.")
                with socket.socket() as temp:
                    temp.bind(("127.0.0.1", 0))
                    local_port = temp.getsockname()[1]
                process = subprocess.Popen([str(helper), "-a", "127.0.0.1",
                        "-p", str(local_port), "-s", str(SAMPLE_RATE), "-f", str(value.hz)],
                        cwd=helper.parent, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
                deadline = time.monotonic() + 4
                while not self.stop_event.is_set() and time.monotonic() < deadline:
                    if process.poll() is not None:
                        raise ConnectionError("RTL-SDR не открылся. Проверь USB, WinUSB и закрой другие SDR-программы.")
                    try:
                        sock = socket.create_connection(("127.0.0.1", local_port), timeout=0.2)
                        break
                    except OSError:
                        self.stop_event.wait(0.08)
                if self.stop_event.is_set():
                    return
                if sock is None:
                    raise ConnectionError("Нет ответа RTL-SDR. Проверь донгл и драйвер WinUSB.")
                sock.settimeout(1.5)
                if process.poll() is not None:
                    raise ConnectionError("Локальный приёмник завершился до подключения.")
                tuner_header(sock)
                sock.sendall(command(2, SAMPLE_RATE) + settings(value))
            self.events.put(("status", "Демо · синтетический сигнал" if self.demo else "RTL-SDR подключён. Ожидаю отсчёты…"))
            choose_audio(self.mode)
            while not self.stop_event.is_set():
                while True:
                    try:
                        kind, arg = self.changes.get_nowait()
                    except queue.Empty:
                        break
                    if kind == "tune":
                        if recording:
                            recording.close()
                            recording = None
                            self.events.put(("record", "Запись завершена при перестройке."))
                        value = arg
                        if sock:
                            sock.sendall(settings(value))
                            # Поток без временных меток: первые блоки после команды не показываем и не записываем.
                            for _ in range(5):
                                read_exact(sock, BLOCK*2)
                        if demod is not None:
                            demod = Demod(run_mode)
                        self.view = None
                    elif kind == "mode":
                        choose_audio(arg)
                    elif kind == "record":
                        if recording:
                            recording.close()
                            recording = None
                        if arg is not None:
                            recording = open_recording(arg)
                        self.events.put(("record", f"Запись: {arg.name}" if arg else "Запись завершена."))
                if sock:
                    iq = u8_iq(read_exact(sock, BLOCK*2))
                else:
                    iq = test_signal(count*BLOCK, value.hz)
                    self.stop_event.wait(0.02)
                if count % 5 == 0:
                    self.view = (value.hz, spectrum(iq), time.monotonic())
                if audio is not None and demod is not None:
                    pcm = np.clip(demod.samples(iq) * self.volume, -1, 1)
                    try:
                        audio_fifo.put_nowait(pcm)
                    except queue.Full:
                        pass
                if recording:
                    recording.writeframesraw(iq_pcm16(iq))
                count += 1
        except (OSError, RuntimeError, ValueError, wave.Error) as exc:
            if not self.stop_event.is_set():
                self.events.put(("error", str(exc)))
        finally:
            if sock:
                sock.close()
            if process is not None and process.poll() is None:
                process.terminate()
                try:
                    process.wait(2)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
            if audio is not None:
                try:
                    audio.close()
                except Exception:
                    pass
            if recording:
                try:
                    recording.close()
                except (OSError, wave.Error) as exc:
                    self.events.put(("error", f"Ошибка завершения WAV: {exc}"))
                self.events.put(("record", "Запись завершена."))
            self.events.put(("stopped", None))
