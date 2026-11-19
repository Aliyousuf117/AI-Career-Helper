"""Run a learner's code against trusted tests in a restricted subprocess (stage checks).

Layers (best effort, not a full security boundary on their own; in Docker the subprocess runs in
a separate `sandbox` container with no network, no secrets and a read-only file system, reached
over a Unix socket - see app/sandbox_service.py and docker-compose.yml):
- a separate `python -I -B -S` process in a fresh temporary directory, with an empty
  environment (no secrets), a wall-clock timeout and capped output;
- on Linux/macOS: CPU, memory, file-size and process limits (resource.setrlimit);
- inside the process, an audit hook installed before the learner's code runs that blocks
  network, subprocesses, file writes/deletes, reading files outside the standard library,
  ctypes and frame inspection;
- SQL runs on an in-memory SQLite database with an authorizer that allows reading only.
Results come back on a line prefixed with a random nonce, so printed text can't fake them.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import secrets
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx

from app.core.config import get_settings

logger = logging.getLogger(__name__)

TIMEOUT_SECONDS = 6.0
MAX_OUTPUT = 200_000
MAX_CODE = 20_000
_semaphore = asyncio.Semaphore(2)  # at most two sandboxes at once per process

HARNESS = r"""
import sys, json, io, os, contextlib, traceback

def _main():
    payload = json.loads(sys.stdin.read())
    nonce = payload.pop("nonce")
    out = sys.__stdout__
    import sqlite3, math, re, collections, itertools, functools, asyncio, dataclasses, typing
    import csv, string, statistics, time, random, decimal, fractions, heapq, bisect, datetime
    import socket
    # asyncio's event loop needs an internal socket pair; hand out pre-made ones so every
    # other socket operation (connect, bind, new sockets) can stay blocked.
    _pairs = [socket.socketpair() for _ in range(8)]
    socket.socketpair = lambda *a, **k: _pairs.pop()
    stdlib = os.path.dirname(os.__file__)
    roots = tuple(os.path.normcase(os.path.realpath(p)) for p in
                  (stdlib, os.path.join(sys.base_prefix, "DLLs"), os.getcwd()))
    blocked_prefix = ("socket.", "subprocess.", "os.exec", "os.spawn", "os.posix_spawn",
                      "os.fork", "os.kill", "os.system", "os.remove", "os.unlink", "os.rename",
                      "os.rmdir", "os.mkdir", "os.chmod", "os.chown", "os.truncate", "os.link",
                      "os.symlink", "os.startfile", "os.putenv", "os.unsetenv", "shutil.",
                      "ctypes.", "winreg.", "urllib.", "http.client.", "ftplib.", "smtplib.",
                      "webbrowser.", "sys._getframe", "sys.settrace", "sys.setprofile",
                      "sys._current_frames", "_winapi.", "msvcrt.", "os.listdir", "os.scandir")
    banned_modules = {"ctypes", "_ctypes", "subprocess", "socket", "_socket", "multiprocessing",
                      "winreg", "_winapi", "msvcrt", "pty", "fcntl", "signal", "gc", "inspect"}

    def hook(event, args):
        if event.startswith(blocked_prefix):
            raise PermissionError(f"'{event}' is not allowed in the sandbox")
        if event == "import" and args[0].split(".")[0] in banned_modules:
            raise ImportError(f"importing '{args[0]}' is not allowed in the sandbox")
        if event == "open":
            path, mode = args[0], args[1]
            if isinstance(mode, str) and any(c in mode for c in "wax+"):
                raise PermissionError("writing files is not allowed in the sandbox")
            if isinstance(path, (str, bytes)):
                real = os.path.normcase(os.path.realpath(os.fsdecode(path)))
                if not real.startswith(roots):
                    raise PermissionError("reading files is not allowed in the sandbox")

    sys.addaudithook(hook)
    result = {"load_error": None, "tests": [], "output": ""}

    def add(name, passed, message=""):
        result["tests"].append({"name": name, "passed": passed, "message": message[:300]})

    buf = io.StringIO()
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
        if payload["language"] == "sql":
            con = sqlite3.connect(":memory:")
            con.executescript(payload["fixture"])
            allowed = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION}
            con.set_authorizer(
                lambda action, *a: sqlite3.SQLITE_OK if action in allowed else sqlite3.SQLITE_DENY)
            try:
                cur = con.execute(payload["code"].strip().rstrip(";"))
                rows = [list(r) for r in cur.fetchmany(1000)]
                add("query runs", True)
                expected = payload["expected"]
                if payload.get("ordered"):
                    same = rows == expected
                else:
                    same = sorted(map(repr, rows)) == sorted(map(repr, expected))
                msg = "" if same else (f"Expected {len(expected)} row(s) like {expected[:2]}, "
                                       f"got {len(rows)} row(s) like {rows[:2]}")
                add("returns the right rows", same, msg)
            except Exception as exc:
                result["load_error"] = f"{type(exc).__name__}: {exc}"
        else:
            ns = {"__name__": "solution"}
            try:
                exec(compile(payload["code"], "solution.py", "exec"), ns)
            except BaseException as exc:
                lines = traceback.format_exception_only(type(exc), exc)
                result["load_error"] = "".join(lines).strip()[-600:]
            if result["load_error"] is None:
                try:
                    if payload.get("setup"):
                        exec(compile(payload["setup"], "setup.py", "exec"), ns)
                except BaseException as exc:
                    result["load_error"] = f"Test setup failed: {type(exc).__name__}: {exc}"[:600]
            for test in payload["tests"]:
                if result["load_error"] is not None:
                    add(test["name"], False, "not run (your code didn't load)")
                    continue
                try:
                    exec(compile(test["code"], "test.py", "exec"), ns)
                    add(test["name"], True)
                except AssertionError as exc:
                    add(test["name"], False, str(exc) or "assertion failed")
                except BaseException as exc:
                    add(test["name"], False, f"{type(exc).__name__}: {exc}")
    result["output"] = buf.getvalue()[-2000:]
    out.write(nonce + json.dumps(result) + "\n")
    out.flush()

_main()
"""


@dataclass
class TestOutcome:
    name: str
    passed: bool
    message: str
    visible: bool = True


@dataclass
class RunResult:
    ok: bool  # the sandbox ran and reported back
    load_error: str | None = None
    tests: list[TestOutcome] = field(default_factory=list)
    output: str = ""
    error: str | None = None  # timeout / crash / limit

    @property
    def passed(self) -> int:
        return sum(1 for t in self.tests if t.passed)

    @property
    def fraction(self) -> float:
        return self.passed / len(self.tests) if self.tests else 0.0


def _limits() -> None:  # pragma: no cover - POSIX only, runs in the child
    if sys.platform == "win32":
        return
    import resource

    resource.setrlimit(resource.RLIMIT_CPU, (5, 5))
    resource.setrlimit(resource.RLIMIT_AS, (512 * 1024 * 1024,) * 2)
    resource.setrlimit(resource.RLIMIT_FSIZE, (1024 * 1024,) * 2)
    resource.setrlimit(resource.RLIMIT_NPROC, (64, 64))


def _env(workdir: str) -> dict[str, str]:
    env = {
        "PYTHONIOENCODING": "utf-8",
        "PYTHONDONTWRITEBYTECODE": "1",
        "TMP": workdir,
        "TEMP": workdir,
    }
    if os.name == "nt" and "SYSTEMROOT" in os.environ:
        env["SYSTEMROOT"] = os.environ["SYSTEMROOT"]  # needed by Python itself on Windows
    return env


async def run(task: dict[str, Any], code: str, *, include_hidden: bool) -> RunResult:
    """Run `code` for a bank task. Visible tests only, unless grading the final submission.

    Uses the isolated code-check service when SANDBOX_SOCKET is set (Docker), otherwise a
    local restricted subprocess."""
    socket_path = get_settings().sandbox_socket
    if socket_path:
        return await _run_remote(socket_path, task, code, include_hidden)
    return await run_local(task, code, include_hidden=include_hidden)


def _transport(socket_path: str) -> httpx.AsyncBaseTransport:
    return httpx.AsyncHTTPTransport(uds=socket_path)


async def _run_remote(
    socket_path: str, task: dict[str, Any], code: str, include_hidden: bool
) -> RunResult:
    try:
        async with httpx.AsyncClient(
            transport=_transport(socket_path),
            base_url="http://sandbox",
            timeout=TIMEOUT_SECONDS + 10,
        ) as client:
            resp = await client.post(
                "/run", json={"task": task, "code": code, "include_hidden": include_hidden}
            )
            resp.raise_for_status()
            data = resp.json()
        return RunResult(
            ok=data["ok"],
            load_error=data["load_error"],
            tests=[TestOutcome(**t) for t in data["tests"]],
            output=data["output"],
            error=data["error"],
        )
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        logger.exception("code-check service unavailable at %s", socket_path)
        return RunResult(
            ok=False, error="The code checker isn't available right now. Try again in a minute."
        )


async def run_local(task: dict[str, Any], code: str, *, include_hidden: bool) -> RunResult:
    if len(code) > MAX_CODE:
        return RunResult(ok=False, error="Your code is too long (limit 20,000 characters).")
    tests = [t for t in task["tests"] if include_hidden or t.get("visible")]
    nonce = secrets.token_hex(16)
    payload = {
        "nonce": nonce,
        "language": task.get("language", "python"),
        "code": code,
        "setup": task.get("setup", ""),
        "tests": [{"name": t["name"], "code": t["code"]} for t in tests],
        "fixture": task.get("fixture", ""),
        "expected": task.get("expected"),
        "ordered": task.get("ordered", False),
    }
    async with _semaphore:
        with tempfile.TemporaryDirectory(prefix="ach-sandbox-") as workdir:
            harness = Path(workdir) / "harness.py"
            harness.write_text(HARNESS, encoding="utf-8")
            kwargs: dict[str, Any] = {}
            if os.name == "posix":
                kwargs["preexec_fn"] = _limits
            proc = await asyncio.create_subprocess_exec(
                sys.executable,
                "-I",
                "-B",
                "-S",
                "-X",
                "utf8",
                str(harness),
                cwd=workdir,
                env=_env(workdir),
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                **kwargs,
            )
            try:
                stdout, _ = await asyncio.wait_for(
                    proc.communicate(json.dumps(payload).encode()), TIMEOUT_SECONDS
                )
            except TimeoutError:
                proc.kill()
                await proc.wait()
                return RunResult(
                    ok=False,
                    error=f"Stopped after {TIMEOUT_SECONDS:.0f} seconds. "
                    "Check for an endless loop.",
                )
    text = stdout[:MAX_OUTPUT].decode("utf-8", "replace")
    line = next((ln for ln in reversed(text.splitlines()) if ln.startswith(nonce)), None)
    if line is None:
        return RunResult(
            ok=False,
            error="Your code stopped the test run (it may have used too much memory or exited).",
        )
    data = json.loads(line[len(nonce) :])
    visible = {t["name"]: bool(t.get("visible")) for t in tests}
    return RunResult(
        ok=True,
        load_error=data["load_error"],
        tests=[
            TestOutcome(t["name"], t["passed"], t["message"], visible.get(t["name"], True))
            for t in data["tests"]
        ],
        output=data["output"],
    )
