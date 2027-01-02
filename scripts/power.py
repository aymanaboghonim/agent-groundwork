#!/usr/bin/env python3
"""The chance that a planned comparison finds a difference as big as the one that an earlier run showed.

    python3 scripts/power.py docs/experiments/review-page-3 RESULT_FOLDER TASKS ROUNDS

RESULT_FOLDER is an earlier result, with marks.json and key.json. It draws tasks and runs from that result again and again,
plays the planned experiment 4,000 times, and counts how often the sign test finds the difference. A rough number: it
believes that new tasks behave like the old ones. Below 80%, "not shown to help" says more about the size of the
experiment than about the plugin. scripts/experiment.py does not start such a plan (P-21). Standard library only.
"""

import json
import math
import random
import sys
from pathlib import Path

PLAYS = 4000


def wins_needed(different, most=0.05):
    """The fewest wins, in tasks that are not equal, that chance alone gives in less than 5% of cases."""
    chance = lambda wins: sum(math.comb(different, n) for n in range(wins, different + 1)) / 2 ** different
    return next((wins for wins in range(different + 1) if chance(wins) < most), different + 1)


def scores_of(marks, key, criteria):
    """For each task, the scores of its runs with the plugin and without it."""
    scores = {}
    for name, sides in marks.items():
        task = scores.setdefault(name.rsplit("-r", 1)[0], {True: [], False: []})
        for side, result in sides.items():
            task[key[name][side]["plugin"]].append(sum(result["marks"][criterion]["mark"] == "yes" for criterion in criteria))
    return list(scores.values())


def chance_to_find(scores, tasks, rounds, choose):
    found, needed = 0, [wins_needed(number) for number in range(tasks + 1)]
    for _ in range(PLAYS):
        higher = lower = 0
        for task in choose.choices(scores, k=tasks):
            ours, alone = (sum(choose.choices(task[plugin], k=rounds)) for plugin in (True, False))
            higher, lower = higher + (ours > alone), lower + (ours < alone)
        found += higher >= needed[higher + lower]
    return found / PLAYS


def main(arguments):
    if len(arguments) != 4:
        print(__doc__)
        return 2
    read = lambda path: json.loads(path.read_text(encoding="utf-8"))
    result, (tasks, rounds) = Path(arguments[1]), map(int, arguments[2:])
    for part in ("words", "page"):
        criteria = [criterion["id"] for criterion in read(Path(arguments[0]) / "rubric.json") if criterion.get("about", "words") == part]
        scores = scores_of(read(result / "marks.json"), read(result / "key.json"), criteria)
        print(f"{part}: {chance_to_find(scores, tasks, rounds, random.Random(1)):.0%}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
