"""Mario Kart Wii memory layout and a snapshot reader.

Sources: doldecomp/mkw (RaceManager.cpp/.hpp, KartSettings.hpp),
TASLabz/mkw-scripts (mkw_classes, region pointers), SeekyCt/mkw-structures.
Struct offsets are identical across regions; only the static pointers differ.
"""
from __future__ import annotations

import struct
from dataclasses import dataclass, field

from .dolphin import Dolphin, InvalidPointer
from .rank import RaceStats

# Static pointers to singletons, per game ID.
RACE_CONFIG = {"RMCE01": 0x809B8F68, "RMCP01": 0x809BD728, "RMCJ01": 0x809BC788, "RMCK01": 0x809ABD68}
RACE_MANAGER = {"RMCE01": 0x809B8F70, "RMCP01": 0x809BD730, "RMCJ01": 0x809BC790, "RMCK01": 0x809ABD70}
KART_OBJ_MGR = {"RMCE01": 0x809BD110, "RMCP01": 0x809C18F8, "RMCJ01": 0x809C0958, "RMCK01": 0x809AFF38}
REGION_NAMES = {"RMCE01": "USA", "RMCP01": "PAL", "RMCJ01": "JPN", "RMCK01": "KOR"}

# RaceConfig
RC_RACE_SCENARIO = 0x20
RC_MENU_SCENARIO = 0xC10
SCN_PLAYER_COUNT = 0x04
SCN_PLAYERS, SCN_PLAYER_SIZE = 0x08, 0xF0
SCN_SETTINGS = 0xB48
# RaceConfig::Player
P_TYPE = 0x10            # 0 = real local (human)
P_GP_SCORE = 0xDA        # GP points so far
P_STAR_RANK_SCORE = 0xDE # hidden score so far (s16)
P_VEHICLE, P_CHARACTER = 0x08, 0x0C   # RaceConfig::Player (SeekyCt/mkw-structures)
# RaceConfig::Settings
S_COURSE, S_CLASS, S_MODE, S_CUP, S_RACE_NUM, S_LAPS, S_FLAGS = 0x00, 0x04, 0x08, 0x20, 0x24, 0x25, 0x28
MODE_GP, MODE_TT, MODE_GHOST = 0, 2, 5   # RaceConfig mode: Grand Prix, Time Trial, ghost race (Pulsar Identifiers.hpp)
FLAG_MIRROR = 1

# RaceManager
RM_PLAYERS, RM_TIMER, RM_STAGE = 0x0C, 0x20, 0x28
STAGE_NAMES = ("intro", "countdown", "race", "finished")
# RaceManagerPlayer
RMP_COMPLETION, RMP_POSITION, RMP_FRAMES, RMP_FIRST, RMP_FLAGS = 0x0C, 0x20, 0x2C, 0x30, 0x38
RMP_FLAG_FINISHED = 0x2
RMP_FINISH_TIME = 0x40   # Timer* (Pulsar RaceInfo.hpp)
# Timer: vtable, u16 minutes @0x4, u8 seconds @0x6, u16 milliseconds @0x8, bool active @0xA
T_MIN, T_SEC, T_MS, T_ACTIVE = 0x4, 0x6, 0x8, 0xA

# KartObjectManager -> KartObject -> KartSettings -> GpStats / RaceStats
KOM_OBJECTS = 0x20
KO_SETTINGS = 0x14
KS_GP_STATS, KS_RACE_STATS = 0x34, 0x38
GP_START_BOOST, GP_MTS, GP_OFFROAD, GP_WALLS, GP_OBJECTS, GP_OOB, GP_AI_BONUS = 0x0, 0x4, 0x8, 0xC, 0x10, 0x14, 0x18
RS_ITEM_HITS = 0x08
# KartObject -> KartPointers (inline) -> KartBody -> VehicleDynamics -> position (vec3 f32)
# (TASLabz/mkw-scripts: kart_object.py, kart_body.py, vehicle_dynamics.py)
KO_POINTERS, KP_BODY, KB_DYNAMICS, VD_POSITION = 0x1C, 0x08, 0x90, 0x18
# KartPointers -> KartMove: drift state (s16) then the two charge counters (u16), one 6-byte read.
# Charge rules from Kinoko KartMove::calcMtCharge (0x8057EE50) and KartMoveBike::calcMtCharge:
# every drifting frame +2, +3 more with the stick held into the turn. A kart charges 270 for the
# blue mini-turbo (state 1 -> 2), then 300 on the second counter for the orange one (2 -> 3).
# A bike stops at blue: state 2 is final.
KP_MOVE, KM_DRIFT = 0x28, 0xFC
KS_IS_BIKE = 0x00   # KartSettings (TASLabz/mkw-scripts kart_settings.py)
MT_MAX, SMT_MAX = 270, 300
MT_PER_FRAME = (2, 5)   # without / with the stick held into the turn


@dataclass(frozen=True)
class MiniTurbo:
    """The drift's mini-turbo charge, for the overlay's meter."""
    state: int      # 0 not drifting, 1 charging blue, 2 blue ready (karts: charging orange), 3 orange ready
    bike: bool
    blue: float     # 0..1 towards the blue mini-turbo
    orange: float   # 0..1 towards the orange one (karts only)

    @property
    def drifting(self) -> bool:
        return 1 <= self.state <= 3

    @property
    def fill(self) -> float:
        """How full the meter is, 0..1. A kart's meter is blue then orange, sized by charge."""
        if self.bike:
            return self.blue
        return (self.blue * MT_MAX + self.orange * SMT_MAX) / (MT_MAX + SMT_MAX)

    @property
    def ready(self) -> str:
        """The boost a release would give now: "", "blue" or "orange"."""
        if self.state == 3 and not self.bike:
            return "orange"
        return "blue" if self.state >= 2 else ""

    def frames_left(self) -> tuple[int, int]:
        """Frames to the next colour (fastest with the stick held, slowest without); (0, 0) when done."""
        if not self.drifting or self.state == 3 or (self.bike and self.state == 2):
            return 0, 0
        left = (1 - self.blue) * MT_MAX if self.state == 1 else (1 - self.orange) * SMT_MAX
        fast, slow = MT_PER_FRAME[1], MT_PER_FRAME[0]
        return -(-int(left) // fast), -(-int(left) // slow)


def mini_turbo(raw: bytes, bike: bool) -> MiniTurbo:
    """KartMove 0xFC..0x101 (drift state, MT charge, SMT charge) as a MiniTurbo."""
    state, mt, smt = struct.unpack(">hHH", raw[:6])
    if not 0 <= state <= 3:
        state = 0
    if state == 0:
        return MiniTurbo(0, bike, 0.0, 0.0)
    blue = 1.0 if state >= 2 else max(0.0, min(1.0, mt / MT_MAX))
    orange = 0.0 if bike else (1.0 if state == 3 else max(0.0, min(1.0, smt / SMT_MAX)) if state == 2 else 0.0)
    return MiniTurbo(state, bike, blue, orange)


@dataclass
class Snapshot:
    game_id: str
    in_gp: bool = False
    in_tt: bool = False     # a Time Trial (no cup, no points; in_gp stays False)
    player_idx: int = 0
    course_id: int = -1
    engine_class: int = -1
    mirror: bool = False
    cup_id: int = -1
    race_number: int = -1   # 0-based
    lap_count: int = 3
    race_completion: float = 0.0  # 1.0 at start line, lap_count+1 at finish
    race_timer: int = 0     # frames since GO (matches the HUD clock)
    stage: int = -1
    position: int = 0
    finished: bool = False
    gp_points: int = 0      # cumulative, from the game
    gp_rank_score: int = 0  # cumulative hidden score, from the game
    stats: RaceStats = field(default_factory=RaceStats)
    pos: tuple[float, float, float] | None = None  # the kart in course space (x, y up, z), when readable
    finish_ms: int = 0      # the game's own finish time, once finished
    # In the menus (no race running): what the player is setting up, as far as chosen so far
    in_menu: bool = False
    menu_mode: int = -1     # MODE_GP, MODE_TT, ...
    menu_class: int = -1    # 0 50cc .. 2 150cc (menu_mirror for Mirror)
    menu_mirror: bool = False
    menu_cup: int = -1
    menu_course: int = -1
    menu_character: int = -1
    menu_vehicle: int = -1


class Game:
    """Reads a Snapshot per tick with as few memory reads as possible.

    The pointer chain (human player's RaceManagerPlayer, GpStats, RaceStats) is
    resolved once and cached; it is re-resolved whenever one of the three
    singleton pointers changes (a new race allocates new objects), the race
    changes, or every couple of seconds as a safety net. Each struct is then
    fetched with a single bulk read: 9 reads per tick instead of ~45.
    """

    RESOLVE_EVERY = 20  # ticks

    def __init__(self, dolphin: Dolphin, wii_wheel: bool = False, auto_drift: bool = False):
        self.d = dolphin
        self.wii_wheel, self.auto_drift = wii_wheel, auto_drift
        self._gid: str | None = None
        self._pid = None
        self._key = None
        self._chain = None
        self._ticks = 0
        self._kart_move: tuple[int, bool] | None = None   # (KartMove address, is a bike), from _resolve

    def invalidate(self) -> None:
        self._key = self._chain = self._kart_move = None

    def _resolve(self, gid: str, rc: int):
        d = self.d
        race = rc + RC_RACE_SCENARIO
        count = min(d.u8(race + SCN_PLAYER_COUNT), 12)
        idx = 0
        for i in range(count):  # human = first "real local" player
            if d.u32(race + SCN_PLAYERS + i * SCN_PLAYER_SIZE + P_TYPE) == 0:
                idx = i
                break
        rm = d.ptr(RACE_MANAGER[gid])
        rmp = d.ptr(d.ptr(rm + RM_PLAYERS) + idx * 4)
        ko = d.ptr(d.ptr(d.ptr(KART_OBJ_MGR[gid]) + KOM_OBJECTS) + idx * 4)
        try:  # race counters: the GP needs them, a Time Trial does without
            ks = d.ptr(ko + KO_SETTINGS)
            gp, rs = d.ptr(ks + KS_GP_STATS), d.ptr(ks + KS_RACE_STATS)
        except InvalidPointer:
            gp = rs = None
        mp = rc + RC_MENU_SCENARIO + SCN_PLAYERS + idx * SCN_PLAYER_SIZE
        try:  # the kart's position is extra: a race is still tracked without it
            dyn = d.ptr(d.ptr(ko + KO_POINTERS + KP_BODY) + KB_DYNAMICS) + VD_POSITION
        except InvalidPointer:
            dyn = None
        try:  # so is the mini-turbo meter
            km = d.ptr(ko + KO_POINTERS + KP_MOVE)
            bike = gp is not None and d.u32(ks + KS_IS_BIKE) != 0
            self._kart_move = (km, bike)
        except InvalidPointer:
            self._kart_move = None
        return idx, rm, rmp, gp, rs, mp, dyn

    def mini_turbo(self) -> MiniTurbo | None:
        """The human player's drift charge, one small read. Only between snapshots of a running
        race (the KartMove found by the last snapshot); None when there's no race or with auto drift,
        which has no mini-turbos."""
        if self._kart_move is None or self._chain is None or self.auto_drift:
            return None
        km, bike = self._kart_move
        try:
            return mini_turbo(self.d.read(km + KM_DRIFT, 6), bike)
        except InvalidPointer:
            return None

    def _timer_ms(self, addr: int) -> int:
        """A game Timer as milliseconds, or 0 if it isn't readable or not set."""
        if not addr:
            return 0
        try:
            t = self.d.read(addr, 0xC)
        except InvalidPointer:
            return 0
        m, s, ms = struct.unpack_from(">H", t, T_MIN)[0], t[T_SEC], struct.unpack_from(">H", t, T_MS)[0]
        if not t[T_ACTIVE] or s >= 60 or ms >= 1000 or m >= 10:
            return 0
        return (m * 60 + s) * 1000 + ms

    def snapshot(self) -> Snapshot:
        d = self.d
        if self._gid not in RACE_CONFIG or self._pid != d.pid:
            # Read the ID until it's a known Mario Kart Wii: Dolphin shows a blank one while the game boots.
            self._gid, self._pid = d.game_id().strip(), d.pid
            self.invalidate()
        gid = self._gid
        snap = Snapshot(game_id=gid)
        if gid not in RACE_CONFIG:
            return snap

        rc = d.ptr(RACE_CONFIG[gid])
        if d.u32(RACE_MANAGER[gid]) == 0:   # no race running: the menus
            self.invalidate()
            return self._menu(snap, rc)
        st = d.read(rc + RC_RACE_SCENARIO + SCN_SETTINGS, 0x2C)
        course, eclass, mode = struct.unpack_from(">III", st, S_COURSE)
        if mode not in (MODE_GP, MODE_TT, MODE_GHOST):
            self.invalidate()
            return snap
        tt = mode != MODE_GP   # a ghost race is a Time Trial against someone's ghost
        snap.in_gp, snap.in_tt = not tt, tt
        snap.course_id, snap.engine_class = course, eclass
        snap.cup_id = struct.unpack_from(">I", st, S_CUP)[0]
        snap.race_number, laps = st[S_RACE_NUM], st[S_LAPS]
        snap.lap_count = laps or 3
        snap.mirror = bool(struct.unpack_from(">I", st, S_FLAGS)[0] & FLAG_MIRROR)

        # Singletons: a change means a new race with newly allocated objects.
        rm_raw = d.u32(RACE_MANAGER[gid])
        kom_raw = d.u32(KART_OBJ_MGR[gid])
        key = (rc, rm_raw, kom_raw, snap.race_number, course)
        self._ticks += 1
        if key != self._key or self._chain is None or self._ticks >= self.RESOLVE_EVERY:
            self._chain = self._resolve(gid, rc)
            self._key, self._ticks = key, 0
        idx, rm, rmp, gp, rs, mp, dyn = self._chain
        snap.player_idx = idx

        if not tt:
            menu = d.read(mp + P_GP_SCORE, 6)          # 0xDA..0xDF
            snap.gp_points = struct.unpack_from(">H", menu, 0)[0]
            snap.gp_rank_score = struct.unpack_from(">h", menu, P_STAR_RANK_SCORE - P_GP_SCORE)[0]

        rmb = d.read(rm + RM_TIMER, 0xC)            # timer .. stage
        snap.race_timer = struct.unpack_from(">I", rmb, 0)[0]
        snap.stage = struct.unpack_from(">I", rmb, RM_STAGE - RM_TIMER)[0]

        p = d.read(rmp, 0x44)
        snap.race_completion = struct.unpack_from(">f", p, RMP_COMPLETION)[0]
        snap.position = p[RMP_POSITION]
        frames, first = struct.unpack_from(">II", p, RMP_FRAMES)
        snap.finished = bool(struct.unpack_from(">I", p, RMP_FLAGS)[0] & RMP_FLAG_FINISHED)
        if snap.finished:   # Time Trials, and the race time a Grand Prix race keeps in history
            snap.finish_ms = self._timer_ms(struct.unpack_from(">I", p, RMP_FINISH_TIME)[0])

        if gp is None:
            if not tt:
                raise InvalidPointer(0)
            snap.stats = RaceStats(frames=frames)
            return self._position(snap, dyn)
        g = d.read(gp, 0x1A)
        mts, offroad, walls, objs, oob = struct.unpack_from(">IIIII", g, GP_MTS)
        item_hits = struct.unpack_from(">I", d.read(rs + RS_ITEM_HITS, 4), 0)[0]
        snap.stats = RaceStats(
            frames=frames,
            frames_in_first=first,
            rocket_start=g[GP_START_BOOST] != 0,
            mini_turbos=mts,
            item_hits=item_hits,
            offroad_frames=offroad,
            wall_hits=walls,
            object_hits=objs,
            falls=oob,
            ai_bonus=struct.unpack_from(">H", g, GP_AI_BONUS)[0],
            wii_wheel=self.wii_wheel,
            auto_drift=self.auto_drift,
        )
        return self._position(snap, dyn)

    def _menu(self, snap: Snapshot, rc: int) -> Snapshot:
        """The menu scenario: the game fills it in as the player picks mode, class, driver and kart."""
        d = self.d
        snap.in_menu = True
        st = d.read(rc + RC_MENU_SCENARIO + SCN_SETTINGS, 0x2C)
        course, eclass, mode = struct.unpack_from(">III", st, S_COURSE)
        snap.menu_mode = mode if mode < 16 else -1
        snap.menu_class = eclass if eclass < 3 else -1
        snap.menu_mirror = bool(struct.unpack_from(">I", st, S_FLAGS)[0] & FLAG_MIRROR)
        cup = struct.unpack_from(">I", st, S_CUP)[0]
        snap.menu_cup = cup if cup < 8 else -1
        snap.menu_course = course if course < 32 else -1
        p = d.read(rc + RC_MENU_SCENARIO + SCN_PLAYERS, 0x10)   # player 1
        veh, ch = struct.unpack_from(">II", p, P_VEHICLE)
        snap.menu_vehicle = veh if veh < 36 else -1
        snap.menu_character = ch if ch < 48 else -1
        return snap

    def _position(self, snap: Snapshot, dyn) -> Snapshot:
        if dyn is not None:
            x, y, z = struct.unpack(">fff", self.d.read(dyn, 12))
            if all(abs(v) < 1e6 for v in (x, y, z)) and (x or z):  # NaN fails this too
                snap.pos = (x, y, z)
        return snap
