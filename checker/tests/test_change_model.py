"""The design of one change over several machines: it holds, and each of its rules is needed."""
import unittest
from dataclasses import fields

from checker.change_rules import Rules, World
from checker.change_search import NEEDED, WORLDS, search, without


class TheDesign(unittest.TestCase):
    def test_every_promise_holds_in_every_world(self):
        for name, world in WORLDS.items():
            with self.subTest(name):
                result = search(world)
                self.assertEqual((result.broken, result.trace), ("", ()))
                self.assertGreater(result.states, 1000, "too few states: the world is empty")

    def test_every_rule_has_a_control(self):
        self.assertEqual({field.name for field in fields(Rules)}, set(NEEDED))

    def test_a_promise_breaks_without_each_rule(self):
        for rule, (_, promise) in NEEDED.items():
            with self.subTest(rule):
                result = without(rule)
                self.assertEqual(result.broken, promise)
                self.assertTrue(result.trace)


class TheWindows(unittest.TestCase):
    def test_window_a_is_not_safe_while_a_machine_can_still_join(self):
        result = search(World((0, 1), 1, 1, window="A"))
        self.assertEqual(result.broken, "memory was lost in a window")
        self.assertIn("1 joins", result.trace[result.trace.index("server 1 loses power"):])


if __name__ == "__main__":
    unittest.main()
