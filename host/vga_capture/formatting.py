"""Pure formatting helpers shared by the GUI and tests."""

def format_frequency(period_us: int) -> str:
    """Convert a measured signal period in microseconds to a readable frequency."""
    if period_us <= 0:
        return "—"
    frequency = 1_000_000.0 / period_us
    if frequency >= 1000:
        return f"{frequency / 1000:.2f} kHz"
    return f"{frequency:.2f} Hz"
