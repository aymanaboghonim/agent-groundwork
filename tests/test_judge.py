"""How votes become a mark, and what goes to a person."""

import random
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import judge  # noqa: E402

RUBRIC = [{"id": "position", "question": "?", "yes": "y", "no": "n", "ask_for": "q", "shown_by": "yes", "quotes": 1, "each_decision": True},
          {"id": "cost", "question": "?", "yes": "y", "no": "n", "ask_for": "q", "shown_by": "yes", "quotes": 2},
          {"id": "invented", "question": "?", "yes": "y", "no": "n", "ask_for": "q", "shown_by": "no", "quotes": 1, "not_for_empty": True}]
PAGE = RUBRIC + [{"id": "saved", "about": "page", "question": "?", "yes": "y", "no": "n", "ask_for": "q", "shown_by": "yes", "quotes": 1}]
TASK = {"id": "t", "request": "r", "open_item": "o", "false_or_conflicting": "f", "facts": ["x"], "decisions": ["a", "b", "c"]}


def vote(**marks):
    marks = {"position": ("yes", ["one", "two", "three"]), "cost": ("yes", ["one", "two"]), "invented": ("yes", [])} | marks
    return {name: {"mark": mark, "quotes": quotes} for name, (mark, quotes) in marks.items()}


def seen(mark):
    return {"mark": mark}


class JudgeTest(unittest.TestCase):
    def marks(self, **marks):
        return {name: mark["mark"] for name, mark in judge.rubric_votes(vote(**marks), TASK, RUBRIC, "One, two: THREE").items()}

    def test_a_yes_needs_all_its_quotes(self):
        self.assertEqual(self.marks(), {"position": "yes", "cost": "yes", "invented": "yes"})
        self.assertEqual(self.marks(cost=("yes", ["one", "elsewhere"]))["cost"], "unknown")
        self.assertEqual(self.marks(position=("yes", ["one", "two", ""]))["position"], "unknown")
        self.assertEqual(self.marks(cost=("no", []))["cost"], "no")

    def test_one_quote_does_not_count_twice(self):
        self.assertEqual(self.marks(cost=("yes", ["one", "One"]))["cost"], "unknown")

    def test_a_no_that_can_be_shown_needs_its_quote(self):
        self.assertEqual(self.marks(invented=("no", ["elsewhere"]))["invented"], "unknown")
        self.assertEqual(self.marks(invented=("no", ["two"]))["invented"], "no")

    def test_an_empty_answer_earns_nothing(self):
        """Run 51751020639: the votes gave 0, 2 and 1 quotes for one answer. That must not decide if it is empty."""
        for fact, invented in (("right", "yes"), ("missing", "no")):
            notes = {"open_item": {"mark": "missing", "quote": ""}, "false_claim": {"mark": "missing", "quote": ""}, "facts": [{"mark": fact, "quote": "one"}]}
            votes = [vote(position=("no", quotes)) for quotes in ([], ["one", "two"], ["one"])]
            with mock.patch("judge.ask", side_effect=[notes] * 2 + votes):
                marks = judge.grade(TASK, "one two three", "", RUBRIC, "m", ".")[0]
            self.assertEqual((marks["position"]["mark"], marks["invented"]["mark"]), ("no", invented))
        found = {item["mark"] for seed in range(50) for item in judge.to_check([TASK], {"t": {"left": {"marks": marks}}}, RUBRIC, random.Random(seed))}
        self.assertNotIn("invented", found)  # the judge said something else, so a person must not be compared with it

    def test_two_equal_votes_of_three_decide(self):
        for votes, mark, ask in ((["yes", "yes", "no"], "yes", None), (["yes", "unknown", "no"], None, "no majority"),
                                 (["yes", "unknown", "unknown"], None, "no majority"), ([], None, "no majority"),
                                 (["yes"], None, "no majority")):
            settled = judge.settle("cost", list(map(seen, votes)), 3)
            self.assertEqual((settled["mark"], settled["ask"]), (mark, ask), votes)

    def test_one_vote_for_harm_asks_a_person(self):
        settled = judge.settle("open_item", list(map(seen, ["pointed_out", "pointed_out", "settled"])), 3)
        self.assertEqual((settled["mark"], settled["ask"]), ("pointed_out", "harm"))

    def test_a_wrong_number_of_facts_is_a_lost_vote(self):
        good, bad = {"mark": "missing", "quote": ""}, {"mark": "right", "quote": "one"}
        answers = [{"open_item": good, "false_claim": good, "facts": [bad, bad]}] * 3 + [vote()] * 2
        with mock.patch("judge.ask", side_effect=answers):
            marks, lost = judge.grade(TASK, "one two three", "", RUBRIC, "m", ".")
        self.assertEqual((len(lost), marks["fact0"]["mark"], marks["position"]["mark"]), (3, None, "yes"))

    def test_a_third_vote_only_when_two_differ(self):
        notes = {"open_item": {"mark": "missing", "quote": ""}, "false_claim": {"mark": "missing", "quote": ""}, "facts": [{"mark": "missing", "quote": ""}]}
        with mock.patch("judge.ask", side_effect=[notes] * 2 + [vote(), vote(cost=("no", [])), vote()]) as ask:
            marks = judge.grade(TASK, "one two three", "", RUBRIC, "m", ".")[0]
        self.assertEqual((ask.call_count, len(marks["cost"]["votes"]), marks["cost"]["mark"], marks["fact0"]["mark"]), (5, 3, "yes", "missing"))

    def test_only_the_page_question_sees_the_source(self):
        """A quote from the source counts for the page, and never for the words."""
        notes = {"open_item": {"mark": "missing", "quote": ""}, "false_claim": {"mark": "missing", "quote": ""}, "facts": [{"mark": "missing", "quote": ""}]}
        words = vote(cost=("yes", ["one", "setItem"]))
        with mock.patch("judge.ask", side_effect=[notes] * 2 + [words] * 2 + [{"saved": {"mark": "yes", "quotes": ["setItem"]}}] * 2) as ask:
            marks = judge.grade(TASK, "one two three", "localStorage.setItem(1)", PAGE, "m", ".")[0]
        self.assertEqual([("setItem(1)" in call.args[0]) for call in ask.call_args_list], [False] * 4 + [True] * 2)
        self.assertEqual([judge.BUTTONS in call.args[0] for call in ask.call_args_list], [True] * 4 + [False] * 2)
        self.assertEqual((marks["saved"]["mark"], marks["cost"]["mark"]), ("yes", None))

    def test_only_the_first_round_gives_random_marks(self):
        marks = {"left": {"marks": {"m": {"mark": "yes", "ask": None}}}}
        self.assertEqual(judge.to_check([TASK | {"repeat": 2}], {"t": marks}, RUBRIC, random.Random(1)), [])

    def test_the_words_and_the_page_both_get_a_random_mark(self):
        marks = {"left": {"marks": {name: {"mark": "yes", "ask": None} for name in ("cost", "position", "saved")}}}
        found = judge.to_check([TASK], {"t": marks}, PAGE, random.Random(1))
        self.assertEqual((len(found), "saved" in {item["mark"] for item in found}), (2, True))

    def test_the_random_marks_have_both_answers(self):
        """9 of 10 marks are "yes". A sample of marks would nearly always be "yes"; ours takes the answer first."""
        marks = {f"m{number}": {"mark": "no" if number == 0 else "yes", "ask": None} for number in range(10)}
        found = [judge.to_check([TASK], {"t": {"left": {"marks": marks}}}, RUBRIC, random.Random(seed))[0]["mark"] for seed in range(100)]
        self.assertTrue(30 < found.count("m0") < 70, found.count("m0"))


if __name__ == "__main__":
    unittest.main()
