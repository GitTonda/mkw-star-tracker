"""What the overlay shows, worked out from a View: one row (number, word, cup markers,
state colour) and a short-lived flash when a mistake costs points. Pure logic, no Tk:
the overlay only redraws when the Hud it gets back is different."""
from __future__ import annotations

from dataclasses import dataclass

from .overlaycfg import DEFAULTS, LOSS_FLASH
from .ttview import signed_s
from .view import BEHIND, DONE, OK, WARN, View

GOOD, TIGHT, BAD, GOLD = "good", "tight", "bad", "gold"
HIDDEN, RACE, RESULT, MENU = "hidden", "race", "result", "menu"
RANK_SHORT = ("3★", "2★", "1★", "A", "B", "C", "D", "E")
BEST = ("3 stars", "2 stars", "1 star", "rank A", "rank B", "rank C", "rank D", "rank E")
FLASH_NAME = {"Walls": "Wall", "Hits": "Hit", "Falls": "Fall", "Off-road": "Off-road"}
CUP_MARK = {"ok": "ok", "fail": "x", "current": "now"}
STATE = {OK: GOOD, WARN: TIGHT, BEHIND: BAD, DONE: GOLD}


@dataclass(frozen=True)
class Hud:
    mode: str = HIDDEN
    number: str = ""
    word: str = ""
    state: str = GOOD
    cup: tuple = ("", "", "", "")
    flash: str = ""
    flash_state: str = BAD
    sub: str = ""            # a small second line under the word: "race 2", "best 1 star"
    sub_bad: bool = False    # the second line is bad news (3 stars are gone)


def signed(n: int) -> str:
    return f"+{n}" if n > 0 else f"−{-n}" if n < 0 else "0"


class HudModel:
    FLASH_S = 2.0   # how long a flash stays
    GROW_S = 0.8    # more of the same mistake within this keeps adding to the same flash
    HOLD_S = 0.5    # a new colour must last this long (a margin hovering at +15 doesn't flicker)

    def __init__(self, opts: dict | None = None) -> None:
        self.opts = dict(DEFAULTS)
        self.configure(opts or {})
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

    def configure(self, opts: dict) -> None:
        """Overlay options (overlaycfg.resolve): flash length, colour hold, what to show."""
        self.opts = {**self.opts, **opts}
        self.FLASH_S = float(self.opts["flash_s"])
        self.HOLD_S = float(self.opts["hold_s"])

    def _flash_on(self, kind: str) -> bool:
        return bool(self.opts["flash"].get(kind, True))

    def update(self, v: View, now: float) -> Hud:
        if v.menu is not None:   # the menus: the cup just left, then what to do next
            self._race, self._losses, self._flash_until = None, {}, 0.0
            self._shown = self._trim(self._menu(v.menu))
            self._state = self._shown.state
            return self._shown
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
        self._shown = self._trim(hud)   # kept through loading screens: trimmed the same way
        return self._shown

    def _trim(self, hud: Hud) -> Hud:
        """Leave out the parts switched off in the options."""
        o = self.opts
        if o["show_word"] and o["show_sub"] and o["show_cup"]:
            return hud
        return Hud(**{**hud.__dict__, "word": hud.word if o["show_word"] else "",
                      "sub": hud.sub if o["show_sub"] else "", "cup": hud.cup if o["show_cup"] else ()})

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
                if v.status in (OK, DONE) and self._flash_on("result"):
                    self._set_flash("3 stars" if v.status == DONE else "Secured", "result", 0, GOLD if v.status == DONE else GOOD, now)
            self._finished = v.finished
        cup = tuple(CUP_MARK.get(s, "") for s, _ in v.cup[:4])
        flash = self._flash if now < self._flash_until else ""
        fstate = self._flash_state
        # When 3 stars can't happen any more the race still counts: keep its score, and say
        # underneath what the cup can still end at.
        sub, sub_bad = (f"best {BEST[min(v.best_rank, 7)]}", True) if v.gone else ("", False)
        if v.status == DONE:
            return Hud(RESULT, "3★", "cup", GOLD, cup, flash, fstate, "3 stars")
        if v.finished:
            ok = v.status == OK
            return Hud(RESULT, v.headline, "secured" if ok else "missed", GOOD if ok else BAD, cup, flash, fstate,
                       sub or f"race {v.race}", sub_bad)
        if v.margin is None:  # start of the race, before there's a pace
            return Hud(RACE, v.finish_by or v.headline, "finish by" if v.finish_by else "", GOOD, cup, flash, fstate,
                       sub, sub_bad)
        state = {OK: GOOD, WARN: TIGHT, BEHIND: BAD}.get(v.status, GOOD)
        number, word = signed(v.margin), "spare" if v.margin >= 0 else "short"
        if self.opts["gp_number"] == "seconds" and v.slack_s is not None:
            number, word = signed_s(v.slack_s), "spare" if v.slack_s >= 0 else "short"
        elif self.opts["gp_number"] == "projected" and v.pace:
            number, word = v.pace, "pace"
        return Hud(RACE, number, word, state, cup, flash, fstate, sub, sub_bad)

    def _menu(self, m: dict) -> Hud:
        if not self.opts.get("show_menu", True):
            return Hud()
        last, age = m.get("last"), m.get("last_age")
        if last and age is not None and age < float(self.opts.get("menu_last_s", 8)):
            marks = tuple({"ok": "ok", "fail": "x"}.get(x, "") for x in last["marks"])
            label = m.get("last_label", "")
            if last["complete"] and last["rank"] is not None:
                r = last["rank"]
                return Hud(MENU, RANK_SHORT[r], "cup", GOLD if r == 0 else GOOD if r <= 2 else BAD, marks, sub=label)
            return Hud(MENU, f"{last['races']}/4", "left", TIGHT, marks, sub=label)
        card = m.get("card")
        if not card:
            return Hud()
        return Hud(MENU, card["number"], card["word"], card.get("state", GOLD), (), sub=card.get("sub", ""),
                   sub_bad=bool(card.get("sub_bad")))

    def _tt(self, v: View, now: float) -> Hud:
        """A Time Trial: seconds to spare against the next target, a flash per lap, the result."""
        seq, text, status = v.tt_flash
        if seq != self._tt_seq:
            self._tt_seq = seq
            if text and self._flash_on("lap" if text.startswith("Lap ") else "tt_result"):
                self._set_flash(text, "tt", 0, STATE.get(status, GOOD), now)
        self._finished = v.finished
        cup = ()   # no cup in a Time Trial: the marks stay hidden
        flash = self._flash if now < self._flash_until else ""
        state = STATE.get(v.status, GOOD)
        if v.finished and v.headline:
            return Hud(RESULT, v.headline, v.headline_label, state, cup, flash, self._flash_state, v.sub, state == BAD)
        if self.opts["tt_number"] == "projected" and v.pace:
            return Hud(RACE, v.pace, "pace", state, cup, flash, self._flash_state, v.sub)
        return Hud(RACE, v.headline, v.headline_label, state, cup, flash, self._flash_state, v.sub)

    def _watch_losses(self, v: View, now: float) -> None:
        cur = dict(v.losses)
        for label, pts in cur.items():
            grew = self._losses.get(label, 0) - pts   # losses are negative
            if grew <= 0 or not self._flash_on(LOSS_FLASH.get(label, "")):
                continue
            same = self._flash_kind == label and now - self._flash_seen < self.GROW_S
            pts_total = (self._flash_pts if same else 0) + grew
            self._set_flash(f"{FLASH_NAME.get(label, label)} −{pts_total}", label, pts_total, BAD, now)
        self._losses = cur

    def _set_flash(self, text: str, kind: str, pts: int, state: str, now: float) -> None:
        self._flash, self._flash_kind, self._flash_pts, self._flash_state = text, kind, pts, state
        self._flash_seen, self._flash_until = now, now + self.FLASH_S
