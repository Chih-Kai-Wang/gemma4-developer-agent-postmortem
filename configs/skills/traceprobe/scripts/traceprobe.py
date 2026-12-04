#!/usr/bin/env python3
"""Runtime-state probe skill script for SWE tasks (stdlib only)."""

from __future__ import annotations

import json, os, re, shutil, subprocess, sys, tempfile
from pathlib import Path

MAX_OUTPUT_LINES, MAX_REPR_CHARS, MAX_LOCALS = 150, 160, 12
MAX_TRACE_EVENTS, MAX_STDIO_TAIL, PASS_TAIL_LINES = 40, 20, 5
PYTEST_TIMEOUT_SEC, PYTHON_TIMEOUT_SEC = 90.0, 60.0
SKIP_PARTS = {"site-packages", "dist-packages", ".venv", "venv", ".tox", "__pycache__"}

_RUNNER_CODE = """\
import collections, json, linecache, os, sys, types
repro_file, root_dir, report_file, max_locals, max_repr, max_events = (
    sys.argv[1], os.path.realpath(sys.argv[2]), sys.argv[3], int(sys.argv[4]), int(sys.argv[5]), int(sys.argv[6])
)
skip = {"site-packages", "dist-packages", ".venv", "venv", ".tox", "__pycache__"}
events = collections.deque(maxlen=max_events)

def _rel(path):
    if not path or path.startswith("<"):
        return None
    real = os.path.realpath(path if os.path.isabs(path) else os.path.join(root_dir, path))
    if real != root_dir and not real.startswith(root_dir + os.sep):
        return None
    rel = os.path.relpath(real, root_dir).replace("\\\\", "/")
    return None if any(p in skip for p in rel.split("/")) else rel

def _trunc(val):
    try:
        s = " ".join(repr(val).strip().splitlines())
    except Exception:
        s = "<unrepresentable>"
    return s[: max_repr - 3] + "..." if len(s) > max_repr else s

def _tracer(frame, event, arg):
    if (rel := _rel(frame.f_code.co_filename)) is None:
        return None
    if event == "line":
        events.append([rel, frame.f_lineno])
    return _tracer

sys.path.insert(0, root_dir)
sys.argv = [repro_file]
with open(repro_file, "rb") as _f:
    _code = compile(_f.read(), repro_file, "exec")
sys.settrace(_tracer)
try:
    exec(_code, {"__name__": "__main__", "__file__": repro_file, "__package__": None})
except BaseException as exc:
    sys.settrace(None)
    if isinstance(exc, SystemExit) and exc.code in (0, None):
        raise
    frames, tb = [], exc.__traceback__
    while tb is not None:
        f = tb.tb_frame
        if (rel := _rel(f.f_code.co_filename)) is not None:
            skip_t = (types.ModuleType, types.FunctionType, type) if f.f_code.co_name == "<module>" else (types.ModuleType,)
            locs = [[str(k), _trunc(v)] for k, v in list(f.f_locals.items())
                    if not (k.startswith("__") and k.endswith("__")) and not isinstance(v, skip_t)][:max_locals]
            code_ln = linecache.getline(f.f_code.co_filename, tb.tb_lineno).strip()
            frames.append({"file": rel, "line": tb.tb_lineno, "func": f.f_code.co_name, "code": code_ln, "locals": locs})
        tb = tb.tb_next
    msg = str(exc).strip()
    with open(report_file, "w", encoding="utf-8") as out:
        json.dump({"exc": f"{type(exc).__name__}: {msg}" if msg else type(exc).__name__, "frames": frames, "events": list(events)}, out)
    sys.exit(exc.code if isinstance(exc, SystemExit) and isinstance(exc.code, int) else 1)
finally:
    sys.settrace(None)
"""


def _resolve_root() -> Path:
    # Docker sandbox: /workspace is real. Subprocess sandbox (swegemma/sandbox/subprocess.py exec): only the command string is
    # path-translated, the skill runs from a temp cwd, and the env carries PYTHONPATH=<root>/workspace, VIRTUAL_ENV=<root>/venv.
    env_root = os.environ.get("TRACEPROBE_ROOT", "").strip()
    if env_root and Path(env_root).is_dir():
        return Path(os.path.realpath(env_root))
    if Path("/workspace").is_dir():
        return Path(os.path.realpath("/workspace"))
    for entry in os.environ.get("PYTHONPATH", "").split(os.pathsep):
        if entry and Path(entry).name == "workspace" and Path(entry).is_dir():
            return Path(os.path.realpath(entry))
    venv_dir = os.environ.get("VIRTUAL_ENV", "").strip()
    if venv_dir and (Path(venv_dir).parent / "workspace").is_dir():
        return Path(os.path.realpath(Path(venv_dir).parent / "workspace"))
    return Path(os.path.realpath(Path.cwd()))


def _map_target(target: str, root: Path) -> str:
    # Skill args reach the script as Python literals, never path-translated: map the agent's /workspace and /tmp ourselves.
    t = target.strip()
    if Path("/workspace").is_dir() or not t.startswith("/"):
        return t
    file_part, sep, node = t.partition("::")
    if file_part == "/workspace" or file_part.startswith("/workspace/"):
        file_part = str(root / file_part[len("/workspace/"):]) if file_part != "/workspace" else str(root)
    elif (file_part == "/tmp" or file_part.startswith("/tmp/")) and not Path(file_part).exists():
        tmp_root = os.environ.get("TMPDIR", "").strip()
        if tmp_root and Path(tmp_root).is_dir():
            file_part = str(Path(tmp_root) / file_part[len("/tmp/"):]) if file_part != "/tmp" else tmp_root
    return file_part + sep + node


def _truncate_repr(val_str: str, limit: int = MAX_REPR_CHARS) -> str:
    s = " ".join(val_str.strip().splitlines())
    return s[: limit - 3] + "..." if len(s) > limit else s


def _partial_tail(exc: subprocess.TimeoutExpired) -> list[str]:
    raw = "".join(x.decode("utf-8", "replace") if isinstance(x, bytes) else (x or "") for x in (exc.stdout, exc.stderr))
    tail = [ln for ln in raw.splitlines() if ln.strip()][-MAX_STDIO_TAIL:]
    return ["partial_output_tail:", *tail] if tail else []


def _cap_lines(lines: list[str], limit: int = MAX_OUTPUT_LINES) -> list[str]:
    return lines[: limit - 1] + ["[truncated]"] if len(lines) > limit else lines


def _rel_if_under_root(filepath: str, root: Path) -> str | None:
    root_real = os.path.realpath(str(root))
    cand_real = os.path.realpath(filepath if os.path.isabs(filepath) else os.path.join(root_real, filepath))
    if cand_real != root_real and not cand_real.startswith(root_real + os.sep):
        return None
    rel = Path(cand_real).relative_to(Path(root_real))
    return None if any(p in SKIP_PARTS for p in rel.parts) else rel.as_posix()


def _compress_line_events(events: list[tuple[str, int] | list[object]]) -> list[str]:
    runs: list[str] = []
    cur_file: str | None = None
    cur_first = cur_last = 0
    for f_raw, ln_raw in events[-MAX_TRACE_EVENTS:]:
        f, ln = str(f_raw), int(ln_raw)
        if f == cur_file and ln >= cur_last:
            cur_last = ln
        else:
            if cur_file is not None:
                runs.append(f"{cur_file}:{cur_first}-{cur_last}")
            cur_file, cur_first, cur_last = f, ln, ln
    if cur_file is not None:
        runs.append(f"{cur_file}:{cur_first}-{cur_last}")
    return runs


def _parse_pytest_output(output: str, root: Path) -> list[str] | None:
    lines = output.splitlines()
    idx = next((i for i, ln in enumerate(lines) if re.match(r"^=+\s+(FAILURES|ERRORS)\s+=+$", ln)), None)
    if idx is None:
        return None
    hdr_idx, test_name = next(
        ((i, m.group(1).strip()) for i in range(idx + 1, len(lines)) if (m := re.match(r"^_{3,}\s*(.+?)\s*_{3,}$", lines[i]))),
        (None, ""),
    )
    if hdr_idx is None:
        return None
    stop_pat = re.compile(r"^(=+\s+.*\s+=+|-{3,}\s+Captured .* -{3,}|_{3,}\s+[^_].*_{3,}|FAILED\s+|\d+\s+failed)")
    chunks: list[list[str]] = [[]]
    for ln in lines[hdr_idx + 1 :]:
        if stop_pat.match(ln):
            break
        if re.match(r"^_ (?=_ )[_ ]+$", ln.strip()):
            chunks.append([])
        else:
            chunks[-1].append(ln)

    out, exc_lines, final_exc = [f"FAIL: {test_name}"], [], ""
    local_pat = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)\s+=\s+(.*)$")
    loc_pat = re.compile(r"^(.+?):(\d+):(?:\s*(.*))?$")

    for chunk in chunks:
        non_empty_idx = [i for i, ln in enumerate(chunk) if ln.strip()]
        if not non_empty_idx or not (m_loc := loc_pat.match(chunk[non_empty_idx[-1]])):
            continue
        filepath, lineno, loc_msg = m_loc.group(1).strip(), int(m_loc.group(2)), (m_loc.group(3) or "").strip()
        if loc_msg and not loc_msg.startswith("in "):
            final_exc = loc_msg
        code_lns, raw_locals, in_locals = [], [], False
        for ln in chunk[: non_empty_idx[-1]]:
            if ln.startswith("E   "):
                exc_lines.append(ln[4:].strip())
            elif not in_locals and (ln.startswith("    ") or ln.startswith(">   ")):
                code_lns.append(ln)
            elif code_lns:
                if m_var := local_pat.match(ln):
                    in_locals = True
                    raw_locals.append((m_var.group(1), m_var.group(2)))
                elif in_locals and ln.strip() and raw_locals:
                    raw_locals[-1] = (raw_locals[-1][0], f"{raw_locals[-1][1]} {ln.strip()}")

        if (rel := _rel_if_under_root(filepath, root)) is not None:
            out.append(f"  {rel}:{lineno}")
            focus = [c.strip() for c in code_lns if c.startswith(">")] or ([code_lns[-1].strip()] if code_lns else [])
            out.extend(f"    {c}" for c in focus)
            out.extend(f"    {k} = {_truncate_repr(v, MAX_REPR_CHARS)}" for k, v in raw_locals[:MAX_LOCALS])

    if exc_lines:
        out.append(f"{final_exc}: {exc_lines[-1]}" if final_exc and not exc_lines[-1].startswith(final_exc) else exc_lines[-1])
    elif final_exc:
        out.append(final_exc)
    return out


def _run_pytest_mode(root: Path, target: str, timeout: float | None = None) -> list[str]:
    file_part = target.split("::", 1)[0].strip()
    cand = Path(file_part) if Path(file_part).is_absolute() else (root / file_part)
    if not file_part or not cand.exists():
        return [f"TRACEPROBE ERROR: target not found: {target}"]
    eff_timeout = timeout or float(os.environ.get("TRACEPROBE_TIMEOUT", PYTEST_TIMEOUT_SEC))
    cmd = [sys.executable, "-m", "pytest", "-x", "-q", "--tb=long", "--showlocals", "-p", "no:cacheprovider", target]
    try:
        proc = subprocess.run(cmd, cwd=str(root), env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}, capture_output=True, text=True, errors="replace", timeout=eff_timeout, check=False)
    except subprocess.TimeoutExpired as exc:
        return [f"TRACEPROBE ERROR: pytest timeout after {eff_timeout}s on {target}"] + _partial_tail(exc)
    combined = (proc.stdout or "") + ("\n" + proc.stderr if proc.stderr else "")
    tail = [ln for ln in combined.splitlines() if ln.strip()]
    if proc.returncode == 0:
        return ["PASS: no failure to probe"] + tail[-PASS_TAIL_LINES:]
    return _parse_pytest_output(combined, root) or ([f"TRACEPROBE ERROR: pytest failed without traceback (exit {proc.returncode})"] + tail[-PASS_TAIL_LINES:])


def _run_python_mode(root: Path, target: str, timeout: float | None = None) -> list[str]:
    repro = Path(target) if Path(target).is_absolute() else (root / target)
    if not repro.is_file() and Path(target).is_file():
        repro = Path(target).resolve()
    if not target.strip() or not repro.is_file():
        return [f"TRACEPROBE ERROR: target not found: {target}"]
    eff_timeout = timeout or float(os.environ.get("TRACEPROBE_TIMEOUT", PYTHON_TIMEOUT_SEC))
    tmpdir = tempfile.mkdtemp(prefix="traceprobe_", dir="/tmp" if _rel_if_under_root(tempfile.gettempdir(), root) is not None else None)
    try:
        runner_path, report_path = os.path.join(tmpdir, "runner.py"), os.path.join(tmpdir, "report.json")
        Path(runner_path).write_text(_RUNNER_CODE, encoding="utf-8")
        cmd = [sys.executable, runner_path, str(repro.resolve()), str(root), report_path, str(MAX_LOCALS), str(MAX_REPR_CHARS), str(MAX_TRACE_EVENTS)]
        try:
            proc = subprocess.run(cmd, cwd=str(root), env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}, capture_output=True, text=True, errors="replace", timeout=eff_timeout, check=False)
        except subprocess.TimeoutExpired as exc:
            return [f"TRACEPROBE ERROR: python timeout after {eff_timeout}s on {target}"] + _partial_tail(exc)
        stdio_lines = [ln for ln in ((proc.stdout or "") + ("\n" + proc.stderr if proc.stderr else "")).splitlines() if ln.strip()]
        if proc.returncode == 0 and not os.path.exists(report_path):
            return ["PASS: no failure to probe"] + stdio_lines[-PASS_TAIL_LINES:]
        out: list[str] = [f"exit_status: {proc.returncode}"]
        if os.path.exists(report_path):
            data = json.loads(Path(report_path).read_text(encoding="utf-8"))
            out.append(data.get("exc", "Exception"))
            for fr in data.get("frames", []):
                out.append(f"  {fr['file']}:{fr['line']} in {fr['func']}")
                if fr.get("code"):
                    out.append(f"    > {fr['code']}")
                out.extend(f"    {k} = {_truncate_repr(str(v), MAX_REPR_CHARS)}" for k, v in fr.get("locals", [])[:MAX_LOCALS])
            if runs := _compress_line_events(data.get("events", [])):
                out.append("line_runs: " + ", ".join(runs))
        if stdio_lines:
            out.extend(["stdio_tail:", *stdio_lines[-MAX_STDIO_TAIL:]])
        return out
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def run_traceprobe(argv: list[str], root: Path | None = None, timeout: float | None = None) -> list[str]:
    try:
        resolved_root = Path(os.path.realpath(root)) if root is not None else _resolve_root()
        if len(argv) < 2 or argv[0] not in ("pytest", "python"):
            return ["TRACEPROBE ERROR: usage: traceprobe.py <pytest|python> <target>"]
        target = _map_target(argv[1], resolved_root)
        lines = _run_pytest_mode(resolved_root, target, timeout) if argv[0] == "pytest" else _run_python_mode(resolved_root, target, timeout)
        return _cap_lines(lines, MAX_OUTPUT_LINES)
    except Exception as exc:
        return [f"TRACEPROBE ERROR: {exc}"]


def main(argv: list[str] | None = None) -> int:
    print("\n".join(run_traceprobe(sys.argv[1:] if argv is None else argv)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
