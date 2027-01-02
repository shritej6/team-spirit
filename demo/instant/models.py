"""The engine's tables for the questions of instant.py and race.py.

The shares are only for the engine, which starts the likeliest future first.
They are not how likely something is in real life, and the results count
futures instead. usage: models.py PLACES COPIES
"""
import json
import sys

LATER = "1/64"                            # of each copy that leaves the machine that goes on


def equal(count):
    """A table in which each of `count` answers has the same share."""
    return {"one_of": [f"1/{count}"] * count}


def models(places, copies):
    """The table for each question: `here`, `first` and `again` at a step, `place` and `copy`
    in the test of many copies."""
    return {"here": {"one_of": ["62/64", LATER, LATER]}, "first": {"one_of": ["63/64", LATER]},
            "again": {"one_of": ["63/64", LATER]}, "place": equal(places), "copy": equal(copies)}


if __name__ == "__main__":
    print(json.dumps(models(int(sys.argv[1]), int(sys.argv[2]))))
