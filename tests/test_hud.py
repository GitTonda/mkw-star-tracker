import unittest

from mkw_star_tracker.hud import BAD, GOLD, GOOD, HIDDEN, MENU, RACE, RESULT, TIGHT, HudModel
from mkw_star_tracker.view import BEHIND, DONE, OK, WARN, View


def racing(margin=34, status=OK, losses=(), **kw):
    return View(header="Flower Cup 50cc, race 2 of 4", course_id=5, race=2, status=status, margin=margin,
                losses=list(losses), cup=[("ok", "262"), ("current", ""), ("pending", ""), ("pending", "")], live=True, **kw)


class MenuHud(unittest.TestCase):
    LAST = {"cup": 5, "cls": 0, "races": 2, "marks": ["ok", "fail", "pending", "pending"], "complete": False, "rank": None}
    CARD = {"number": "B", "word": "Banana Cup 50cc", "sub": "Flame Runner · Funky Kong", "state": GOLD}

    def test_menus_no_longer_keep_the_last_race(self):
        m = HudModel()
        m.update(racing(34), 0)
        h = m.update(View(sub="In the menus", menu={"card": self.CARD, "last": None, "last_age": None}), 1)
        self.assertEqual((h.mode, h.number, h.word, h.sub), (MENU, "B", "Banana Cup 50cc", "Flame Runner · Funky Kong"))

    def test_cup_just_left_first_then_the_next_target(self):
        m = HudModel()
        menu = {"card": self.CARD, "last": self.LAST, "last_age": 2.0, "last_label": "Banana Cup 50cc"}
        h = m.update(View(menu=menu), 0)
        self.assertEqual((h.number, h.word, h.cup), ("2/4", "left", ("ok", "x", "", "")))
        h = m.update(View(menu={**menu, "last_age": 60.0}), 0)
        self.assertEqual(h.number, "B")
        done = {**self.LAST, "races": 4, "complete": True, "rank": 0}
        h = m.update(View(menu={**menu, "last": done}), 0)
        self.assertEqual((h.number, h.state), ("3★", GOLD))

    def test_can_be_switched_off(self):
        m = HudModel({"show_menu": False})
        self.assertEqual(m.update(View(menu={"card": self.CARD}), 0).mode, HIDDEN)


class HudStates(unittest.TestCase):
    def test_hidden_outside_a_grand_prix(self):
        self.assertEqual(HudModel().update(View(sub="Waiting"), 0).mode, HIDDEN)

    def test_margin_states(self):
        m = HudModel()
        h = m.update(racing(34), 0)
        self.assertEqual((h.mode, h.number, h.word, h.state, h.cup), (RACE, "+34", "spare", GOOD, ("ok", "now", "", "")))
        self.assertEqual(HudModel().update(racing(6, WARN), 0).state, TIGHT)
        h = HudModel().update(racing(-22, BEHIND), 0)
        self.assertEqual((h.number, h.word, h.state), ("−22", "short", BAD))

    def test_before_there_is_a_pace(self):
        h = HudModel().update(racing(None, finish_by="1:40.37"), 0)
        self.assertEqual((h.number, h.word), ("1:40.37", "finish by"))

    def test_out_of_reach_keeps_the_score_and_says_the_best_left(self):
        h = HudModel().update(racing(12, OK, gone=True, best_rank=2), 0)
        self.assertEqual((h.number, h.word, h.state, h.sub, h.sub_bad), ("+12", "spare", GOOD, "best 1 star", True))
        h = HudModel().update(racing(-60, BEHIND, gone=True, best_rank=4), 0)
        self.assertEqual((h.number, h.sub), ("−60", "best rank B"))

    def test_race_result_and_secured_flash(self):
        m = HudModel()
        m.update(racing(12), 0)
        done = racing(None, OK, finished=True, headline="262")
        done.cup = [("ok", "262"), ("ok", "262"), ("pending", ""), ("pending", "")]
        h = m.update(done, 1)
        self.assertEqual((h.mode, h.number, h.word, h.sub, h.flash), (RESULT, "262", "secured", "race 2", "Secured"))
        self.assertEqual(m.update(done, 4).flash, "")  # gone after two seconds

    def test_cup_complete(self):
        m = HudModel()
        m.update(racing(20), 0)
        h = m.update(racing(None, DONE, finished=True, headline="3 stars"), 1)
        self.assertEqual((h.number, h.state, h.flash, h.flash_state), ("3★", GOLD, "3 stars", GOLD))


class Flashes(unittest.TestCase):
    def test_a_wall_flashes_for_two_seconds(self):
        m = HudModel()
        m.update(racing(34), 0)
        h = m.update(racing(14, losses=[("Walls", -20)]), 1)
        self.assertEqual(h.flash, "Wall −20")
        self.assertEqual(m.update(racing(14, losses=[("Walls", -20)]), 2.5).flash, "Wall −20")
        self.assertEqual(m.update(racing(14, losses=[("Walls", -20)]), 3.1).flash, "")

    def test_off_road_adds_up_into_one_flash(self):
        m = HudModel()
        m.update(racing(34), 0)
        for i, t in enumerate((1.0, 1.3, 1.6), 1):
            h = m.update(racing(34 - i * 5, losses=[("Off-road", -5 * i)]), t)
        self.assertEqual(h.flash, "Off-road −15")

    def test_a_new_kind_replaces_the_flash(self):
        m = HudModel()
        m.update(racing(34), 0)
        m.update(racing(14, losses=[("Walls", -20)]), 1)
        h = m.update(racing(-16, BEHIND, losses=[("Walls", -20), ("Hits", -30)]), 1.5)
        self.assertEqual(h.flash, "Hit −30")

    def test_nothing_flashes_when_a_race_starts_with_losses(self):
        m = HudModel()
        m.update(racing(34, losses=[("Walls", -20)]), 0)   # joined mid-race: no flash for what came before
        self.assertEqual(m.update(racing(34, losses=[("Walls", -20)]), 0.1).flash, "")


if __name__ == "__main__":
    unittest.main()


class Steadiness(unittest.TestCase):
    def test_loading_screens_keep_the_last_hud(self):
        m = HudModel()
        m.update(racing(34), 0)
        done = racing(None, OK, finished=True, headline="262")
        m.update(done, 1)
        h = m.update(View(sub="Not in a race"), 2)
        self.assertEqual((h.mode, h.number), (RESULT, "262"))
        self.assertEqual(h.flash, "")   # no stale flash after the race

    def test_colour_holds_half_a_second(self):
        m = HudModel()
        self.assertEqual(m.update(racing(16), 0).state, GOOD)
        self.assertEqual(m.update(racing(14, WARN), 0.1).state, GOOD)    # dips under +15 briefly
        self.assertEqual(m.update(racing(16), 0.2).state, GOOD)
        self.assertEqual(m.update(racing(14, WARN), 0.3).state, GOOD)
        self.assertEqual(m.update(racing(13, WARN), 0.9).state, TIGHT)   # stayed tight: switch
