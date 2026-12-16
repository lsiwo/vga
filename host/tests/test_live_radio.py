import socket
import struct

import numpy as np

from vga_capture import radio


def test_tuning_packets_and_signed_ppm():
    data = radio.settings(radio.Tuning(99_500_000, 22.9, -12))
    assert list(struct.iter_unpack(">BI", data)) == [(1, 99_500_000),(5, 2**32-12),(3, 1),(4, 229)]


def test_protocol_header_and_interleaved_iq():
    client, server = socket.socketpair()
    with client, server:
        server.sendall(b"RTL0"+struct.pack(">II", 5, 29)+bytes([128, 255, 0, 127]))
        assert radio.tuner_header(client) == 5
        iq = radio.u8_iq(radio.read_exact(client, 4))
    assert np.allclose(iq, [1/255+1j, -1-1j/255])


def test_frequency_dial_moves_synthetic_carrier():
    a = radio.spectrum(radio.test_signal(0, 100_100_000))
    b = radio.spectrum(radio.test_signal(0, 100_080_000))
    axis = np.fft.fftshift(np.fft.fftfreq(radio.FFT, 1/radio.SAMPLE_RATE))
    def center(db):
        strength = np.where(db > -29, 10**(db/10), 0)
        return np.dot(axis, strength) / strength.sum()
    measured = center(b) - center(a)
    assert abs(measured - 20_000) < 600


def test_fm_demod_has_expected_audio_frequency():
    demod = radio.Demod("WFM")
    blocks = [demod.samples(radio.test_signal(i*radio.BLOCK, 100_130_000)) for i in range(7)]
    audio = np.concatenate(blocks[2:])
    assert len(audio) == 4800
    assert np.isfinite(audio).all()
    peak = np.argmax(abs(np.fft.rfft(audio*np.hanning(len(audio)))))
    assert peak * 48000 / len(audio) == 1000


def test_wav_round_trip(tmp_path):
    path = tmp_path / "iq.wav"
    with radio.open_recording(path) as output:
        output.writeframesraw(radio.iq_pcm16(radio.test_signal(0,100_130_000)))
    from vga_capture.iq import analyze_wav
    spectrum = analyze_wav(path)
    assert spectrum.sample_rate == radio.SAMPLE_RATE
    assert spectrum.duration == .02
