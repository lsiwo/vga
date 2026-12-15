"""Состояние видеопотока и телеметрии по монотонным часам приёмника."""
from collections import deque
from dataclasses import dataclass, field


@dataclass
class StreamHealth:
    window_seconds: float = 2.0
    last_frame: float | None = None
    last_telemetry: float | None = None
    _frames: deque[float] = field(default_factory=lambda: deque(maxlen=256))

    def frame(self, received_at: float) -> None:
        self.last_frame = received_at
        self._frames.append(received_at)

    def telemetry(self, received_at: float) -> None:
        self.last_telemetry = received_at

    def fresh(self, last: float | None, now: float) -> bool:
        return last is not None and 0 <= now - last < self.window_seconds

    def state(self, now: float) -> str:
        if self.fresh(self.last_frame, now):
            return "live"
        if self.fresh(self.last_telemetry, now):
            return "telemetry"
        if self.last_frame is not None or self.last_telemetry is not None:
            return "stalled"
        return "waiting"

    def rate(self, now: float) -> float | None:
        while self._frames and not self.fresh(self._frames[0], now):
            self._frames.popleft()
        if len(self._frames) < 2:
            return None
        span = self._frames[-1] - self._frames[0]
        return (len(self._frames) - 1) / span if span > 0 else None
