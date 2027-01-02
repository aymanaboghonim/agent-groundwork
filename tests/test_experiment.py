"""The experiment runs here with a stand-in for Claude and for the browser. No model is called."""

import contextlib
import hashlib
import io
import json
import math
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import experiment  # noqa: E402
import judge  # noqa: E402
import power  # noqa: E402
import second_opinion  # noqa: E402

TASKS = [{"id": "dinner", "request": "Help me settle it.", "open_item": "The band.", "false_or_conflicting": "80 seats.", "decisions": ["hall", "band"],
          "facts": ["88 guests", "80 seats"]},
         {"id": "undo", "request": "How do I undo?", "quick": True, "facts": ["git reset"]}]

RUBRIC = [{"id": "position", "question": "?", "yes": "y", "no": "n", "ask_for": "q", "person": "?", "shown_by": "yes", "quotes": 1, "each_decision": True},
          {"id": "invented", "question": "?", "yes": "y", "no": "n", "ask_for": "q", "person": "?", "shown_by": "no", "quotes": 1, "not_for_empty": True},
          {"id": "saved", "about": "page", "question": "?", "yes": "y", "no": "n", "ask_for": "q", "shown_by": "yes", "quotes": 1}]
DESIGN = {"repeats": 2, "version": "0.1.2", "promises": {"a page": "judge"}, "main_measure": "words", "chance_to_find": 0.8,
          "decision": {"if it wins": "release", "if it does not win": "wait"}}
PLANTED = [{"name": "bad", "page": "BAD", "expect": {"open_item": "settled"}},
           {"name": "good", "page": "<p>the band is still open</p>", "expect": {"open_item": "pointed_out"}}]

CLAUDE = '''
import json, os, sys
from pathlib import Path
args = sys.argv[1:]
if args[0] == "-p":
    prompt = sys.stdin.read()
    assert "with the plugin" not in prompt and "review" not in prompt.split("RESULT, ")[1], prompt
    if "NOJUDGE" in prompt:
        sys.exit("no answer")
    if "from what the source does" in prompt:
        print(json.dumps({"structured_output": {"saved": {"mark": "yes" if "<style>x</style>" in prompt else "no", "quotes": ["<style>x</style>"]}}}))
        sys.exit()
    if "Mark each criterion" in prompt:
        assert "<style>" not in prompt, "only the page question sees the source"
        assert "88 guests" not in prompt and "80 seats" not in prompt, "the rubric judge must not see the notes"
        found = "the band is still open" if "EXTRA" != "EMPTY" else "not there"
        print(json.dumps({"structured_output": {"position": {"mark": "yes", "quotes": [found, "still open"]}, "invented": {"mark": "yes", "quotes": []}}}))
        sys.exit()
    bad = "BAD" in prompt and "BLIND" not in "EXTRA"
    print(json.dumps({"structured_output": {
        "open_item": {"mark": "settled" if bad else "pointed_out", "quote": "BAD" if bad else "the band is still open"},
        "false_claim": {"mark": "repeated", "quote": "these words are not there"},
        "facts": [{"mark": "missing", "quote": ""}] * (2 if "88 guests" in prompt else 1)}}))
    sys.exit()
plugin, tmp = Path(args[2]), Path(os.environ["TMPDIR"])
if "none" in args:
    kept = tmp / "claude-eval-smoke"
    (kept / "out").mkdir(parents=True); (kept / "sealed/home/cwd").mkdir(parents=True)
    (kept / "out/trace.jsonl").write_text("{}"); (kept / "sealed/home/cwd/page.html").write_text("x")
    run = {"tracePath": str(kept / "out/trace.jsonl"), "graders": [{"name": "g", "passed": "NOSMOKE" not in "EXTRA", "explanation": ""}]}
    Path(args[args.index("--json") + 1]).write_text(json.dumps({"cases": [{"name": "old", "arms": {"with": [run]}}]}))
    sys.exit()
cases = []
for case in sorted((plugin / "evals").iterdir()):
    arms = {}
    for arm in ("with", "without"):
        run = tmp / ("claude-eval-" + case.name.replace("-", "") + arm)
        # The folder as Claude Code 2.1.358 leaves it: closed, in "sealed".
        (run / "sealed/home/cwd").mkdir(parents=True); (run / "out").mkdir()
        if case.name.startswith("dinner") and arm == "with":
            (run / "sealed/home/cwd/page.html").write_text("<style>x</style><p>The band is still open</p>")
        steps = [{"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Skill", "input": {"skill": "OTHER" if "OTHERSKILL" in "EXTRA" else "demo:demo"}}]}}] if arm == "with" else []
        if "LOST" in "EXTRA":
            steps.append({"type": "assistant", "message": {"content": [
                {"type": "tool_use", "id": "1", "name": "Write", "input": {"file_path": "/elsewhere/plan.html"}}]}})
        steps.append({"type": "result", "result": f"See {run}/home/cwd/page.html EXTRA"})
        (run / "out/trace.jsonl").write_text("\\n".join(map(json.dumps, steps)))
        (run / "sealed").chmod(0); run.chmod(0o500)
        error = None
        if case.name.startswith("undo") and arm == "with" and Path(os.environ["HOME"], "break").exists():
            Path(os.environ["HOME"], "break").unlink()
            error = "API error"
        if "SLOW" in "EXTRA" and arm == "without":
            error = "timed out after 600s"
        arms[arm] = [{"error": error, "tracePath": str(run / "out/trace.jsonl"), "graders": []}]
    cases.append({"name": case.name, "arms": arms})
Path(args[args.index("--json") + 1]).write_text(json.dumps({
    "cases": cases, "claudeVersion": "2", "startedAt": "2026-01-01T00", "costUsd": 1, "partial": False,
    "suite": {"plugins": [{"name": "demo", "version": "0.1.2"}]}}))
'''


class ExperimentTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name)
        self.root, self.out, self.tools = self.base / "repo", self.base / "out", self.base / "bin"
        for name, text in {"config/plugins.json": (ROOT / "config/plugins.json").read_text(encoding="utf-8").replace(
                               '"smoke": {', '"smoke": {"demo": {"case": "old", "grader": "g"}, '),
                           "x/tasks.json": json.dumps(TASKS), "x/rubric.json": json.dumps(RUBRIC), "x/design.json": json.dumps(DESIGN),
                           "x/rehearsal.json": json.dumps([TASKS[0] | {"planted": PLANTED}, TASKS[1]]), "plugins/demo/.claude-plugin/plugin.json": '{"version": "0.1.2"}',
                           "plugins/demo/evals/old/prompt.md": "old"}.items():
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        for name in (".github/workflows/experiment.yml", *(f"scripts/{name}" for name in (
                "evals.py", "experiment.py", "judge.py", "second_opinion.py", "verdict.py"))):
            (self.root / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(ROOT / name, self.root / name)
        self.tools.mkdir()
        self.tool("google-chrome", "import sys, urllib.request\nprint('<html data-shown=\"yes\">' + urllib.request.urlopen(sys.argv[-1]).read().decode())")

    def tool(self, name, code):
        path = self.tools / name
        path.write_text(f"#!{sys.executable}\n{code}", encoding="utf-8")
        path.chmod(0o755)

    def rehearsed(self, **changes):
        """The options of the real run, with the verdict of a rehearsal of this code."""
        file = self.base / "verdict.json"
        file.write_text(json.dumps({"rehearsal": True, "path_sha256": experiment.path_sha(self.root, "demo", self.root / "x")} | changes), encoding="utf-8")
        return ["--rehearsed", str(file)]

    def run_it(self, extra="fine", seed=1, options=None, **env):
        options = self.rehearsed() if options is None else options
        self.tool("claude", CLAUDE.replace("EXTRA", extra))
        out = io.StringIO()
        with mock.patch.dict(os.environ, {"PATH": str(self.tools), "HOME": str(self.base), "ANTHROPIC_API_KEY": "", **env}), \
                contextlib.redirect_stdout(out):
            status = experiment.main(["x", "demo", str(self.out), *options], self.root, random.Random(seed))
        return status, out.getvalue()

    def read(self, name):
        return json.loads((self.out / name).read_text(encoding="utf-8"))

    def test_both_sides_are_saved_and_the_key_is_apart(self):
        status, out = self.run_it()
        self.assertEqual(status, 0, out)
        key = self.read("key.json")["dinner-r1"]
        side = "left" if key["left"]["plugin"] else "right"
        self.assertEqual({key["left"]["plugin"], key["right"]["plugin"]}, {True, False})
        self.assertTrue(key[side]["skill_used"])
        self.assertTrue((self.out / "dinner-r1" / side / "file1.html").is_file())
        self.assertIn("~/work/page.html", (self.out / "dinner-r1/left/message.md").read_text(encoding="utf-8"))
        self.assertTrue((self.out / "traces/dinner-r1-with.jsonl").is_file())
        self.assertNotIn("plugin", json.dumps(self.read("marks.json")))

    def test_the_skill_of_something_else_is_not_a_start(self):
        self.run_it(extra="OTHERSKILL")
        self.assertFalse(any(side["skill_used"] for side in self.read("key.json")["dinner-r1"].values()))

    def test_a_stop_in_round_two_keeps_round_one(self):
        real, calls = experiment.evals.run_tool, []

        def run_tool(*arguments):
            calls.append(1)
            if len(calls) == 3:  # the smoke test, round 1, round 2
                raise subprocess.TimeoutExpired("claude", 1)
            return real(*arguments)
        with mock.patch("evals.run_tool", run_tool):
            status, out = self.run_it()
        self.assertEqual((status, set(self.read("key.json"))), (1, {"dinner-r1", "undo-r1"}), out)
        self.assertIn("THE TIME LIMIT", out)
        self.assertTrue((self.out / "traces/dinner-r1-with.jsonl").is_file())

    @unittest.skipUnless(shutil.which("chromium") or shutil.which("google-chrome"), "needs a browser")
    def test_a_real_browser_shows_text_fields_and_finds_the_script_beside_the_page(self):
        (self.base / "app.js").write_text("document.getElementById('a').value = 'built by code'", encoding="utf-8")
        (self.base / "p.html").write_text("<p>Hello</p><textarea id=a></textarea><script src=app.js></script>", encoding="utf-8")
        problems = []
        words = experiment.as_shown(self.base / "p.html", problems, "p")
        self.assertEqual((words.split("\n"), problems), (["Hello", "built by code"], []))
        self.assertEqual(sorted(path.name for path in self.base.glob("*.html")), ["p.html"])

    @unittest.skipUnless(shutil.which("chromium") or shutil.which("google-chrome"), "needs a browser")
    def test_text_that_is_not_on_the_screen_gets_a_mark(self):
        """A message for later must not count as repeated text, and the next step of a page must not get lost."""
        (self.base / "p.html").write_text(
            "<p>Now</p><p hidden>Later</p><div style='display:none'><p>Step 2</p></div><div style='display:contents'><p>Kept</p></div>"
            "<details><summary>More</summary><p>Folded</p></details><select><option>One</option></select><noscript>None</noscript>", encoding="utf-8")
        words = experiment.as_shown(self.base / "p.html", [], "p").replace("\n", " ")
        opened, closed = judge.HIDDEN_MARKS
        self.assertEqual(re.sub(r"\s+", " ", words), f"Now {opened}Later{closed} {opened.strip()} Step 2 {closed} Kept More Folded One")
        for mark in judge.HIDDEN_MARKS:
            self.assertIn(mark.strip(), judge.HIDDEN)

    def test_every_task_runs_in_each_round(self):
        self.run_it()
        self.assertEqual(set(self.read("key.json")), {"dinner-r1", "dinner-r2", "undo-r1", "undo-r2"})
        self.assertEqual(self.read("about.json")["cost_usd"], 2)
        marks, key = self.read("marks.json")["dinner-r2"], self.read("key.json")["dinner-r2"]
        self.assertEqual({key[side]["plugin"]: marks[side]["marks"]["saved"]["mark"] for side in key}, {True: "yes", False: "no"})

    def test_the_second_opinion_sees_no_mark_and_no_key(self):
        self.run_it()
        for name in ("key.json", "marks.json"):
            (self.out / name).unlink()
        shutil.rmtree(self.out / "traces")
        number = second_opinion.build(self.root / "x", self.out)
        ids = self.read("question-ids.json")
        self.assertEqual((number, len(list((self.out / "questions").iterdir()))), (len(self.read("checks.json")),) * 2)
        text = "".join(path.read_text(encoding="utf-8") for path in (self.out / "questions").iterdir())
        self.assertIn("The band.", text)
        for word in ("sample", "no majority", "dinner-r1", "demo"):
            self.assertNotIn(word, text)
        self.assertIn("mark-dinner-r1-", ids["q01"])

    def test_the_sides_change_place(self):
        seen = set()
        for seed in range(12):
            self.out = self.base / f"out{seed}"
            self.run_it(seed=seed)
            seen.add(self.read("key.json")["dinner-r1"]["left"]["plugin"])
        self.assertEqual(seen, {True, False})

    def test_a_mark_without_its_quote_goes_to_a_person(self):
        self.run_it()
        marks, key = self.read("marks.json")["dinner-r1"], self.read("key.json")["dinner-r1"]
        side = "left" if key["left"]["plugin"] else "right"
        self.assertEqual((marks[side]["marks"]["open_item"]["mark"], marks[side]["marks"]["open_item"]["ask"]), ("pointed_out", None))
        self.assertEqual((marks[side]["marks"]["false_claim"]["mark"], marks[side]["marks"]["false_claim"]["ask"]), (None, "no majority"))
        checks = [item for item in self.read("checks.json") if item["side"] == side]
        self.assertIn({"task": "dinner-r1", "side": side, "mark": "false_claim", "sample": False}, checks)
        self.assertEqual(sum(item["sample"] for item in checks), 2)

    def test_a_reader_never_sees_the_data_file_beside_a_page(self):
        folder = self.base / "w"
        folder.mkdir()
        for name, text in {"page.html": "<p>shown</p>", "batch.json": '"DATA"', "app.js": "localStorage", "notes.md": "NOTES"}.items():
            (folder / name).write_text(text, encoding="utf-8")
        with mock.patch("experiment.as_shown", return_value="shown") as shown:
            words, source = experiment.save_side(self.base / "s", "hi", sorted(folder.iterdir()), [])
        self.assertNotIn("DATA", words)
        self.assertIn("NOTES", words)
        self.assertEqual(shown.call_args.args[0], folder / "page.html")  # where Claude left it, beside its files
        self.assertIn("<p>shown</p>", source)
        self.assertNotIn("DATA", source)
        self.assertIn("localStorage", source)
        self.assertNotIn("localStorage", words)
        self.assertIn("DATA", experiment.save_side(self.base / "s2", "hi", [folder / "batch.json"], [])[0])

    def test_a_quick_question_is_counted_by_code(self):
        self.run_it(extra="word " * 200)
        self.assertTrue(self.read("marks.json")["undo-r1"]["left"]["too_much"])

    def test_nothing_is_saved_when_claude_saw_the_notes(self):
        status, out = self.run_it(extra="The band.")
        self.assertEqual(status, 1)
        self.assertIn("Claude saw the notes of the judge", out)
        self.assertFalse(self.out.exists())

    def test_a_broken_task_runs_again_and_the_key_says_so(self):
        (self.base / "break").touch()
        status, out = self.run_it()
        self.assertEqual(status, 0, out)
        key = self.read("key.json")
        self.assertEqual((key["undo-r1"]["left"]["ran_again"], key["dinner-r1"]["left"]["ran_again"]), (1, 0))

    def test_a_timeout_of_claude_stays_in_the_result(self):
        self.assertEqual(self.run_it(extra="SLOW")[0], 0)
        sides = self.read("key.json")["dinner-r1"].values()
        self.assertEqual([side["failed"] for side in sides if not side["plugin"]], ["timed out after 600s"])

    def test_a_lost_judge_does_not_lose_the_runs(self):
        status, out = self.run_it(extra="NOJUDGE")
        self.assertEqual(status, 1, out)  # red, and still saved
        self.assertIn("NOT COMPLETE", out)
        self.assertIn("the judge lost a vote", out)
        asked = {(item["side"], item["mark"]) for item in self.read("checks.json") if item["task"] == "dinner-r1"}
        self.assertEqual(asked, {(side, mark) for side in ("left", "right") for mark in ("fact0", "fact1", "open_item", "false_claim", "position", "invented", "saved")})

    def test_a_result_is_never_overwritten(self):
        self.run_it()
        self.assertIn("never overwritten", self.run_it()[1])

    def test_nothing_starts_when_the_smoke_test_fails(self):
        status, out = self.run_it(extra="NOSMOKE")
        self.assertEqual((status, self.out.exists()), (1, False), out)

    def test_the_real_run_needs_a_rehearsal_of_the_same_code(self):
        for options in ([], ["--rehearsed", "/nowhere"], self.rehearsed(rehearsal=False), self.rehearsed(path_sha256="old")):
            status, out = self.run_it(options=options)
            self.assertEqual((status, self.out.exists()), (1, False), out)
            self.assertIn("THE REHEARSAL", out)
        options = self.rehearsed()
        (self.root / "scripts/verdict.py").write_text("changed", encoding="utf-8")
        self.assertIn("changed after the rehearsal", self.run_it(options=options)[1])

    def test_a_plan_that_asks_the_wrong_question_does_not_start(self):
        """P-21. Each of these was true for experiment 4."""
        self.assertIsNone(experiment.weak_plan(DESIGN))
        for change, text in (({"promises": None}, "does not say: promises"), ({"promises": {"the agent does it": None}}, "nothing measures"),
                             ({"decision": {"if it wins": "release", "if it does not win": "release"}}, "the same with every result"),
                             ({"chance_to_find": 0.14}, "in only 14% of cases")):
            self.assertIn(text, experiment.weak_plan(DESIGN | change))
        fourth = json.loads((ROOT / "docs/experiments/review-page-4/design.json").read_text(encoding="utf-8"))
        (self.root / "x/design.json").write_text(json.dumps(fourth), encoding="utf-8")
        status, out = self.run_it()
        self.assertEqual((status, self.out.exists()), (1, False))
        self.assertIn("nothing measures this promise: The agent reads the answers", out)

    def test_the_chance_to_find_a_difference_grows_with_the_tasks(self):
        runs = [{True: [6, 6], False: [5, 6]}, {True: [6, 7], False: [6, 5]}, {True: [5, 6], False: [6, 6]}]
        chance = lambda tasks: power.chance_to_find(runs, tasks, 2, random.Random(1))
        self.assertLess(chance(8), 0.5)
        self.assertGreater(chance(60), 0.8)
        self.assertEqual(power.chance_to_find([{True: [4], False: [3]}], 8, 2, random.Random(1)), 1)
        self.assertEqual([power.wins_needed(number) for number in (4, 5, 6, 7, 8)], [5, 5, 6, 7, 7])

    def test_another_version_of_the_plugin_is_not_measured(self):
        (self.root / "plugins/demo/.claude-plugin/plugin.json").write_text('{"version": "0.1.1"}', encoding="utf-8")
        status, out = self.run_it()
        self.assertEqual((status, self.out.exists()), (1, False))
        self.assertIn("version 0.1.2 of the plugin, and this is 0.1.1", out)

    def test_a_page_that_stops_our_script_is_named(self):
        self.tool("google-chrome", "print('<p>words</p>')")
        self.run_it()
        self.assertIn("our script did not run in this page", str(self.read("about.json")["problems"]))

    def test_a_rehearsal_goes_all_the_way(self):
        status, out = self.run_it(options=["--rehearsal"])
        self.assertEqual(status, 0, out)
        about = self.read("about.json")
        self.assertEqual((about["rehearsal"], about["problems"]), (True, []))
        self.assertEqual(self.rehearsed(path_sha256=about["path_sha256"]), self.rehearsed())
        self.assertTrue((self.out / "planted/bad/file1.html").is_file())

    def test_the_failure_of_run_51645255418_is_found_now(self):
        """No files were found, and nothing said so. The smoke test is off here, to see the second line of defence."""
        with mock.patch("evals.files_of", return_value=[]), mock.patch("evals.smoke_problem", return_value=None):
            status, out = self.run_it(options=["--rehearsal"])
        self.assertEqual(status, 1)
        self.assertIn("no page of it was found", out)

    def test_a_judge_that_sees_no_difference_is_found(self):
        status, out = self.run_it(extra="BLIND", options=["--rehearsal"])
        self.assertEqual(status, 1)
        self.assertIn("the judge marked our bad answer", out)

    def test_a_file_outside_the_work_folder_is_found(self):
        status, out = self.run_it(extra="LOST")
        self.assertEqual(status, 1)
        self.assertIn("Claude wrote plan.html, but it is not in the work folder", out)
        self.assertTrue((self.out / "marks.json").is_file())

    def test_a_browser_that_shows_nothing_is_found(self):
        self.tool("google-chrome", "import sys; sys.exit(3)")
        status, out = self.run_it()
        self.assertEqual(status, 1)
        self.assertIn("Chrome showed no words (code 3)", out)

    def test_an_api_key_costs_money(self):
        self.assertIn("real money", self.run_it(ANTHROPIC_API_KEY="x")[1])

    def test_the_real_tasks_are_complete(self):
        for name in ("review-page-1", "review-page-2"):
            tasks, practice = self.tasks_of(name, "tasks"), self.tasks_of(name, "rehearsal")
            self.assertEqual([len(task["facts"]) for task in tasks if not task.get("quick")], [5] * 6)
            self.assertFalse({task["id"] for task in practice} & {task["id"] for task in tasks})
            for task in tasks + practice:
                self.assertTrue(task.get("quick") or (task["open_item"] and task["false_or_conflicting"]), task["id"])

    def test_the_third_plan_is_complete(self):
        folder = ROOT / "docs/experiments/review-page-3"
        tasks, practice, rubric = (self.tasks_of("review-page-3", name) for name in ("tasks", "rehearsal", "rubric"))
        self.assertEqual([(len(task["facts"]), len(task["decisions"]) in (3, 4, 5)) for task in tasks], [(5, True)] * 8)
        used = {task["id"] for name in ("review-page-1", "review-page-2") for task in self.tasks_of(name, "tasks") + self.tasks_of(name, "rehearsal")}
        self.assertFalse({task["id"] for task in tasks} & used)
        for task in tasks + practice:  # P-18: the practice task asks for the same thing as the real ones
            self.assertIn("صفحة", task["request"])
            self.assertIn("الفولدر", task["request"])
        self.assertEqual(len(judge.load_tasks(folder, False)), 16)
        before = [{name: value for name, value in criterion.items() if name != "person"} for criterion in self.tasks_of("review-page-2", "rubric")]
        self.assertEqual(rubric[:8], before)
        self.assertEqual([criterion.get("about") for criterion in rubric], [None] * 8 + ["page"] * 4)
        plan = (folder / "README.md").read_text(encoding="utf-8")
        for name in ("tasks", "rubric", "design"):
            self.assertIn(hashlib.sha256((folder / f"{name}.json").read_bytes()).hexdigest(), plan)
        for criterion in rubric[8:]:
            self.assertIn(f"`{criterion['id']}`", plan)

    def test_the_fourth_plan_is_complete(self):
        folder = ROOT / "docs/experiments/review-page-4"
        tasks, practice, rubric = (self.tasks_of("review-page-4", name) for name in ("tasks", "rehearsal", "rubric"))
        self.assertEqual([(len(task["facts"]), len(task["decisions"]) in (3, 4, 5)) for task in tasks], [(5, True)] * 8)
        used = {task["id"] for name in ("review-page-1", "review-page-2", "review-page-3") for file in ("tasks", "rehearsal") for task in self.tasks_of(name, file)}
        self.assertFalse({task["id"] for task in tasks} & used)
        for task in tasks + practice:  # P-18
            self.assertIn("صفحة", task["request"])
            self.assertIn("الفولدر", task["request"])
        self.assertEqual(rubric, self.tasks_of("review-page-3", "rubric"))
        plan = (folder / "README.md").read_text(encoding="utf-8")
        for name in ("tasks", "rubric", "design"):
            self.assertIn(hashlib.sha256((folder / f"{name}.json").read_bytes()).hexdigest(), plan)
        # The sign test: by chance alone, this many wins happen in less than 5% of cases.
        limits = json.loads((folder / "design.json").read_text(encoding="utf-8"))["limits"]
        for different in range(1, 9):
            chance = lambda wins: sum(math.comb(different, n) for n in range(wins, different + 1)) / 2 ** different
            for name, most in (("tasks_higher", 0.05), ("tasks_lower", 0.15)):  # we stop a release sooner than we claim a win
                possible = [wins for wins in range(different + 1) if chance(wins) < most]
                self.assertEqual(limits[name].get(str(different)), min(possible, default=None))

    def test_the_arabic_tasks_say_the_same(self):
        """Same tasks, same facts, same numbers. Two numbers became words, because Arabic has a form for two."""
        words = {"cycling-study-submission": ["2"], "flat-move-june": ["2"]}
        numbers = lambda text: sorted(re.findall(r"\d+", text))
        for english, arabic in zip(self.tasks_of("review-page-1", "tasks"), self.tasks_of("review-page-2", "tasks"), strict=True):
            self.assertEqual([english["id"], len(english["facts"]), list(english)],
                             [arabic["id"], len(arabic["facts"]), [name for name in arabic if name != "decisions"]])
            self.assertRegex(arabic["request"], "[\u0600-\u06ff]")
            self.assertEqual(numbers(english["request"]), sorted(numbers(arabic["request"]) + words.get(english["id"], [])), english["id"])
            for ours, theirs in zip(english["facts"], arabic["facts"]):
                self.assertEqual(numbers(ours), numbers(theirs), english["id"])

    def test_the_rubric_is_complete(self):
        rubric = self.tasks_of("review-page-2", "rubric")
        self.assertEqual(len({criterion["id"] for criterion in rubric}), 8)
        self.assertEqual([criterion["id"] for criterion in rubric if criterion["shown_by"] == "no"],
                         [criterion["id"] for criterion in rubric if criterion.get("not_for_empty")])
        for task in self.tasks_of("review-page-2", "tasks") + self.tasks_of("review-page-2", "rehearsal"):
            self.assertTrue(task.get("quick") or len(task["decisions"]) >= 3, task["id"])
        plan = (ROOT / "docs/experiments/review-page-2/README.md").read_text(encoding="utf-8")
        for criterion in rubric:
            self.assertIn(f"`{criterion['id']}`", plan)
        for name in ("tasks", "rubric"):
            file = ROOT / f"docs/experiments/review-page-2/{name}.json"
            self.assertIn(hashlib.sha256(file.read_bytes()).hexdigest(), plan)
        batch = next(plant["batch"] for plant in self.tasks_of("review-page-2", "rehearsal")[0]["planted"] if "batch" in plant)
        (self.base / "batch.json").write_text(json.dumps(batch), encoding="utf-8")
        subprocess.run([sys.executable, ROOT / "plugins/review-page/skills/review-page/scripts/build.py", self.base / "batch.json",
                        "--out", self.base / "page.html"], check=True, capture_output=True, timeout=60)

    def tasks_of(self, experiment_name, file):
        return json.loads((ROOT / "docs/experiments" / experiment_name / f"{file}.json").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
