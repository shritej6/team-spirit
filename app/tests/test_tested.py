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
from app.lineage import trace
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
        for asked, words in (("server that runs now", "13 states"), ("nobody kills", "None failed"), ("become faster", "19 to 34%"), ("power goes", "1,103 machines"), ("middle of a step", "52 of 52"),
                             ("faster than", "23 s and plain restarts 15 s"), ("faster than", "30 s and plain restarts 119 s"),
                             ("talk to each other", "126 saves"), ("Ubuntu", "174 instants"), ("Valkey", "74 of 211")):
            [text] = [found for question, found in said.items() if asked in question]
            self.assertIn(words, text)

    def test_each_document_is_there(self) -> None:
        for test in tested.tests():
            self.assertTrue((ROOT / test["link"].removeprefix(tested.DOCS).partition("#")[0]).is_file(), test["link"])

    def test_the_exported_page_holds_them(self) -> None:
        self.assertEqual(answers(Runs(RECORDED, None))["/api/tests"], tested.tests())

    def test_the_tour_leads_to_recorded_runs_by_the_names_in_the_menu(self) -> None:
        page = (ROOT / "app/static/index.html").read_text()
        tour = page[page.index('<div id="tour"'):page.index("How it works inside")]
        [both] = re.findall(r"tour = \[(.+?)\]", (ROOT / "app/static/app.js").read_text())
        runs = re.findall(r'"(.+?)-"', both)
        for run in runs:  # the tour says that all but one are copies, and that the saved machine itself is not killed
            entries = trace(next(RECORDED.glob(f"{run}-[0-9]*")))["entries"]
            self.assertEqual([one["id"] for one in entries if (one.get("began_as") or {}).get("how") == "went on"], ["root:0"])
        self.assertEqual([len(list(RECORDED.glob(f"{run}-[0-9]*"))) for run in runs], [1, 1])
        titles = [run["title"] for run in answers(Runs(RECORDED, None))["/api/runs"]["runs"]]
        named = re.findall(r"<li><b>(.+?)[.,]</b>", tour)
        self.assertEqual(len(named), 5)
        places = [next(at for at, title in enumerate(titles) if title.startswith(name)) for name in named]
        self.assertEqual(places, sorted(places))

    def test_the_last_stop_of_the_tour_names_every_other_run_of_the_menu(self) -> None:
        script = (ROOT / "app/static/guide.js").read_text()
        others = re.findall(r'"(.+?)[:,.](?: [^"]*)?"', script[script.index("OTHERS = ["):script.index("/** The last two stops")])
        titles = [run["title"] for run in answers(Runs(RECORDED, None))["/api/runs"]["runs"]]
        left = [title for title in titles if not any(title.startswith(name) for name in [*others, "Safe upgrade"])]
        self.assertEqual((len(others), left), (4, []))
        self.assertTrue(all(any(title.startswith(name) for title in titles) for name in others), others)

    def test_a_failed_normal_upgrade_is_not_hidden(self) -> None:
        found = tested._thousands()
        found[-1]["failed"] = 1
        with unittest.mock.patch("app.tested._thousands", return_value=found), self.assertRaisesRegex(ValueError, "no longer fits"):
            tested.thousand()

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
