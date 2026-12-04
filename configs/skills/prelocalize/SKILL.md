---
name: prelocalize
description: Fast deterministic repository pre-localization for call 1 using 1-3 literal terms or identifiers from the issue.
---

# prelocalize

Fast, deterministic source and test file localization script for `/workspace` (the script always searches `/workspace`, because run_skill_script runs it from a temp copy of the skill). It searches `.py` source files (excluding `tests/` and `docs/`) using `git grep -n -F` with a fallback to Python `os.walk`, ranks source files by distinct matched terms then total hit count, and outputs at most 5 `path:line` candidate snippets, at most 3 matching test files under `tests/`, and a next-step reminder.

## When to Use

- **Call 1 only, once**: Invoke this skill **only once at tool call 1** at the start of the task before any other tool call.
- Pass **1 to 3 of the most specific identifiers or literal strings** extracted from the problem statement (such as a function/class/method name, CLI flag, or exact error message substring).
- Never invoke `prelocalize` again after call 1.

## Exact Invocation Example

Call `run_skill_script` at call 1:

```json
{
  "skill_name": "prelocalize",
  "file_path": "scripts/prelocalize.py",
  "args": ["<most specific identifier>", "<exact error text>"]
}
```
