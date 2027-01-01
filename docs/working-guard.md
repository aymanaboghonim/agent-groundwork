# The guard: stop a danger while you work

A review is late. A command that deletes a repo or prints a token does its harm the moment it runs. So a guard reads each command that Claude Code wants to run in this repo, and each call to a tool of an MCP server, and stops the dangerous ones first.

| What happens | For what | Example |
| :-- | :-- | :-- |
| It never runs | Harm with no way back | `gh repo delete`, printing a token, `rm -rf ~` |
| It waits for you | Harm that is sometimes wanted | merging, a force push, changing secrets or rulesets, `git reset --hard`, running a script straight from the internet, starting a release or a change of the repo settings, a change to the guard itself |
| Nothing, it is silent | Normal work | `git push`, `make check`, `rm -rf build` |

Before it asks, it tells you the risk and the way back:

> DANGER: Code on main runs with the settings token, and people who install from main get it at once. Way back: A new pull request can take the change back. It cannot take back a token that was stolen.

Editing a workflow does not ask, because the change does nothing until it is merged. If it uses a key or a write permission, the pull request then needs a `Risk:` line. Changing the guard itself does ask, because that works at once. It asks for the edit tools of Claude Code and for the usual commands, such as `sed -i`, `cp`, `>`, `git checkout` and a Python script that writes the file.

## Use it in your repo

1. Copy `scripts/guard.py`, `config/danger.json` and the `hooks` part of `.claude/settings.json`.
2. Change `config/danger.json` to your own dangers. Keep the list short: a guard that asks all the time is a guard that nobody reads.
3. Test it. This changes nothing, and works from the folder of the repo:

```bash
echo '{"tool_name":"Bash","tool_input":{"command":"gh repo delete me/x"}}' | python3 scripts/guard.py
```

You should see `"permissionDecision": "deny"` and the reason.

## What it cannot do

- It reads the text of a command. The same act written in another way can pass. It stops mistakes, not a person who wants to get around it. For example, `git checkout other-branch` can change the guard without naming its files, and a script file can hold any command.
- It knows the merge and workflow tools of the GitHub MCP server by name. Another server can have a tool with another name: add it to `tools` in `config/danger.json`.
- It does not see what you type in your own terminal, and other tools do not run it.
- Claude Code ignores the hooks of a folder until you trust that folder. It asks you the first time you open it.
- So it is one layer. The rules on GitHub are the wall: nobody can push to `main`, and the settings token is never on your computer.

## What was tested, and what was not

The script passes its own tests: 43 dangerous and 30 normal commands (Python 3, Linux, 2026-12-27). CI runs them on every pull request. A live session is a stronger test, because there a person sees what Claude Code really does:

| Rule | Its own tests | A live session of Claude Code |
| :-- | :-- | :-- |
| Printing a token | Yes | **Yes**: refused (2.1.347, 2026-12-24) |
| Losing work, `git reset --hard` | Yes | **Yes**: asked, with the risk on the screen (2.1.347, 2026-12-24) |
| A command that changes the guard, `git checkout HEAD -- scripts/guard.py` | Yes | **Yes**: asked, with the risk on the screen, and did not run after "No" (2.1.358, 2027-01-01) |
| An edit tool that changes the guard | Yes | Not yet |
| A merge with `gh` or GraphQL | Yes | Not yet |
| A merge or a release with an MCP tool | Yes | Not yet |
| A release, or a change of the repo settings | Yes | Not yet |
| Deleting a repo or the home folder, a force push, a script from the internet | Yes | Not yet |

Every live test was on Ubuntu in WSL, by one person. Nobody has tested the guard on macOS or in PowerShell.

## Sources

- [Hooks](https://code.claude.com/docs/en/hooks) and [permissions](https://code.claude.com/docs/en/permissions) in Claude Code. The second one also says that a rule on command text is not a security boundary.
- A short explanation of the risk before a person agrees: [OWASP, Human-Agent Trust Exploitation](https://genai.owasp.org/agentic-applications-2026/asi09-human-agent-trust-exploitation/).
- Which commands are on the list is our own choice.
