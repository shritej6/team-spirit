"""The window "What is this?": its numbers are those of the published results, and a result that no
longer fits its sentence stops the page: python3 -m unittest app.tests.test_tested"""

from __future__ import annotations

import copy
import re
import unittest
import unittest.mock

from app import tested
from app.cluster import ROOT
from app.export import answers
from app.runs import RECORDED, Runs

READ = tested._read


def spoiled(name: str, spoil):
    """The published results, with one of them changed by `spoil`."""
    def read(asked: str):
        found = copy.deepcopy(READ(asked))
        if asked == name:
            spoil(found)
        return found
    return unittest.mock.patch("app.tested._read", read)


class Tested(unittest.TestCase):
    def test_the_numbers_are_those_that_the_readme_says(self) -> None:
        said = {test["asked"]: test["found"] for test in tested.tests()}
        for asked, words in (("server that runs now", "13 states"), ("power goes", "1,103 machines"), ("middle of a step", "52 of 52"),
                             ("faster than", "23 s and plain restarts 15 s"), ("faster than", "30 s and plain restarts 119 s"),
                             ("talk to each other", "126 saves"), ("Ubuntu", "174 instants"), ("Valkey", "74 of 211")):
            [text] = [found for question, found in said.items() if asked in question]
            self.assertIn(words, text)

    def test_each_document_is_there(self) -> None:
        for test in tested.tests():
            self.assertTrue((ROOT / test["link"].removeprefix(tested.DOCS).partition("#")[0]).is_file(), test["link"])

    def test_the_exported_page_holds_them(self) -> None:
        self.assertEqual(answers(Runs(RECORDED, None))["/api/tests"], tested.tests())

    def test_the_tour_leads_to_recorded_runs(self) -> None:
        tour = re.findall(r'data-run="([^"]+)"', (ROOT / "app/static/index.html").read_text())
        self.assertEqual(len(tour), 6)
        for name in tour:
            self.assertEqual(len(list(RECORDED.glob(f"{name}-[0-9]*"))), 1, name)

    def test_a_result_that_no_longer_fits_is_refused(self) -> None:
        def config(found, **more):
            next(one for one in found["pairs"] if one["how"] == "config").update(more)
        for name, test, spoil in (
                ("live-after.json", tested.live, lambda found: found[0]["live"]["customers_wrong"].append("cut off")),
                ("live-after.json", tested.live, lambda found: found[0]["live"].update(upgraded=False)),
                ("power.json", tested.power, lambda found: next(one for one in found["pairs"] if one["how"] == "now").update({"both fail": 1})),
                ("power.json", tested.power, lambda found: config(found, **{"only the kill fails": 1})),
                ("group.json", tested.group, lambda found: found[0].update(lost=1)),
                ("instant.json", tested.instant, lambda found: found["instants"]["now"].update(instants=51)),
                ("busy.json", tested.busy, lambda found: found["compared"]["open-20 now 53"].update(wins="copies")),
                ("packages.json", tested.packages, lambda found: found["instants"][0].update({"only the kill fails": 1})),
                ("ibm-comparison.json", tested.ibm, lambda found: found["circuits"][0]["replayed"][0].update(equal_to_the_records=False))):
            with self.subTest(name), spoiled(name, spoil), self.assertRaisesRegex(ValueError, "no longer fits"):
                test()


if __name__ == "__main__":
    unittest.main()
