from vga_capture.formatting import format_frequency


def test_frequency_formatting_handles_missing_signal() -> None:
    assert format_frequency(0) == "—"
    assert format_frequency(-1) == "—"


def test_frequency_formatting_uses_hz_and_khz() -> None:
    assert format_frequency(16667) == "60.00 Hz"
    assert format_frequency(32) == "31.25 kHz"
