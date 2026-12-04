---
name: traceprobe
description: Probe a failing pytest node/file or Python reproducer script to inspect repo-local stack frames, truncated locals, and recent executed line runs.
---

# traceprobe

Runtime-state probe script for the task repo `/workspace` (stdlib only; finds the repo itself, so pass paths exactly as you use them in `run_command`: relative to `/workspace`, or absolute `/workspace/...` / `/tmp/...`). Runs either a failing `pytest` target or a standalone `python` reproducer script and prints the first failure's `/workspace` stack frames, truncated local variable representations (at most 12 locals per frame, 160 chars each), final exception, and (in `python` mode) the last 40 executed line events compressed as `file:first-last` runs.

## When to Use

- Invoke when a `pytest` test or `python` reproducer fails (before or after an edit) to inspect concrete runtime values instead of guessing state from static code reads.
- Pass `args` as either:
  - `["pytest", "<node id or test file path>"]`
  - `["python", "<path to a reproducer .py under /workspace or /tmp>"]`

## Exact Invocation Examples

Call `run_skill_script` in `pytest` mode:

```json
{
  "skill_name": "traceprobe",
  "file_path": "scripts/traceprobe.py",
  "args": ["pytest", "tests/test_example.py::test_failure"]
}
```

Call `run_skill_script` in `python` mode:

```json
{
  "skill_name": "traceprobe",
  "file_path": "scripts/traceprobe.py",
  "args": ["python", "/tmp/repro.py"]
}
```
