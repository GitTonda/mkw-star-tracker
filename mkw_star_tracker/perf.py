"""How well the game runs: emulation speed from the race timer.

While a race runs, the game's timer advances one frame per emulated frame. Comparing it
with the wall clock gives the real speed: 100% is full speed, 80% means Dolphin couldn't
keep up for that moment. Pure: feed it (time, race timer) samples, read the result.
"""
from __future__ import annotations

from dataclasses import dataclass

NTSC, PAL = 59.94, 50.0
SLOW = 0.95        # below this share of full speed counts as slow
DIP = 0.90         # a slowdown: a stretch below this
PAUSE_S = 0.4      # timer frozen this long: paused (menu, Home button), not slow


@dataclass(frozen=True)
class Speed:
    avg: float          # % of full speed over the race, pauses left out
    worst: float        # % over the slowest second
    slow_share: float   # % of racing time below 95%
    dips: int           # slowdowns: separate stretches below 90%
    seconds: float      # racing time measured

    def as_dict(self) -> dict:
        return {"avg": round(self.avg, 1), "worst": round(self.worst, 1), "slow_share": round(self.slow_share, 1),
                "dips": self.dips, "seconds": round(self.seconds, 1)}


class SpeedMeter:
    """One race at a time: add() samples while it runs, finish() gives its Speed."""

    def __init__(self) -> None:
        self.key = None
        self.samples: list[tuple[float, int]] = []

    def add(self, key, now: float, timer: int) -> None:
        if key != self.key:
            self.key, self.samples = key, []
        if self.samples and timer < self.samples[-1][1]:  # restarted: start over
            self.samples = []
        self.samples.append((now, timer))

    def finish(self) -> Speed | None:
        out = measure(self.samples)
        self.key, self.samples = None, []
        return out


def measure(samples: list[tuple[float, int]]) -> Speed | None:
    """Speed over a race from (seconds, frames) samples ~0.1 s apart."""
    spans, frozen = [], []  # (duration, frames) between samples; a run of frozen ones
    for (t0, f0), (t1, f1) in zip(samples, samples[1:]):
        dt, df = t1 - t0, f1 - f0
        if dt <= 0 or df < 0:
            continue
        if df == 0:
            frozen.append((dt, 0))
            continue
        if sum(d for d, _ in frozen) < PAUSE_S:  # a short hitch is slowness; a long freeze is a pause
            spans += frozen
        frozen = []
        spans.append((dt, df))
    total_t = sum(d for d, _ in spans)
    if total_t < 3:
        return None
    nominal = _nominal(spans)
    # one-second windows for the slowest moment and the slow share
    windows, acc_t, acc_f = [], 0.0, 0
    for dt, df in spans:
        acc_t, acc_f = acc_t + dt, acc_f + df
        if acc_t >= 1.0:
            windows.append((acc_t, acc_f / acc_t / nominal))
            acc_t, acc_f = 0.0, 0
    if acc_t >= 0.5:
        windows.append((acc_t, acc_f / acc_t / nominal))
    slow_t = sum(t for t, r in windows if r < SLOW)
    dips, below = 0, False
    for _, r in windows:
        if r < DIP and not below:
            dips += 1
        below = r < DIP
    avg = sum(df for _, df in spans) / total_t / nominal
    worst = min(r for _, r in windows) if windows else avg
    return Speed(min(avg, 1.0) * 100, min(worst, 1.0) * 100, slow_t / total_t * 100, dips, total_t)


def _nominal(spans) -> float:
    """The game's own frame rate: 60 Hz, or 50 Hz for a PAL game in 50 Hz mode. Taken from
    the fastest stretches of the race, so a slow race doesn't look like a 50 Hz one."""
    rates = sorted(df / dt for dt, df in spans if dt > 0.05)
    if not rates:
        return NTSC
    fast = rates[int(len(rates) * 0.9)]
    return PAL if fast < (PAL + NTSC) / 2 else NTSC
