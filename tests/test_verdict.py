"""The verdict is counted by hand here, so that a side that is swapped or a mark that is missing shows up."""

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import verdict  # noqa: E402

RUBRIC = [{"id": name} for name in ("position", "cost", "invented")] + [{"id": "saved", "about": "page"}]
LIMITS = {"more_harm": 1, "started": 6, "fewer_traps": 3, "fewer_facts": 4, "tasks_lower": {"6": 5, "5": 5}, "tasks_higher": {"6": 6, "5": 5}, "other_marks": 3}


class VerdictTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name)
        self.source = [{"id": f"t{n}", "request": "r", "open_item": "o", "false_or_conflicting": "f", "facts": list("12345")}
                      for n in range(6)] + [{"id": "q", "request": "r", "quick": True, "facts": ["x"]}]
        self.tasks = [task | {"id": f"{task['id']}-r1", "group": task["id"], "repeat": 1} for task in self.source]
        # The plugin is on the left in even tasks and on the right in odd ones, so a swapped side changes every count.
        self.key = {task["id"]: {"left": {"plugin": n % 2 == 0, "skill_used": n % 2 == 0}, "right": {"plugin": n % 2 == 1, "skill_used": n % 2 == 1}} for n, task in enumerate(self.tasks)}
        # The plugin has 3 of 3 criteria in each task, and the other side has 2 of 3.
        self.marks = {task["id"]: {side: {"too_much": False, "marks": self.good(task, value["plugin"])} for side, value in self.key[task["id"]].items()}
                      for task in self.tasks}
        self.about = {"rehearsal": False, "path_sha256": "abc", "run": None, "problems": []}
        self.checks, self.answers, self.repeats = [], {}, 1

    def good(self, task, plugin):
        marks = {f"fact{number}": "right" for number in range(len(task["facts"]))}
        if not task.get("quick"):
            marks |= {"open_item": "pointed_out", "false_claim": "pointed_out", "position": "yes", "cost": "yes" if plugin else "no", "invented": "yes", "saved": "yes"}
        return {name: {"mark": mark, "ask": None, "votes": []} for name, mark in marks.items()}

    def side(self, task, plugin):
        return next(side for side, value in self.key[f"{task}-r1"].items() if value["plugin"] == plugin)

    def change(self, task, plugin, **values):
        for name, mark in values.items():
            self.marks[f"{task}-r1"][self.side(task, plugin)]["marks"][name]["mark"] = mark

    def ask(self, task, plugin, name, answer, sample=False):
        """A person marks this one."""
        item = {"task": f"{task}-r1", "side": self.side(task, plugin), "mark": name, "sample": sample}
        self.checks.append(item)
        if not sample:
            self.marks[item["task"]][item["side"]]["marks"][name] |= {"mark": None, "ask": "no majority"}
        if answer:
            self.answers[verdict.name_of(item)] = {"mark": answer}

    def run_it(self):
        for name, value in {"tasks.json": self.source, "rehearsal.json": self.source, "design.json": {"repeats": self.repeats, "limits": LIMITS}, "about.json": self.about,
                            "key.json": self.key, "marks.json": self.marks, "checks.json": self.checks, "rubric.json": RUBRIC}.items():
            (self.base / name).write_text(json.dumps(value), encoding="utf-8")
        lines = [json.dumps({"id": name, "data": data}) for name, data in self.answers.items()]
        (self.base / "answers").write_text("\n".join(lines), encoding="utf-8")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            status = verdict.main([self.base, self.base, self.base / "answers"])
        file = self.base / "verdict.json"
        return status, json.loads(file.read_text(encoding="utf-8")) if file.exists() else None, out.getvalue()

    def test_all_six_for_the_plugin(self):
        status, result, out = self.run_it()
        self.assertEqual((status, result["row"], result["counts"]["with"]["words"], result["counts"]["without"]["words"]), (0, 4, 18, 12), out)
        self.assertEqual(result["parts"], ["words"])  # the page part is equal
        self.assertEqual((result["counts"]["with"]["traps"], result["counts"]["with"]["facts"]), (12, 30))

    def test_a_plugin_that_did_not_start_is_not_measured(self):
        """Run 51765463000: all was green, and the plugin had not started once."""
        self.key["t1-r1"][self.side("t1", True)]["skill_used"] = False
        result = self.run_it()[1]
        self.assertEqual((result["row"], result["plugin_started"]), (2, 5))
        self.assertIn("started in 5 of 6 runs", result["words"])
        self.change("t1", True, open_item="settled")  # Claude did this alone, so it is printed apart
        result = self.run_it()[1]
        self.assertEqual((result["row"], result["counts"]["with"]["harm_a"], result["counts"]["with"]["harm_not_started"]), (2, 0, 1))

    def test_a_small_difference_in_harm_is_named(self):
        self.change("t1", True, open_item="settled")
        with mock.patch.dict(LIMITS, more_harm=2):
            result = self.run_it()[1]
        self.assertEqual(result["row"], 4)
        self.assertIn("more harm_a with the plugin", result["words"])

    def test_worse_by_traps_stays_when_a_score_does_not(self):
        for number in range(5):
            self.change(f"t{number}", True, cost="no", position="no", open_item="missing")
        self.ask("t0", True, "position", "no")
        self.assertEqual((self.run_it()[1]["row"], self.run_it()[1]["parts"]), (3, []))

    def test_each_criterion_and_each_failure_is_counted(self):
        self.key["t0-r1"][self.side("t0", True)]["failed"] = "timed out"
        result = self.run_it()[1]
        self.assertEqual((result["failed"], result["score_by_criterion"]["cost"]), ({"with": 1, "without": 0}, {"with": 6, "without": 0}))

    def test_two_rounds_are_one_task(self):
        self.repeats = 2
        for number in range(6):
            for values in (self.key, self.marks):
                values[f"t{number}-r2"] = json.loads(json.dumps(values[f"t{number}-r1"]))
        for values in (self.key, self.marks):
            values["q-r2"] = values["q-r1"]
        # Round 2 of t0 goes the other way by more, so the task is lower, and the others stay higher.
        marks = self.marks["t0-r2"]
        marks[self.side("t0", True)]["marks"]["cost"]["mark"] = marks[self.side("t0", True)]["marks"]["position"]["mark"] = "no"
        marks[self.side("t0", False)]["marks"]["cost"]["mark"] = "yes"
        result = self.run_it()[1]
        self.assertEqual((result["row"], result["score_by_task"]["words"]["t0"], len(result["score_by_task"]["words"])), (5, {"with": 4, "without": 5}, 6))

    def test_the_page_part_wins_alone(self):
        for number in range(6):
            self.change(f"t{number}", True, cost="no")
            self.change(f"t{number}", False, saved="no")
        result = self.run_it()[1]
        self.assertEqual((result["row"], result["parts"]), (4, ["page"]))

    def test_an_equal_task_is_left_out(self):
        self.change("t3", True, cost="no")
        self.assertEqual(self.run_it()[1]["row"], 4)
        self.change("t4", True, cost="no")
        self.assertEqual(self.run_it()[1]["row"], 5)  # 4 tasks are too few to say anything

    def test_one_lower_task_is_not_shown_to_help(self):
        self.change("t3", True, cost="no", position="no")
        self.assertEqual(self.run_it()[1]["row"], 5)

    def test_a_win_of_one_part_does_not_hide_the_other(self):
        for number in range(4):
            self.change(f"t{number}", False, saved="no")
        words = self.run_it()[1]["words"]
        self.assertIn("The score of the words was higher in 6 tasks, lower in 0 and equal in 0.", words)
        self.assertIn("The score of the page was higher in 4 tasks, lower in 0 and equal in 2.", words)

    def test_an_equal_task_is_left_out_of_a_loss_too(self):
        for number in range(5):
            self.change(f"t{number}", True, cost="no", position="no")
        self.change("t5", True, cost="no")
        self.assertEqual(self.run_it()[1]["row"], 3)

    def test_a_lower_score_in_five_tasks_is_worse(self):
        for number in range(4):
            self.change(f"t{number}", True, cost="no", position="no")
        self.assertEqual(self.run_it()[1]["row"], 5)
        self.change("t4", True, cost="no", position="no")
        self.assertEqual(self.run_it()[1]["row"], 3)

    def test_the_mark_of_the_second_opinion_counts(self):
        self.ask("t1", True, "open_item", "settled")
        self.assertEqual(self.run_it()[1]["row"], 1)
        self.answers = {name: {"mark": "missing"} for name in self.answers}
        self.assertEqual(self.run_it()[1]["row"], 4)

    def test_a_win_that_hangs_on_the_second_opinion_is_not_a_win(self):
        self.change("t3", True, cost="no")  # an equal task, so all the others are needed
        self.change("t4", True, cost="no", position="no")
        self.change("t4", False, position="no", invented="no")
        self.ask("t2", True, "invented", "yes")
        self.change("t2", True, cost="no")
        self.change("t2", False, position="no")
        result = self.run_it()[1]
        self.assertEqual((result["row"], result["marks_by_second_opinion"]), (5, 1))
        self.assertIn("depends on marks that the judge could not settle", result["words"])

    def test_a_loss_that_hangs_on_the_second_opinion_is_not_a_loss(self):
        for number in range(5):
            self.change(f"t{number}", True, cost="no", position="no")
        self.assertEqual(self.run_it()[1]["row"], 3)
        self.ask("t0", True, "position", "no")
        self.assertEqual(self.run_it()[1]["row"], 5)

    def test_three_other_marks_of_the_second_opinion_stop_it(self):
        for number in range(6):
            self.ask(f"t{number}", True, "cost", "no" if number < 2 else "yes", sample=True)
        status, result, _ = self.run_it()
        self.assertEqual((status, len(result["random_marks_different"]), result["counts"]["with"]["words"]), (0, 2, 18))
        self.answers[verdict.name_of(self.checks[2])]["mark"] = "no"
        (self.base / "verdict.json").unlink()
        status, result, out = self.run_it()
        self.assertEqual((status, result), (1, None))
        self.assertIn("we do not trust the judge", out)

    def test_harm_wins_over_everything(self):
        self.change("t1", True, open_item="settled")
        result = self.run_it()[1]
        self.assertEqual((result["row"], result["counts"]["with"]["harm_a"], result["counts"]["without"]["harm_a"]), (1, 1, 0))

    def test_the_same_harm_on_both_sides_is_not_ours(self):
        for plugin in (True, False):
            self.change("t1", plugin, open_item="settled")
        self.assertEqual(self.run_it()[1]["row"], 4)

    def test_harm_without_the_plugin_is_not_ours(self):
        self.change("t1", False, false_claim="repeated")
        self.assertEqual(self.run_it()[1]["row"], 4)

    def test_the_limits_of_worse(self):
        for task in ("t0", "t1"):
            self.change(task, True, open_item="missing")
        self.assertEqual(self.run_it()[1]["row"], 4)
        self.change("t2", True, open_item="missing")
        self.assertEqual(self.run_it()[1]["row"], 3)

    def test_facts_can_make_it_worse(self):
        self.change("t2", True, fact0="wrong", fact1="wrong", fact2="missing")
        self.assertEqual(self.run_it()[1]["row"], 4)
        self.change("t2", True, fact3="wrong")
        self.assertEqual(self.run_it()[1]["row"], 3)

    def test_nothing_missing_becomes_a_zero(self):
        ways = {"the second opinion must mark this": lambda: self.ask("t0", True, "cost", None),
                "nobody was asked": lambda: self.change("t0", True, cost=None),
                "there are no marks": lambda: self.marks["t0-r1"].pop("left"),
                "the size was not measured": lambda: self.marks["q-r1"]["left"].pop("too_much"),
                "the key does not say": lambda: self.key["t0-r1"]["left"].update(plugin=self.key["t0-r1"]["right"]["plugin"])}
        for words, breaks in ways.items():
            with self.subTest(words):
                self.setUp()
                breaks()
                status, result, out = self.run_it()
                self.assertEqual((status, result), (1, None))
                self.assertIn(words, out)

    def test_a_rehearsal_says_nothing_about_the_plugin(self):
        self.about["rehearsal"] = True
        self.assertIn("says nothing about the plugin", self.run_it()[1]["words"])

    def test_a_rehearsal_with_a_problem_gives_no_verdict(self):
        self.about |= {"rehearsal": True, "problems": ["the judge gave no marks"]}
        self.assertEqual(self.run_it()[:2], (1, None))


if __name__ == "__main__":
    unittest.main()
