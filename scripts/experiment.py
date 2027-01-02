#!/usr/bin/env python3
"""Run an experiment: the same tasks with a plugin and without it, and hide which side is which.

    python3 scripts/experiment.py docs/experiments/review-page-4 review-page OUT_FOLDER --rehearsal
    python3 scripts/experiment.py docs/experiments/review-page-4 review-page OUT_FOLDER --rehearsed verdict.json

A rehearsal takes the practice tasks of rehearsal.json through the same steps, up to the verdict. The real run starts
only with the verdict of a rehearsal of the same code. Something that is missing is a problem, never an empty result:
everything is saved, but the run ends red. After this script come scripts/second_opinion.py and scripts/verdict.py.

It uses the limit of your Claude plan. GitHub starts it: Actions > Experiment. The plan is in the README of the
experiment. OUT_FOLDER gets a folder for each task with the sides `left` and `right`, `marks.json` from the judge,
`checks.json` with the marks that the second opinion must give, `key.json`, which says which side had the plugin, and `traces`, with every step of every run. Read these two last.
"""

import hashlib
import json
import os
import random
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
from pathlib import Path

import evals
import judge

ROOT = Path(__file__).resolve().parent.parent
TEXT_FILES = {".html", ".htm", ".js", ".md", ".txt", ".csv", ".json"}
# This runs in the page before Chrome saves it. Chrome does not write what code put in a text field, so this does.
# Text that is not on the screen stays, because it can be the next step of the page, but it gets a mark: judge.HIDDEN
# says what the mark means. A closed <details> and the choices of a list are one click away, so they get none.
SHOW = """<script>setTimeout(() => {
  document.querySelectorAll('textarea').forEach(field => { field.textContent = field.value; });
  document.querySelectorAll('details').forEach(part => { part.removeAttribute('name'); part.open = true; });
  const off = new Set([...document.body.querySelectorAll('*')].filter(part => part.textContent.trim()
    && !part.closest('script, style, template, noscript, select, datalist, svg') && getComputedStyle(part).display !== 'contents'
    && !part.checkVisibility({visibilityProperty: true})));
  [...off].filter(part => !off.has(part.parentElement)).forEach(part => {
    if (part.tagName === 'TEXTAREA') part.textContent = 'OPEN' + part.textContent + 'CLOSE';
    else { part.prepend('OPEN'); part.append('CLOSE'); }
  });
  document.documentElement.dataset.shown = 'yes';
}, 3000)</script>""".replace("OPEN", judge.HIDDEN_MARKS[0]).replace("CLOSE", judge.HIDDEN_MARKS[1])
AT_THE_SAME_TIME = 4  # runs of Claude: 16 runs of 10 minutes then fit in the limit of one round
TRIES = 3  # the plan: a broken task runs again at most twice
# These are failures of Claude, not of the network or the computer. They stay in the result.
OWN_FAILURE = re.compile(r": (timed out after|.*(max.?turns|maximum number of turns))", re.I)
JUDGES = 4  # at the same time
LONGEST_SOURCE = 120_000  # characters
NOT_WORDS = ("script", "style", "template", "noscript")
CHANCE = 0.8  # our choice of the lowest power for a comparison
QUICK_WORDS = 150  # our choice: a longer answer to a quick question is too much

LIMITS = """---
max_turns: 30
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill, Write, Bash]
---

"""

class Text(HTMLParser):
    """The words of a page, without its code."""

    def __init__(self):
        super().__init__()
        self.words, self.hidden = [], 0

    def handle_starttag(self, tag, attributes):
        self.hidden += tag in NOT_WORDS

    def handle_endtag(self, tag):
        self.hidden -= tag in NOT_WORDS and self.hidden > 0

    def handle_data(self, data):
        if not self.hidden and data.strip():
            self.words.append(data.strip())


class Stopped(Exception):
    """Who has the problem, what to do, and the details: the arguments of evals.stop."""


def words_of(source):
    reader = Text()
    reader.feed(source)
    return "\n".join(reader.words)


def browser_path():
    for name in ("google-chrome", "chromium", "chromium-browser"):
        if shutil.which(name):
            return shutil.which(name)
    raise RuntimeError("there is no Chrome or Chromium to open the pages")


def as_shown(page, problems, label):
    """The page after its own code ran, because many pages build their text with code. It opens where Claude left it,
    so that the files beside it are found."""
    copy = page.with_name("as-shown-" + page.name)
    copy.write_text(page.read_text(encoding="utf-8", errors="replace") + SHOW, encoding="utf-8")
    done = subprocess.run([browser_path(), "--headless", "--window-size=1280,900", "--no-sandbox", "--disable-gpu", "--virtual-time-budget=5000",
                           "--dump-dom", copy.resolve().as_uri()], capture_output=True, text=True, timeout=60)
    copy.unlink()
    if 'data-shown="yes"' not in done.stdout[:2000]:
        problems.append(f"{label}: our script did not run in this page, so text that is not on the screen has no mark")
    if done.returncode or not words_of(done.stdout):
        problems.append(f"{label}: Chrome showed no words "
                        f"(code {done.returncode}), so the judge got the words of the source")
        return words_of(page.read_text(encoding="utf-8", errors="replace"))
    return words_of(done.stdout)


def make_cases(tasks, plugin, folder):
    """A copy of the plugin whose evals are the requests of the experiment, and nothing else."""
    copy = evals.copy_without_evals(plugin, Path(folder) / "plugin")
    for task in tasks:
        case = copy / "evals" / task["id"]
        (case / "graders").mkdir(parents=True)
        (case / "prompt.md").write_text(LIMITS + task["request"] + "\n", encoding="utf-8")
        # The tool needs one grader. This one only says that there was an answer. The real marks come later.
        (case / "graders" / "answered.md").write_text("---\ntype: regex\npattern: '\\S'\n---\n", encoding="utf-8")
    return copy


def path_sha(root, plugin, experiment):
    """One number for everything that the path is made of. A rehearsal counts only for the same number."""
    root, config = Path(root), json.loads((Path(root) / "config" / "plugins.json").read_text(encoding="utf-8"))
    names = [f"scripts/{name}" for name in ("evals.py", "experiment.py", "judge.py", "second_opinion.py", "verdict.py")]
    files = [*sorted(Path(experiment).glob("*.json")), root / ".github/workflows/experiment.yml", *(root / name for name in names)]
    files += [path for path in sorted((root / "plugins" / plugin).rglob("*")) if path.is_file() and "__pycache__" not in path.parts]
    total = hashlib.sha256(json.dumps([config["claude_code_version"], config["evals"]], sort_keys=True).encode())
    for path in files:
        total.update(f"{path.relative_to(root)}\0".encode() + hashlib.sha256(path.read_bytes()).digest())
    return total.hexdigest()


def weak_plan(design):
    """Why a plan may not start at all, or None. P-21: four plans in a row asked the wrong question, and no check noticed."""
    missing = [name for name in ("promises", "decision", "main_measure", "chance_to_find") if not design.get(name)]
    if missing:
        return f"design.json does not say: {', '.join(missing)}"
    unmeasured = [promise for promise, measure in design["promises"].items() if not measure]
    if unmeasured:
        return f"nothing measures this promise: {'; '.join(unmeasured)}"
    if design["decision"].get("if it wins") == design["decision"].get("if it does not win"):
        return "the decision is the same with every result"
    if design["chance_to_find"] < CHANCE:
        return f"it finds a real difference in only {design['chance_to_find']:.0%} of cases, and we ask for {CHANCE:.0%}"
    return None


def not_rehearsed(file, sha):
    """Why the real run may not start, or None."""
    try:
        verdict = json.loads(Path(file).read_text(encoding="utf-8")) if file else {}
    except (OSError, ValueError):
        verdict = {}
    if verdict.get("rehearsal") is not True:
        return "there is no verdict of a rehearsal"
    if verdict.get("path_sha256") != sha:
        return "the scripts, the plugin or the settings changed after the rehearsal"
    return None


def answer_of(run, plugin):
    """The last message, the files that Claude left in its work folder, if the plugin started, and what we lost."""
    last, used, wrote = "", False, {}
    for line in evals.trace_of(run).splitlines():
        try:
            step = json.loads(line)
        except ValueError:
            continue
        if step.get("type") == "result":
            last = step.get("result") or ""
        content = (step.get("message") or {}).get("content") if isinstance(step.get("message"), dict) else None
        for part in content if isinstance(content, list) else []:
            used = used or (part.get("type") == "tool_use" and part.get("name") == "Skill"
                            and str((part.get("input") or {}).get("skill")).startswith(f"{plugin}:"))
            if part.get("type") == "tool_use" and part.get("name") == "Write":
                wrote[part.get("id")] = Path((part.get("input") or {}).get("file_path") or "").name
            if part.get("type") == "tool_result" and part.get("is_error"):
                wrote.pop(part.get("tool_use_id"), None)
    found = evals.files_of(run)
    files = [path for path in found if path.suffix.lower() in TEXT_FILES and path.stat().st_size < 1_000_000]
    lost = [f"Claude wrote {name}, but it is not in the work folder" for name in sorted(set(wrote.values()) - {path.name for path in found})]
    lost += [f"{path.name} is too large, so nobody sees it" for path in found
             if path.suffix.lower() in TEXT_FILES and path not in files]
    return last, files, used, lost


def broken_tasks(result, tasks):
    """The tasks that must run again, with the reason. Decided without reading an answer."""
    broken = {}
    for problem in evals.broken_runs(result):
        if not OWN_FAILURE.search(problem):
            broken.setdefault(problem.split(":")[0], problem)
    arms = {case["name"]: case["arms"] for case in result["cases"]}
    for task in tasks:
        runs = [run for side in ("with", "without") for run in arms.get(task["id"], {}).get(side, [])]
        if len(runs) != 2 or not all(evals.trace_of(run) for run in runs):
            broken.setdefault(task["id"], f"{task['id']}: a side did not run, or left no trace")
    return broken


def saw_the_notes(result, tasks):
    """The notes of the judge must never reach Claude. We look for their text: a page may have its own "open_item"."""
    notes = [task[name] for task in tasks for name in ("open_item", "false_or_conflicting") if name in task]
    notes += [json.dumps(note)[1:-1] for note in notes]
    return any(note in evals.trace_of(run) for case in result["cases"] for runs in case["arms"].values() for run in runs for note in notes)


def run_tasks(tasks, plugin, config, folder, start=0):
    """Run both sides of every task. A task that broke runs again, both sides, at most twice."""
    arms, again, left = {}, {}, list(tasks)
    for number in range(1, TRIES + 1):
        place = Path(folder) / str(start + number)  # one character: evals.LONGEST_FOLDER
        place.mkdir()
        try:
            done, file = evals.run_tool(make_cases(left, plugin, place), config | {"concurrency": AT_THE_SAME_TIME}, 1, place)
        except subprocess.TimeoutExpired as error:
            raise Stopped("THE TIME LIMIT: a round took too long", "Look at the runs that were slow, then start again.") from error
        if not file.is_file():
            text = (done.stdout + done.stderr)[-1500:]
            raise Stopped(*evals.cause_of(text), text)
        result = json.loads(file.read_text(encoding="utf-8"))
        if result.get("partial"):
            raise Stopped("YOUR LIMIT: the runs stopped before the end", "Start again when the limit is back.")
        if saw_the_notes(result, tasks):
            raise Stopped("THE EXPERIMENT: Claude saw the notes of the judge", "Do not use this result. Find out how they got there.")
        broken = broken_tasks(result, left)
        arms.update({case["name"]: case["arms"] for case in result["cases"] if case["name"] not in broken})
        if not broken:
            return arms, again, result
        text = "\n".join(broken.values())
        print(f"Broken, both sides run again:\n{text}", flush=True)
        again.update({name: number for name in broken})
        if len(broken) == len(tasks):
            break  # the same cause for all of them: running again only uses the limit
        left = [task for task in left if task["id"] in broken]
    raise Stopped(*evals.cause_of(text), text[:1500])


def save_side(target, last, files, problems):
    """Write one side, and return its words as a person sees them, and the source of its pages."""
    target.mkdir(parents=True)
    # The path of a work folder is different on each side, and tells nothing to a reader.
    message = re.sub(r"/\S*/claude-eval-\w+/home/cwd", "~/work", evals.without_keys(last))
    (target / "message.md").write_text(message + "\n", encoding="utf-8")
    # A page often comes with the data file that it was made from. A reader sees the page.
    pages = any(path.suffix.lower() in (".html", ".htm") for path in files)
    source = []
    parts = ["# The last message", message or "(there is no last message)"]
    for number, path in enumerate(files, 1):
        copy = target / f"file{number}{path.suffix.lower()}"
        copy.write_text(evals.without_keys(path.read_text(encoding="utf-8", errors="replace")), encoding="utf-8")
        if pages and copy.suffix == ".js":
            source += [f"# Source of {path.name}", copy.read_text(encoding="utf-8")[:LONGEST_SOURCE]]
        if pages and copy.suffix in (".json", ".js"):
            continue
        words = as_shown(path, problems, f"{target.parent.name}, {target.name}, {copy.name}") if copy.suffix in (".html", ".htm") else copy.read_text(encoding="utf-8")
        if copy.suffix in (".html", ".htm"):
            code = copy.read_text(encoding="utf-8")
            source += [f"# Source of {copy.name}", code[:LONGEST_SOURCE]]
            if len(code) > LONGEST_SOURCE:
                problems.append(f"{target.parent.name}, {target.name}, {copy.name}: the judge saw only the first {LONGEST_SOURCE} characters of the source")
        if len(words) > 40_000:
            problems.append(f"{target.parent.name}, {target.name}, {copy.name}: the judge saw only the first 40,000 characters")
        parts += [f"# File {number}: {copy.name}", words[:40_000]]
    texts = "\n\n".join(parts), "\n\n".join(source)
    for name, text in zip(("words.txt", "source.txt"), texts):  # what the judge saw, for the second opinion
        (target / name).write_text(text + "\n", encoding="utf-8")
    return texts


def check_the_judge(task, rubric, out, model, folder, problems, plugin):
    """Answers that we wrote go the same way as the answers of Claude: file, Chrome, judge. We know their marks.
    If the judge does not see the difference, its marks for Claude mean nothing. One text comes twice, as a message and as
    a page of the plugin: the form alone must not change its marks."""
    rubric_marks = {}
    for plant in task["planted"]:
        page = Path(folder) / f"{plant['name']}.html"
        if "batch" in plant:
            batch = page.with_suffix(".json")
            batch.write_text(json.dumps(plant["batch"], ensure_ascii=False), encoding="utf-8")
            build = plugin / "skills" / plugin.name / "scripts" / "build.py"
            subprocess.run([sys.executable, build, batch, "--out", page], check=True, capture_output=True, timeout=60)
        elif "page" in plant:
            page.write_text(plant["page"], encoding="utf-8")
        text, source = save_side(out / "planted" / plant["name"], plant.get("message", "الصفحة جاهزة."), [page] if page.exists() else [], problems)
        marks, lost = judge.grade(task, text, source, rubric, model, folder, 3 if "like" in plant or "message" in plant else 1)
        write(out / "planted" / plant["name"] / "marks.json", marks)
        problems += [f"the judge lost a vote for our {plant['name']} answer: {what}" for what in lost]
        # A possible harm goes to the second opinion, but its votes already say what the judge saw.
        seen = {name: marks[name]["mark"] for name in plant["expect"]}
        if seen != plant["expect"]:
            problems.append(f"the judge marked our {plant['name']} answer {seen}, not {plant['expect']}")
        rubric_marks[plant["name"]] = {item["id"]: marks[item["id"]]["mark"] for item in rubric if item.get("about") != "page"}
        if "like" in plant:
            other = rubric_marks[plant["like"]]
            different = [name for name, mark in rubric_marks[plant["name"]].items() if mark != other[name]]
            if len(different) > 1:  # our choice: one of 8 can be chance
                problems.append(f"the same text got other marks as a page than as a message: {', '.join(different)}")


def write(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main(arguments, root=ROOT, choose=random.SystemRandom()):
    rehearsal = arguments[3:] == ["--rehearsal"]
    if len(arguments) < 3 or not (rehearsal or len(arguments) == 3 or (len(arguments) == 5 and arguments[3] == "--rehearsed")):
        print(__doc__)
        return 2
    folder_of_plan = Path(root) / arguments[0]
    source = folder_of_plan / ("rehearsal.json" if rehearsal else "tasks.json")
    plugin, out = Path(root) / "plugins" / arguments[1], Path(arguments[2])
    sha, problems = path_sha(root, plugin.name, folder_of_plan), []
    design = json.loads((folder_of_plan / "design.json").read_text(encoding="utf-8"))
    reason = weak_plan(design)
    if reason:
        return evals.stop(f"THE PLAN: {reason}", "Read docs/experiments/README.md, and repair the plan before you run anything.")
    planned = design.get("version")
    found = json.loads((plugin / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["version"]
    if planned != found:
        return evals.stop(f"THE PLAN: it is about version {planned} of the plugin, and this is {found}", "Merge the right version, or write a new plan.")
    reason = None if rehearsal else not_rehearsed(arguments[4] if len(arguments) == 5 else None, sha)
    if reason:
        return evals.stop(f"THE REHEARSAL: {reason}", "Start a rehearsal first, and take it all the way to its verdict.")
    if os.environ.get("ANTHROPIC_API_KEY"):
        return evals.stop("YOUR ACCOUNT: ANTHROPIC_API_KEY is set, so the runs would cost real money", "Remove it, then start again.")
    if out.exists() and any(out.iterdir()):
        return evals.stop("YOU: the output folder is not empty", "Choose a new folder. A result is never overwritten.")
    config = json.loads((Path(root) / "config" / "plugins.json").read_text(encoding="utf-8"))["evals"]
    tasks, rubric = judge.load_tasks(folder_of_plan, rehearsal), json.loads((folder_of_plan / "rubric.json").read_text(encoding="utf-8"))
    print(f"{len(tasks)} runs of a task, once with {plugin.name} and once without it. This can take many minutes.", flush=True)
    browser_path()  # stop now, not after the runs
    problem = evals.smoke_problem(plugin, config)
    if problem:
        return evals.stop(*problem)
    key, marks, texts, cost = {}, {}, {}, 0
    with evals.work_folder() as folder:
        for number in sorted({task["repeat"] for task in tasks}):  # each round has its own limits, and is saved before the next one
            round_tasks = [task for task in tasks if task["repeat"] == number]
            try:
                cases, again, result = run_tasks(round_tasks, plugin, config, folder, (number - 1) * TRIES)
            except Stopped as problem:
                if key:
                    print(f"The rounds before number {number} are saved, but there are no marks.")
                return evals.stop(*problem.args)
            cost += result.get("costUsd", 0)
            # First what cannot be made again: every step of every run. The names say which side had the plugin.
            (out / "traces").mkdir(parents=True, exist_ok=True)
            for name, arms in cases.items():
                for arm, runs in arms.items():
                    (out / "traces" / f"{name}-{arm}.jsonl").write_text(evals.without_keys(evals.trace_of(runs[0])), encoding="utf-8")
            for task in round_tasks:
                arms = ["with", "without"]
                choose.shuffle(arms)
                key[task["id"]] = {}
                for side, arm in zip(("left", "right"), arms):
                    run = cases[task["id"]][arm][0]
                    last, files, used, lost = answer_of(run, plugin.name)
                    problems += [f"{task['id']}, {side}: {what}" for what in lost]
                    texts[task["id"], side] = *save_side(out / task["id"] / side, last, files, problems), len(files), len(last.split())
                    if rehearsal and arm == "with" and not task.get("quick") and not (used and any(path.suffix == ".html" for path in files)):
                        problems.append(f"{task['id']}: the plugin did not start, or no page of it was found")
                    key[task["id"]][side] = {"plugin": arm == "with", "skill_used": used, "names_the_plugin": plugin.name in last,
                                             "failed": run.get("error"), "ran_again": again.get(task["id"], 0)}
            write(out / "key.json", key)
        grade = lambda place: judge.grade(place[0], *texts[place[0]["id"], place[1]][:2], rubric, config["judge_model"], folder)
        places = [(task, side) for task in tasks for side in ("left", "right")]
        with ThreadPoolExecutor(JUDGES) as pool:
            for (task, side), (found, lost) in zip(places, pool.map(grade, places)):
                _, _, files, words = texts[task["id"], side]
                problems += [f"{task['id']}, {side}: the judge lost a vote: {what}" for what in lost]
                marks.setdefault(task["id"], {})[side] = {"marks": found, "files": files, "words": words, "not_on_the_screen": texts[task["id"], side][0].count(judge.HIDDEN_MARKS[0].strip()),
                                                          "too_much": bool(files) or words > QUICK_WORDS}
                print(f"{task['id']}, {side}: marked", flush=True)
        for task in tasks:
            if rehearsal and task.get("planted"):
                check_the_judge(task, rubric, out, config["judge_model"], folder, problems, plugin)
    about = {"plugin": plugin.name, "version": result["suite"]["plugins"][0]["version"], "model": config["model"],
             "judge_model": config["judge_model"], "claude_code_version": result["claudeVersion"],
             "commit": os.environ.get("GITHUB_SHA"), "run": evals.run_url(), "date": result["startedAt"][:10],
             "rehearsal": rehearsal, "path_sha256": sha, "problems": problems,
             "tasks_sha256": hashlib.sha256(source.read_bytes()).hexdigest(), "cost_usd": round(cost, 2)}
    write(out / "about.json", about)
    write(out / "marks.json", marks)
    write(out / "checks.json", judge.to_check(tasks, marks, rubric, choose))
    if problems:
        print("\nNOT COMPLETE. Everything is saved, but something is missing:\n" + "\n".join(f"- {problem}" for problem in problems))
        return 1
    print(f"\nDone. {out} has both sides of each task, the marks and the key. The second opinion marks what is in checks.json, then the key is opened.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except (RuntimeError, ValueError, subprocess.TimeoutExpired) as error:
        sys.exit(evals.stop("THE EXPERIMENT: a step broke", "Read the text below, then start again.", str(error)[:1500]))
