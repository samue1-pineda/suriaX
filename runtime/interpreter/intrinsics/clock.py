"""El reloj y esperar."""

from __future__ import annotations

from typing import Any


# --- stdlib/sistema/tiempo ----------------------------------------------------- #

def _sleep_ms(ms: Any) -> None:
    import time
    time.sleep(max(int(ms), 0) / 1000)


def _now_ms() -> int:
    import time
    return time.time_ns() // 1_000_000


def _clock_ns() -> int:
    import time
    return time.monotonic_ns()
