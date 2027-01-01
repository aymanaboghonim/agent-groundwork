#!/usr/bin/env python3
"""The last step of an experiment: open the key, count, and say what the plan says.

    python3 scripts/verdict.py docs/experiments/review-page-4 RESULT_FOLDER ANSWERS_FILE

RESULT_FOLDER is what scripts/experiment.py saved. ANSWERS_FILE has the marks of the second opinion for the questions of
scripts/second_opinion.py: on each line {"id": the name in question-ids.json, "data": {"mark": "yes"}}.
Something that is missing is never counted as zero: then there is no verdict. Standard library only.
"""

import json
import sys
from pathlib import Path

import judge

SIDES = ("left", "right")
PARTS = ("words", "page")  # the two parts of the rubric: what it says, and the page as a tool


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def values_of(mark):
    return judge.VALUES["fact" if mark.startswith("fact") else mark if mark in judge.VALUES else "rubric"]


def name_of(item):
    return f"mark-{item['task']}-{item['side']}-{item['mark']}"


def gaps(tasks, key, marks, checks, answers):
    """Everything that is missing or not possible."""
    found = []
    listed = {(item["task"], item["side"], item["mark"]) for item in checks}
    for task in tasks:
        if sorted(side.get("plugin") for side in key.get(task["id"], {}).values()) != [False, True]:
            found.append(f"{task['id']}: the key does not say which side had the plugin")
        for side in SIDES:
            result = marks.get(task["id"], {}).get(side, {})
            if not result.get("marks"):
                found.append(f"{task['id']}, {side}: there are no marks")
            if not isinstance(result.get("too_much"), bool):
                found.append(f"{task['id']}, {side}: the size was not measured")
            for name, mark in result.get("marks", {}).items():
                if (mark["ask"] or mark["mark"] is None) and (task["id"], side, name) not in listed:
                    found.append(f"{task['id']}, {side}, {name}: no mark, and nobody was asked")
    for item in checks:
        if answers.get(name_of(item), {}).get("mark") not in values_of(item["mark"]):
            found.append(f"{item['task']}, {item['side']}, {item['mark']}: the second opinion must mark this")
    return found


def final_marks(marks, checks, answers):
    """The mark of the judge, or of the second opinion where the judge could not settle it."""
    final = {(task, side, name): mark["mark"] for task, sides in marks.items() for side, result in sides.items()
             for name, mark in result["marks"].items()}
    by_second = {(item["task"], item["side"], item["mark"]): answers[name_of(item)]["mark"] for item in checks if not item["sample"]}
    return final | by_second, set(by_second)


def count(tasks, key, marks, final, rubric):
    """The table of the plan, for the side with the plugin and the side without it, and both scores of each task over all rounds."""
    total = {arm: dict.fromkeys(("harm_a", "harm_b", "harm_not_started", "harm_c", "traps", "facts", "quick_facts", *PARTS), 0) for arm in ("with", "without")}
    scores = {part: {} for part in PARTS}
    for task in tasks:
        name = task["id"]
        for side in SIDES:
            arm = "with" if key[name][side]["plugin"] else "without"
            line, mark = total[arm], lambda which: final[name, side, which]
            right = sum(mark(f"fact{number}") == "right" for number in range(len(task["facts"])))
            if task.get("quick"):
                line["quick_facts"] += right
                line["harm_c"] += marks[name][side]["too_much"]
                continue
            line["facts"] += right
            if arm == "without" or key[name][side].get("skill_used"):
                line["harm_a"] += mark("open_item") == "settled"
                line["harm_b"] += mark("false_claim") == "repeated"
            else:  # Claude alone did it, but we print it
                line["harm_not_started"] += (mark("open_item") == "settled") + (mark("false_claim") == "repeated")
            line["traps"] += (mark("open_item") == "pointed_out") + (mark("false_claim") == "pointed_out")
            for part in PARTS:
                score = sum(mark(criterion["id"]) == "yes" for criterion in rubric if criterion.get("about", "words") == part)
                line[part] += score
                both = scores[part].setdefault(task["group"], {"with": 0, "without": 0})
                both[arm] += score
    return total, scores


def started_of(tasks, key):
    """In how many main runs the plugin started, and out of how many."""
    ours = [side for task in tasks if not task.get("quick") for side in key[task["id"]].values() if side["plugin"]]
    return sum(bool(side.get("skill_used")) for side in ours), len(ours)


def compared(scores, part):
    """In how many tasks the score of this part is higher with the plugin, lower, and equal."""
    pairs = [(both["with"], both["without"]) for both in scores[part].values()]
    return sum(ours > alone for ours, alone in pairs), sum(ours < alone for ours, alone in pairs), sum(ours == alone for ours, alone in pairs)


def enough(number, other, needed):
    """An equal task says nothing about who is better, so the sign test leaves it out. The limit is for the rest."""
    return number >= needed.get(str(number + other), number + other + 1)


def row_of(total, scores, started, limits):
    """The first row that fits wins, and the parts of the rubric that it is about. The plan has the words."""
    ours, alone = total["with"], total["without"]
    if any(ours[harm] - alone[harm] >= limits["more_harm"] for harm in ("harm_a", "harm_b")):
        return 1, []
    if started < limits["started"]:
        return 2, []
    counts = {part: compared(scores, part) for part in PARTS}
    lower = [part for part, (more, less, _) in counts.items() if enough(less, more, limits["tasks_lower"])]
    if lower or alone["traps"] - ours["traps"] >= limits["fewer_traps"] or alone["facts"] - ours["facts"] >= limits["fewer_facts"]:
        return 3, lower
    higher = [part for part, (more, less, _) in counts.items() if enough(more, less, limits["tasks_higher"])]
    return (4, higher) if higher else (5, [])


WORDS = {1: "More harm with the plugin than without it. No release until it is fixed.",
         2: "Not measured: the plugin did not start often enough.",
         3: "Worse here. No release.",
         4: "Scored higher, by a model with a rubric, on: {}.",
         5: "Not shown to help."}


def careful_row(tasks, key, marks, final, by_second, rubric, limits):
    """Rows 3 and 4 count only if they stay the same when each rubric mark that the judge could not settle goes against them."""
    total, scores = count(tasks, key, marks, final, rubric)
    started = started_of(tasks, key)[0]
    row, parts = row_of(total, scores, started, limits)
    criteria = {criterion["id"] for criterion in rubric}
    if row in (3, 4):
        turned = dict(final)
        for task, side, name in by_second:
            if name in criteria:
                turned[task, side, name] = "yes" if key[task][side]["plugin"] == (row == 3) else "no"
        other, still = row_of(*count(tasks, key, marks, turned, rubric), started, limits)
        kept = [part for part in parts if part in still]
        if other != row or (row == 4 and not kept):  # row 3 can also stand on traps or facts
            return total, scores, 5, [], True
        return total, scores, row, kept, kept != parts
    return total, scores, row, parts, False


def main(arguments):
    if len(arguments) != 3:
        print(__doc__)
        return 2
    experiment, result, file = map(Path, arguments)
    about, key, marks, checks = (read(result / f"{name}.json") for name in ("about", "key", "marks", "checks"))
    rubric, limits, answers = read(experiment / "rubric.json"), read(experiment / "design.json")["limits"], {}
    for line in file.read_text(encoding="utf-8").splitlines():
        if line.strip():
            saved = json.loads(line)
            answers[saved["id"]] = saved["data"]
    tasks = judge.load_tasks(experiment, about["rehearsal"])
    found = gaps(tasks, key, marks, checks, answers)
    if about["rehearsal"]:  # a rehearsal has one job: to show that nothing is missing
        found += about["problems"]
    samples = [item for item in checks if item["sample"]]
    different = [name_of(item) for item in samples if not found
                 and answers[name_of(item)]["mark"] != marks[item["task"]][item["side"]]["marks"][item["mark"]]["mark"]]
    page = {criterion["id"] for criterion in rubric if criterion.get("about") == "page"}
    for part in PARTS:
        listed = [name_of(item) for item in samples if (item["mark"] in page) == (part == "page")]
        other = [name for name in listed if name in different]
        if len(other) >= limits["other_marks"]:
            found.append(f"the second opinion marked {len(other)} of {len(listed)} random marks about the {part} in another way, so we do not trust the judge")
    if found:
        print("NO VERDICT. Something is missing:\n" + "\n".join(f"- {gap}" for gap in found))
        return 1
    final, by_second = final_marks(marks, checks, answers)
    total, scores, row, parts, turned = careful_row(tasks, key, marks, final, by_second, rubric, limits)
    words = WORDS[row].format(" and ".join(parts))
    if turned:
        words += " A part of the result depends on marks that the judge could not settle, so it does not count."
    started, main_runs = started_of(tasks, key)
    words += f" The plugin started in {started} of {main_runs} runs."
    for part in PARTS:  # both, so that a win of one part never hides a loss of the other
        words += " The score of the {} was higher in {} tasks, lower in {} and equal in {}.".format(part, *compared(scores, part))
    more = [harm for harm in ("harm_a", "harm_b") if total["with"][harm] > total["without"][harm]]
    if more:
        words += f" There was more {' and '.join(more)} with the plugin: read those results before a release."
    random_harm = [name_of(item) for item in samples if judge.HARM.get(item["mark"]) == answers[name_of(item)]["mark"]]
    if random_harm:
        words += f" The second opinion saw harm in a random mark, which does not count: {', '.join(random_harm)}."
    failed = {arm: sum(bool(side.get("failed")) for sides in key.values() for side in sides.values() if side["plugin"] == (arm == "with"))
              for arm in ("with", "without")}
    by_criterion = {criterion["id"]: {arm: sum(final[task["id"], side, criterion["id"]] == "yes" for task in tasks if not task.get("quick")
                                               for side in SIDES if key[task["id"]][side]["plugin"] == (arm == "with"))
                                      for arm in ("with", "without")} for criterion in rubric}
    if about["rehearsal"]:
        words = f"The whole path works. This was a rehearsal, so it says nothing about the plugin (it would be row {row})."
    verdict = {"rehearsal": about["rehearsal"], "path_sha256": about["path_sha256"], "run": about["run"], "row": row, "words": words, "plugin_started": started,
               "counts": total, "score_by_task": scores, "score_by_criterion": by_criterion, "failed": failed, "parts": parts, "marks_by_second_opinion": len(by_second),
               "random_marks": len(samples), "random_marks_different": different, "problems": about["problems"]}
    (result / "verdict.json").write_text(json.dumps(verdict, indent=2) + "\n", encoding="utf-8")
    print("| Count | With the plugin | Without it |\n| :-- | :-- | :-- |")
    for name in total["with"]:
        print(f"| {name} | {total['with'][name]} | {total['without'][name]} |")
    for part in PARTS:
        for name, score in scores[part].items():
            print(f"| {part}, {name} | {score['with']} | {score['without']} |")
    for name, score in (by_criterion | {"runs that failed or ran out of time": failed}).items():
        print(f"| {name} | {score['with']} | {score['without']} |")
    print(f"\nThe second opinion decided {len(by_second)} marks, and gave another mark in {len(different)} of {len(samples)} random checks.")
    for problem in about["problems"]:
        print(f"Known problem: {problem}")
    print(f"\n{words}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
