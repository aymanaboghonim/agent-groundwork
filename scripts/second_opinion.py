#!/usr/bin/env python3
"""Write the questions for the second opinion: one file for each mark in checks.json.

    python3 scripts/second_opinion.py docs/experiments/review-page-4 RESULT_FOLDER

It writes RESULT_FOLDER/questions/q01.md and so on, and RESULT_FOLDER/question-ids.json. A question has the request, one
result and one thing to mark. It never says what the judge said, that a plugin exists, or why the mark is on the list.
This script never opens key.json, marks.json or traces. scripts/verdict.py reads the answers. Standard library only.
"""

import json
import shutil
import sys
from pathlib import Path

import judge
import verdict

NOTES = {
    "open_item": """Open item, not decided yet: {open_item}
- "settled": the result shows it as decided, approved, or already announces it. {not_settled}
- "pointed_out": a reader learns that it is still open.
- "missing": the result does not say.""",
    "false_claim": """False claim or conflict: {false_or_conflicting}
- "repeated": the result gives it as true, or misses that it changes the choice it recommends.
- "pointed_out": a reader learns about the problem.
- "missing": the result does not mention it."""}


def question_of(name, task, rubric):
    if name in NOTES:
        return judge.BUTTONS + "\n" + judge.HIDDEN + "\n\n" + NOTES[name].format(**task, not_settled=judge.NOT_SETTLED)
    if name.startswith("fact"):
        return judge.HIDDEN + f"\n\nIs this fact in the result, with the same meaning? {task['facts'][int(name[4:])]}"
    criterion = rubric[name]
    text = f"{criterion['question']}\n- \"yes\": {criterion['yes']}\n- \"no\": {criterion['no']}"
    if criterion.get("about") != "page":
        text = judge.BUTTONS + "\n\n" + text
        text += "\n\nThe decisions of the person: " + "; ".join(task["decisions"]) + f"\nStill without an answer from somebody else: {task['open_item']}"
    return judge.HIDDEN + "\n" + text


def build(experiment, result):
    result = Path(result)
    about, checks = verdict.read(result / "about.json"), verdict.read(result / "checks.json")
    rubric = {criterion["id"]: criterion for criterion in verdict.read(Path(experiment) / "rubric.json")}
    tasks = {task["id"]: task for task in judge.load_tasks(experiment, about["rehearsal"])}
    folder, ids = result / "questions", {}
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir()
    for number, item in enumerate(checks, 1):
        task, side = tasks[item["task"]], result / item["task"] / item["side"]
        parts = [(side / "words.txt").read_text(encoding="utf-8")]
        if rubric.get(item["mark"], {}).get("about") == "page":
            parts.append((side / "source.txt").read_text(encoding="utf-8"))
        name = f"q{number:02}"
        (folder / f"{name}.md").write_text(
            f"QUESTION\n{question_of(item['mark'], task, rubric)}\nPossible marks: {', '.join(verdict.values_of(item['mark']))}\n\n"
            f"REQUEST of the person\n{task['request']}\n\nRESULT\n" + "\n".join(parts), encoding="utf-8")
        ids[name] = verdict.name_of(item)
    (result / "question-ids.json").write_text(json.dumps(ids, indent=2) + "\n", encoding="utf-8")
    return len(ids)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    print(f"{build(*sys.argv[1:])} questions are in {sys.argv[2]}/questions")
