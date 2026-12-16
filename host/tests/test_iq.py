import wave

import pytest

from vga_capture.iq import analyze_wav, write_demo


def test_demo_has_expected_positive_iq_tone(tmp_path):
    path = tmp_path / "demo.wav"
    write_demo(path)
    spec = analyze_wav(path)
    assert spec.sample_rate == 48000
    assert spec.duration == 1
    assert spec.peak_hz == 6000
    assert spec.peak_dbfs == pytest.approx(-6.787, abs=0.02)
    assert len(spec.bins) == 4096


def test_mono_audio_is_rejected(tmp_path):
    path = tmp_path / "mono.wav"
    with wave.open(str(path), "wb") as stream:
        stream.setparams((1, 2, 48000, 0, "NONE", ""))
        stream.writeframes(bytes(8192))
    with pytest.raises(ValueError, match="стерео"):
        analyze_wav(path)
