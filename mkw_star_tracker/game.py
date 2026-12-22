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
P_TYPE_GHOST = 3         # PlayerType: 0 real local, 1 CPU, 3 ghost, 4 online, 5 none (SeekyCt/mkw-structures racedata.h)
# RaceConfig ends with two RKG ghost buffers after its three scenarios (0x20 + 3 * 0xBF0): the
# ghosts a Time Trial races against. Each starts with an RKG header ("RKGD"; mkwiiki RKG_(File_Format)).
RC_GHOSTS, RKG_SIZE = 0x23F0, 0x2800
RKG_TIME, RKG_TYPE = 0x04, 0x0C   # finish time m7 s7 ms10 (3 bytes); ghost type = low 7 bits of a u16 at 0x0C, >> 2
P_GP_SCORE = 0xDA        # GP points so far
P_STAR_RANK_SCORE = 0xDE # hidden score so far (s16)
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
# GpStats as updateGpRankScore (US 0x80531DB0) reads it: a flag byte, then counters it reads as 32-bit
# words but only scores the low 16 bits of (u16 at +6, +0xE, +0x12, +0x16), off-road frames as a whole
# u32 at +8, and the AI bonus as a u16 at +0x18. RaceStats: item hits, the low 16 bits of the word at +8.
GP_START_BOOST, GP_MTS, GP_OFFROAD, GP_WALLS, GP_OBJECTS, GP_OOB, GP_AI_BONUS = 0x0, 0x6, 0x8, 0xE, 0x12, 0x16, 0x18
RS_ITEM_HITS = 0x0A
# KartObject -> KartPointers (inline) -> KartBody -> VehicleDynamics -> position (vec3 f32)
# (TASLabz/mkw-scripts: kart_object.py, kart_body.py, vehicle_dynamics.py)
KO_POINTERS, KP_BODY, KB_DYNAMICS, VD_POSITION = 0x1C, 0x08, 0x90, 0x18
# KartPointers -> KartMove: drift state (s16; 0 none, 1 charging, 2 blue mini-turbo ready, 3 orange
# ready), as the 1.12 mini-turbo meter read it. Read in Time Trials only, for the 3D map.
KP_MOVE, KM_DRIFT = 0x28, 0xFC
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
    # Time Trials against a ghost: where the ghost's kart is, and what the ghost is (from its RKG header)
    ghost_pos: tuple[float, float, float] | None = None
    ghost_type: int = 0     # RKG ghost type: 0x25 staff, 0x26 expert staff, 1 your best, 2 world record, ...; 0 unknown
    ghost_ms: int = 0       # the ghost's finish time from its header
    drift: int = 0          # Time Trials: your drift state (0-3, see KM_DRIFT), and the ghost's
    ghost_drift: int = 0
    # In the menus (no race running): what the player is setting up, as far as chosen so far
    in_menu: bool = False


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
        self._ghost = None   # (position address, RKG type, RKG finish ms, drift address) of the ghost kart, in a Time Trial
        self._drift = None   # your kart's drift state address
        self._ticks = 0

    def invalidate(self) -> None:
        self._key = self._chain = self._ghost = None

    def _resolve(self, gid: str, rc: int):
        d = self.d
        race = rc + RC_RACE_SCENARIO
        count = min(d.u8(race + SCN_PLAYER_COUNT), 12)
        idx, ghost = 0, None
        types = [d.u32(race + SCN_PLAYERS + i * SCN_PLAYER_SIZE + P_TYPE) for i in range(count)]
        if 0 in types:   # human = first "real local" player
            idx = types.index(0)
        if P_TYPE_GHOST in types:
            ghost = types.index(P_TYPE_GHOST)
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
        self._ghost = None
        self._drift = self._drift_addr(ko)
        if ghost is not None:
            try:
                gko = d.ptr(d.ptr(d.ptr(KART_OBJ_MGR[gid]) + KOM_OBJECTS) + ghost * 4)
                gdyn = d.ptr(d.ptr(gko + KO_POINTERS + KP_BODY) + KB_DYNAMICS) + VD_POSITION
                self._ghost = (gdyn, *self._rkg_header(rc), self._drift_addr(gko))
            except InvalidPointer:
                pass
        return idx, rm, rmp, gp, rs, mp, dyn

    def _drift_addr(self, ko: int) -> int | None:
        try:
            return self.d.ptr(ko + KO_POINTERS + KP_MOVE) + KM_DRIFT
        except InvalidPointer:
            return None

    def _drift_state(self, addr: int | None) -> int:
        if addr is None:
            return 0
        try:
            v = struct.unpack(">h", self.d.read(addr, 2))[0]
        except InvalidPointer:
            return 0
        return v if 0 <= v <= 3 else 0

    def _rkg_header(self, rc: int) -> tuple[int, int]:
        """(ghost type, finish ms) of the ghost being raced: the first RKG buffer that isn't
        your own best, else the first one; (0, 0) if neither holds a ghost."""
        found = []
        for k in range(2):
            try:
                h = self.d.read(rc + RC_GHOSTS + k * RKG_SIZE, 0x10)
            except InvalidPointer:
                continue
            if h[:4] == b"RKGD":
                found.append(parse_rkg_header(h))
        found.sort(key=lambda t: t[0] == 1)
        return found[0] if found else (0, 0)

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
            snap.in_menu = True
            return snap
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
        mts, offroad = struct.unpack_from(">HI", g, GP_MTS)
        walls, objs, oob = (struct.unpack_from(">H", g, o)[0] for o in (GP_WALLS, GP_OBJECTS, GP_OOB))
        item_hits = struct.unpack_from(">H", d.read(rs + RS_ITEM_HITS, 2), 0)[0]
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

    def _position(self, snap: Snapshot, dyn) -> Snapshot:
        if dyn is not None:
            snap.pos = self._vec(dyn)
        if snap.in_tt:
            snap.drift = self._drift_state(self._drift)
        if snap.in_tt and self._ghost is not None:
            gdyn, snap.ghost_type, snap.ghost_ms, gdrift = self._ghost
            try:
                snap.ghost_pos = self._vec(gdyn)
            except InvalidPointer:
                pass
            snap.ghost_drift = self._drift_state(gdrift)
        return snap

    def _vec(self, addr: int):
        x, y, z = struct.unpack(">fff", self.d.read(addr, 12))
        if all(abs(v) < 1e6 for v in (x, y, z)) and (x or z):  # NaN fails this too
            return (x, y, z)
        return None


def parse_rkg_header(h: bytes) -> tuple[int, int]:
    """(ghost type, finish time ms) from the first 0x10 bytes of an RKG ghost."""
    t = int.from_bytes(h[RKG_TIME:RKG_TIME + 3], "big")
    m, s, ms = t >> 17, (t >> 10) & 0x7F, t & 0x3FF
    kind = (struct.unpack_from(">H", h, RKG_TYPE)[0] >> 2) & 0x7F
    return kind, ((m * 60 + s) * 1000 + ms if s < 60 and ms < 1000 else 0)
