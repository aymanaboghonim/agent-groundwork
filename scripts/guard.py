#!/usr/bin/env python3
"""Stop a dangerous command before it runs, and say why in plain words.

Claude Code runs this before each command, each file change and each tool of an MCP server (see .claude/settings.json).
The list of dangers is in config/danger.json. It reads the text of a command, so it stops
mistakes, not a person who wants to get around it. The rules on GitHub are the real wall.
"""

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def explain(risk, undo):
    return f"DANGER: {risk} Way back: {undo}"


def decide(event, danger, root=ROOT):
    """Return (deny or ask, the reason), or None when there is no danger."""
    given = event.get("tool_input") or {}
    if event.get("tool_name") == "Bash":
        command = re.sub(r"\\\n", " ", given.get("command", ""))
        found = [rule for rule in danger["commands"]
                 if any(re.search(pattern, text) for pattern in rule["match"]
                        for text in ([command] if rule.get("whole") else command.splitlines()))]
        for rule in sorted(found, key=lambda rule: rule["do"] != "deny"):
            return rule["do"], explain(rule["risk"], rule["undo"])
        return None
    if str(event.get("tool_name")).startswith("mcp__"):
        call = f"{event['tool_name']} {json.dumps(given)}"
        rule = next((rule for rule in danger["tools"] if any(re.search(pattern, call) for pattern in rule["match"])), None)
        return rule and (rule["do"], explain(rule["risk"], rule["undo"]))
    path = given.get("file_path") or given.get("notebook_path")
    if path:
        full = Path(event.get("cwd") or root, path).resolve()
        if any(full == (root / name).resolve() for name in danger["files"]["match"]):
            return "ask", explain(danger["files"]["risk"], danger["files"]["undo"])
    return None


def main():
    try:
        danger = json.loads((ROOT / "config" / "danger.json").read_text(encoding="utf-8"))
        answer = decide(json.load(sys.stdin), danger)
    except Exception as error:  # a broken guard must not let things through in silence
        answer = "ask", f"The guard itself failed ({type(error).__name__}: {error}). Read the command before you agree."
    if answer:
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse", "permissionDecision": answer[0], "permissionDecisionReason": answer[1]}}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
