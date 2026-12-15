from vga_capture.stream_health import StreamHealth


def test_telemetry_does_not_refresh_a_stalled_video():
    stream = StreamHealth()
    assert stream.state(10) == "waiting"
    stream.telemetry(10)
    assert stream.state(10) == "telemetry"
    stream.frame(11)
    assert stream.state(11) == "live"
    stream.telemetry(13)
    assert stream.state(13) == "telemetry"
    assert stream.last_frame == 11
    assert stream.rate(13) is None
    stream.frame(14)
    assert stream.state(14) == "live"
    assert stream.state(16) == "stalled"


def test_rate_uses_recent_decode_times_and_handles_batched_frames():
    stream = StreamHealth()
    stream.frame(10.0)
    stream.frame(10.0)
    assert stream.rate(10.25) is None
    stream.frame(10.5)
    assert stream.rate(10.75) == 4
    assert stream.rate(12.0) is None
    assert stream.last_frame == 10.5
