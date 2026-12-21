import struct
import unittest

from mkw_star_tracker import ingame
from mkw_star_tracker.dolphin.base import DolphinBase, DolphinError, Region, MEM1_BASE
from mkw_star_tracker.hud import BAD, GOOD, HIDDEN, RACE, Hud


class FakeDolphin(DolphinBase):
    def __init__(self, box_at=0x80002000):
        super().__init__()
        self.mem = bytearray(0x4000)
        self.mem[box_at - MEM1_BASE:box_at - MEM1_BASE + 8] = ingame.MAGIC
        self._regions = [Region(MEM1_BASE, len(self.mem), 0)]
        self.pid = 1
        self.writes = []

    def _read_raw(self, region, offset, size):
        return bytes(self.mem[offset:offset + size])

    def _write_raw(self, region, offset, data):
        self.writes.append((MEM1_BASE + offset, bytes(data)))
        self.mem[offset:offset + len(data)] = data


def text_at(d, box):
    raw = d.read(box + ingame.TEXT_AT, ingame.TEXT_BYTES)
    out = []
    for i in range(0, len(raw), 2):
        c = struct.unpack(">H", raw[i:i + 2])[0]
        if c == 0:
            break
        out.append(c)
    return out


class InGameTest(unittest.TestCase):
    def test_writes_text_and_counts_the_heartbeat(self):
        d = FakeDolphin()
        h = ingame.InGameHud(d)
        h.tick(None, 0.0, "+120", 0x33)
        h.tick(None, 0.1, "+120", 0x33)
        self.assertEqual(h.box, 0x80002000)
        self.assertEqual(text_at(d, h.box), [0x1A, 0x0800, 0x0001, 0x33, ord("+"), 0x2461, 0x2462, 0x2460])
        self.assertEqual(struct.unpack(">I", d.read(h.box + 8, 4))[0], 2)
        self.assertEqual(sum(1 for a, _ in d.writes if a == h.box + ingame.TEXT_AT), 1)   # unchanged text: written once

    def test_only_writes_inside_the_mailbox(self):
        d = FakeDolphin()
        with self.assertRaises(DolphinError):
            d.write(0x80002000, b"x")                      # nothing allowed before the mailbox is found
        h = ingame.InGameHud(d)
        h.tick(None, 0.0, "1", 0x33)
        with self.assertRaises(DolphinError):
            d.write(h.box - 4, b"\0\0\0\0")
        with self.assertRaises(DolphinError):
            d.write(h.box + ingame.TEXT_AT + ingame.TEXT_BYTES - 2, b"\0\0\0\0")
        self.assertTrue(all(h.box <= a and a + len(b) <= h.box + ingame.TEXT_AT + ingame.TEXT_BYTES
                            for a, b in d.writes))

    def test_no_mailbox_no_writes(self):
        d = FakeDolphin()
        d.mem[0x2000:0x2008] = b"\0" * 8
        h = ingame.InGameHud(d)
        h.tick(None, 0.0, "1", 0x33)
        self.assertIsNone(h.box)
        self.assertEqual(d.writes, [])

    def test_flash_wins_and_states_have_colours(self):
        self.assertEqual(ingame.line(Hud(RACE, "+40", "pace", GOOD)), ("+40", 0x33))
        self.assertEqual(ingame.line(Hud(RACE, "+40", "pace", GOOD, flash="Wall −30", flash_state=BAD)), ("Wall −30", 0x40))
        self.assertEqual(ingame.line(Hud(HIDDEN))[0], "")

    def test_long_text_is_cut_to_fit(self):
        units = ingame.encode("9" * 100, 0x33)
        self.assertEqual(len(units), ingame.TEXT_BYTES // 2)
        self.assertEqual(units[-1], 0)


if __name__ == "__main__":
    unittest.main()
