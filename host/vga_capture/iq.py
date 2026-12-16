"""Небольшой анализатор стерео PCM16 WAV: левый канал I, правый Q."""
from __future__ import annotations

import cmath
import math
import struct
import wave
from dataclasses import dataclass
from pathlib import Path

FFT_SIZE = 4096


@dataclass(frozen=True)
class Spectrum:
    sample_rate: int
    duration: float
    peak_hz: float
    peak_dbfs: float
    bins: tuple[float, ...]


def fft(data: list[complex]) -> list[complex]:
    values = data.copy()
    n = len(values)
    j = 0
    for i in range(1, n):
        bit = n >> 1
        while j & bit:
            j ^= bit
            bit >>= 1
        j ^= bit
        if i < j:
            values[i], values[j] = values[j], values[i]
    step = 2
    while step <= n:
        for k in range(step // 2):
            w = cmath.rect(1.0, -math.tau * k / step)
            for i in range(k, n, step):
                b = w * values[i + step // 2]
                a = values[i]
                values[i], values[i + step // 2] = a + b, a - b
        step *= 2
    return values


def analyze_wav(path: Path) -> Spectrum:
    with wave.open(str(path), "rb") as recording:
        if recording.getnchannels() != 2 or recording.getsampwidth() != 2:
            raise ValueError("Нужен стерео WAV PCM16 с I и Q, не аудиозапись.")
        rate = recording.getframerate()
        duration = recording.getnframes() / rate
        raw = recording.readframes(FFT_SIZE)
    if len(raw) < FFT_SIZE * 4:
        raise ValueError(f"Нужно не меньше {FFT_SIZE} комплексных отсчётов.")
    window = [0.5 - 0.5 * math.cos(math.tau * i / FFT_SIZE) for i in range(FFT_SIZE)]
    values = [complex(i, q) * (window[k] / 32768.0)
              for k, (i, q) in enumerate(struct.iter_unpack("<hh", raw))]
    transformed = fft(values)
    shifted = transformed[FFT_SIZE // 2:] + transformed[:FFT_SIZE // 2]
    gain = sum(window)
    bins = tuple(20 * math.log10(max(abs(z) / gain, 1e-8)) for z in shifted)
    peak = max(range(FFT_SIZE), key=bins.__getitem__)
    return Spectrum(rate, duration, (peak - FFT_SIZE // 2) * rate / FFT_SIZE,
                    bins[peak], bins)


def write_demo(path: Path) -> None:
    rate = 48000
    freq = 6000
    frame = struct.Struct("<hh")
    period = b"".join(frame.pack(round(15000 * math.cos(math.tau * freq * k / rate)),
                                 round(15000 * math.sin(math.tau * freq * k / rate))) for k in range(8))
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as recording:
        recording.setparams((2, 2, rate, 0, "NONE", "not compressed"))
        recording.writeframes(period * (rate // 8))
