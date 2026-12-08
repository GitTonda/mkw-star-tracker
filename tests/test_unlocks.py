import struct
import unittest

from mkw_star_tracker import gamedata, savefile, unlocks
from mkw_star_tracker.savefile import CupRecord, License, TimeTrial


def lic(flags=(0, 0), golds=(), ranks=None, races=0, tts=0, staff=0, online=0, ghosts=0):
    """A licence: golds = [(class, cup)], ranks = {(class, cup): rank} for completed cups."""
    ranks = ranks or {}
    cups = []
    for i in range(32):
        c, k = i // 8, i % 8
        done = (c, k) in golds or (c, k) in ranks
        cups.append(CupRecord(c, k, done, 0 if (c, k) in golds else 3, ranks.get((c, k), 5 if done else 8)))
    return License(0, "t", "", 5000, 5000, races, 0, 0, 0, 0, 0, 0, 0, 0.0, [], cups,
                   [TimeTrial(i, 60000) for i in range(tts)], flags, staff, online, ghosts)


def by(inv, id_):
    return next(i for i in inv["items"] if i["id"] == id_)


class Flags(unittest.TestCase):
    def test_from_save_bytes(self):
        data = bytearray(savefile.SAVE_SIZE)
        data[:8] = savefile.MAGIC
        b = savefile.LICENSE_BASE
        data[b:b + 4] = b"RKPD"
        struct.pack_into(">II", data, b + 0x30, 0x00514000, 0x00000800)   # the user's real save
        struct.pack_into(">I", data, b + 0x0C, 0b1011)                    # three staff ghosts beaten
        L = savefile.parse(bytes(data)).licenses[0]
        inv = unlocks.inventory(L)
        self.assertEqual([i["name"] for i in inv["items"] if i["unlocked"] and not i["starter"]], ["Quacker"])
        self.assertEqual(L.staff_beaten, 3)
        open_ = {(r["cls"], c["cup"]) for r in inv["cups"] for c in r["cups"] if c["open"]}
        self.assertEqual(open_, {("50cc", "Star"), ("50cc", "Leaf"), ("150cc", "Star"), ("150cc", "Special")})

    def test_everything_unlocked(self):
        inv = unlocks.inventory(lic(flags=(0xFFFFFFFF, 0x031FFFFC)))
        self.assertEqual(inv["unlocked"], inv["total"])
        self.assertEqual(inv["next"], [])


class Roster(unittest.TestCase):
    def test_every_driver_and_vehicle(self):
        inv = unlocks.inventory(lic())
        kinds = [i["kind"] for i in inv["items"]]
        self.assertEqual((kinds.count("character"), kinds.count("kart"), kinds.count("bike")), (26, 18, 18))
        self.assertEqual(inv["total"], len(unlocks.UNLOCKS))   # starters don't count toward unlocks
        self.assertEqual(len({i["id"] for i in inv["items"]}), len(inv["items"]))

    def test_starters_are_yours(self):
        inv = unlocks.inventory(lic())
        mario, kart = by(inv, "mario"), by(inv, "standard_kart_m")
        self.assertTrue(mario["unlocked"] and mario["starter"] and not mario["conds"])
        self.assertEqual(kart["drift"], "Outside")
        self.assertEqual(by(inv, "bullet_bike")["drift"], "Inside")

    def test_stats_attached(self):
        inv = unlocks.inventory(lic())
        for i in inv["items"]:
            if i["kind"] != "mode":
                self.assertEqual(len(i["stats"]), 7, i["name"])
                self.assertTrue(i["hidden"], i["name"])
        self.assertEqual(by(inv, "funky")["stats"]["speed"], 4)
        self.assertEqual(by(inv, "jetsetter")["hidden"]["Top speed"], "85.07 km/h")

    def test_weight_classes_agree(self):
        for _, name, kind, weight, _, _ in unlocks.UNLOCKS:
            d = gamedata.CHARACTERS.get(name) or gamedata.VEHICLES.get(name)
            if kind != "mode":
                self.assertEqual(d["weight"], weight, name)


class Conditions(unittest.TestCase):
    def test_gold_cup(self):
        inv = unlocks.inventory(lic(golds=[(0, 2)]))
        c = by(inv, "king_boo")["conds"][0]
        self.assertEqual((c["have"], c["need"], c["done"]), (1, 1, True))

    def test_one_star_counts_cups(self):
        inv = unlocks.inventory(lic(ranks={(0, 0): 0, (0, 1): 2, (0, 2): 4}))   # 3★, 1★, A
        c = by(inv, "baby_daisy")["conds"][0]
        self.assertEqual((c["have"], c["need"]), (2, 4))

    def test_counters_and_alternatives(self):
        inv = unlocks.inventory(lic(races=500, tts=10, staff=2, online=60))
        self.assertEqual(by(inv, "magikruiser")["conds"][0]["have"], 8)       # capped at need
        self.assertEqual(by(inv, "diddy")["conds"][1]["done"], True)          # or 450 races
        self.assertTrue(by(inv, "tiny_titan")["conds"][2]["done"])            # or 50 online races
        self.assertTrue(by(inv, "funky")["conds"][0]["approx"])

    def test_next_up_prefers_one_cup_away(self):
        flags = (1 << 14, 0)   # 50cc Flower won: 50cc Star Cup is open
        inv = unlocks.inventory(lic(flags=flags, races=100))
        self.assertEqual(inv["next"][0], "king_boo")   # win the open 50cc Star Cup
        self.assertEqual(by(inv, "king_boo")["steps"], 1)
        self.assertEqual(by(inv, "daisy")["steps"], 2)  # 150cc Special still locked


class NewUnlocks(unittest.TestCase):
    def test_only_new_bits(self):
        self.assertEqual(unlocks.newly_unlocked(None, (0xFFFFFFFF, 0)), [])
        self.assertEqual(unlocks.newly_unlocked((0, 0x800), (1 << 9, 0x800)), ["King Boo"])
        self.assertEqual(unlocks.newly_unlocked((1 << 9, 0), (1 << 9, 0)), [])


if __name__ == "__main__":
    unittest.main()
