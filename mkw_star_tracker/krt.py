"""ranktimeGP.krt reference times, in frames, indexed [courseId][engineClass]
(50cc, 100cc, 150cc/Mirror). Source: original ranktimeGP.krt as dumped in
MiniBandit/MKW-3DS include/mkw/gp_rank_times.hpp."""

KRT = (
    (10300, 8650, 8650),
    (9640, 8650, 7660),
    (11290, 10300, 9310),
    (14260, 12610, 11950),
    (12610, 11620, 10630),
    (13270, 11950, 11290),
    (13600, 12610, 11620),
    (12940, 11620, 11290),
    (8320, 7990, 6670),
    (10630, 9970, 8650),
    (12940, 10960, 10300),
    (15580, 14260, 12940),
    (17230, 15580, 14260),
    (16900, 15580, 13930),
    (13930, 12610, 11620),
    (15250, 13930, 12940),
    (8980, 8320, 7330),
    (11290, 10630, 8980),
    (13600, 12940, 12412),
    (14920, 13270, 12940),
    (7330, 6670, 6010),
    (12280, 10630, 9640),
    (14590, 12610, 11620),
    (14590, 12280, 11950),
    (9970, 8320, 7990),
    (6340, 6340, 5680),
    (11290, 10630, 10300),
    (14920, 13270, 11950),
    (17230, 15250, 14260),
    (15910, 15250, 13270),
    (15910, 13600, 12940),
    (12940, 11950, 10960),
)

COURSE_NAMES = (
    "Mario Circuit", "Moo Moo Meadows", "Mushroom Gorge", "Grumble Volcano",
    "Toad's Factory", "Coconut Mall", "DK Summit", "Wario's Gold Mine",
    "Luigi Circuit", "Daisy Circuit", "Moonview Highway", "Maple Treeway",
    "Bowser's Castle", "Rainbow Road", "Dry Dry Ruins", "Koopa Cape",
    "GCN Peach Beach", "GCN Mario Circuit", "GCN Waluigi Stadium", "GCN DK Mountain",
    "DS Yoshi Falls", "DS Desert Hills", "DS Peach Gardens", "DS Delfino Square",
    "SNES Mario Circuit 3", "SNES Ghost Valley 2", "N64 Mario Raceway", "N64 Sherbet Land",
    "N64 Bowser's Castle", "N64 DK's Jungle Parkway", "GBA Bowser Castle 3", "GBA Shy Guy Beach",
)

CLASS_NAMES = ("50cc", "100cc", "150cc")


def krt_frames(course_id: int, engine_class: int) -> int | None:
    if 0 <= course_id < len(KRT) and 0 <= engine_class < 3:
        return KRT[course_id][engine_class]
    return None


def course_name(course_id: int) -> str:
    return COURSE_NAMES[course_id] if 0 <= course_id < len(COURSE_NAMES) else f"course {course_id}"
