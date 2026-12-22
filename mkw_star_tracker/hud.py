"""What the in-game score shows, worked out from a View: a number in a state colour, and a
short-lived flash when a mistake costs points. Pure logic: the game is
only written to when the Hud it gets back is different."""
from __future__ import annotations

from dataclasses import dataclass

from .view import BEHIND, DONE, OK, WARN, View

GOOD, TIGHT, BAD, GOLD = "good", "tight", "bad", "gold"
HIDDEN, RACE, RESULT = "hidden", "race", "result"
FLASH_NAME = {"Walls": "Wall", "Hits": "Hit", "Falls": "Fall", "Off-road": "Off-road"}
STATE = {OK: GOOD, WARN: TIGHT, BEHIND: BAD, DONE: GOLD}


@dataclass(frozen=True)
class Hud:
    mode: str = HIDDEN
    number: str = ""
    state: str = GOOD
    flash: str = ""
    flash_state: str = BAD


def signed(n: int) -> str:
    return f"+{n}" if n > 0 else f"−{-n}" if n < 0 else "0"


class HudModel:
    FLASH_S = 2.0   # how long a flash stays
    GROW_S = 0.8    # more of the same mistake within this keeps adding to the same flash
    HOLD_S = 0.5    # a new colour must last this long (a margin hovering at +15 doesn't flicker)

    def __init__(self) -> None:
        self._race = None
        self._losses: dict[str, int] = {}
        self._finished = False
        self._flash = ""             # text
        self._flash_kind = ""        # loss label, or "result"
        self._flash_pts = 0
        self._flash_state = BAD
        self._flash_until = 0.0
        self._flash_seen = 0.0       # last time that kind of loss grew
        self._shown = Hud()          # the last race hud: kept through loading screens
        self._state = None           # the colour on screen, and one waiting to be confirmed
        self._next_state, self._next_since = None, 0.0
        self._tt_seq = 0             # the Time Trial flash already shown

    def update(self, v: View, now: float) -> Hud:
        if not v.header:  # loading screens, menus: keep what was there (the app hides it in menus)
            self._race, self._losses, self._flash_until = None, {}, 0.0
            if self._shown.flash:
                self._shown = Hud(**{**self._shown.__dict__, "flash": ""})
            return self._shown
        hud = self._hud(v, now)
        if hud.mode == RACE:
            hud = Hud(**{**hud.__dict__, "state": self._steady(hud.state, now)})
        else:
            self._state = hud.state
        self._shown = hud   # kept through loading screens
        return self._shown

    def _steady(self, state: str, now: float) -> str:
        if self._state is None or state == self._state:
            self._state, self._next_state = state, None
        elif state != self._next_state:
            self._next_state, self._next_since = state, now
        elif now - self._next_since >= self.HOLD_S:
            self._state, self._next_state = state, None
        return self._state

    def _hud(self, v: View, now: float) -> Hud:
        race = (v.header, v.course_id)
        if race != self._race:  # a new race: nothing to compare with yet
            self._race, self._losses, self._finished, self._flash_until = race, dict(v.losses), v.finished, 0.0
            self._tt_seq = v.tt_flash[0]
        if v.tt:
            return self._tt(v, now)
        else:
            if v.finished:   # the race is over: nothing more can cost points
                self._losses = dict(v.losses)
            else:
                self._watch_losses(v, now)
            if v.finished and not self._finished:
                if v.status in (OK, DONE):
                    self._set_flash("3 stars" if v.status == DONE else "Secured", "result", 0, GOLD if v.status == DONE else GOOD, now)
            self._finished = v.finished
        flash = self._flash if now < self._flash_until else ""
        fstate = self._flash_state
        if v.status == DONE:
            return Hud(RESULT, "3★", GOLD, flash, fstate)
        if v.finished:
            return Hud(RESULT, v.headline, GOOD if v.status == OK else BAD, flash, fstate)
        if v.margin is None:  # start of the race, before there's a pace
            return Hud(RACE, v.finish_by or v.headline, GOOD, flash, fstate)
        # When 3 stars can't happen any more the race still counts: it keeps its score.
        state = {OK: GOOD, WARN: TIGHT, BEHIND: BAD}.get(v.status, GOOD)
        return Hud(RACE, signed(v.margin), state, flash, fstate)

    def _tt(self, v: View, now: float) -> Hud:
        """A Time Trial: seconds to spare against the next target, a flash per lap, the result."""
        seq, text, status = v.tt_flash
        if seq != self._tt_seq:
            self._tt_seq = seq
            if text:
                self._set_flash(text, "tt", 0, STATE.get(status, GOOD), now)
        self._finished = v.finished
        flash = self._flash if now < self._flash_until else ""
        return Hud(RESULT if v.finished and v.headline else RACE, v.headline, STATE.get(v.status, GOOD),
                   flash, self._flash_state)

    def _watch_losses(self, v: View, now: float) -> None:
        cur = dict(v.losses)
        for label, pts in cur.items():
            grew = self._losses.get(label, 0) - pts   # losses are negative
            if grew <= 0:
                continue
            same = self._flash_kind == label and now - self._flash_seen < self.GROW_S
            pts_total = (self._flash_pts if same else 0) + grew
            self._set_flash(f"{FLASH_NAME.get(label, label)} −{pts_total}", label, pts_total, BAD, now)
        self._losses = cur

    def _set_flash(self, text: str, kind: str, pts: int, state: str, now: float) -> None:
        self._flash, self._flash_kind, self._flash_pts, self._flash_state = text, kind, pts, state
        self._flash_seen, self._flash_until = now, now + self.FLASH_S
