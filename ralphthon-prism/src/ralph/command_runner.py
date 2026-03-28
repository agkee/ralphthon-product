from __future__ import annotations

import argparse
import os
import selectors
import signal
import subprocess
import sys
import time
from pathlib import Path


def _write_line(line: str, tee_files: list[Path]) -> None:
    sys.stdout.write(line)
    sys.stdout.flush()
    for path in tee_files:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a") as handle:
            handle.write(line)


def run_command(command: list[str], *, cwd: Path | None = None, timeout_seconds: float = 0.0, tee_files: list[Path] | None = None) -> int:
    tee_files = tee_files or []
    process = subprocess.Popen(
        command,
        cwd=str(cwd) if cwd else None,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
        start_new_session=True,
    )
    assert process.stdout is not None

    selector = selectors.DefaultSelector()
    selector.register(process.stdout, selectors.EVENT_READ)
    started_at = time.monotonic()
    timed_out = False

    try:
        while True:
            if timeout_seconds > 0 and (time.monotonic() - started_at) > timeout_seconds:
                timed_out = True
                try:
                    os.killpg(process.pid, signal.SIGTERM)
                except ProcessLookupError:
                    pass
                break

            events = selector.select(timeout=0.2)
            if events:
                for key, _ in events:
                    line = key.fileobj.readline()
                    if line:
                        _write_line(line, tee_files)
                    elif process.poll() is not None:
                        selector.unregister(key.fileobj)
            if process.poll() is not None:
                break

        remainder = process.stdout.read()
        if remainder:
            _write_line(remainder, tee_files)
    finally:
        selector.close()
        try:
            process.stdout.close()
        except Exception:
            pass

    if timed_out:
        deadline = time.monotonic() + 5.0
        while process.poll() is None and time.monotonic() < deadline:
            time.sleep(0.1)
        if process.poll() is None:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        message = f"[Ralph] Command timed out after {timeout_seconds:.0f}s\n"
        _write_line(message, tee_files)
        return 124

    return process.returncode


def main() -> int:
    parser = argparse.ArgumentParser(description="Run a command with streaming output and an optional timeout")
    parser.add_argument("--cwd", default=".")
    parser.add_argument("--timeout-seconds", type=float, default=0.0)
    parser.add_argument("--tee-file", action="append", default=[])
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()

    command = args.command
    if command and command[0] == "--":
        command = command[1:]
    if not command:
        parser.error("a command is required after --")

    return run_command(
        command,
        cwd=Path(args.cwd).resolve(),
        timeout_seconds=args.timeout_seconds,
        tee_files=[Path(path).resolve() for path in args.tee_file],
    )


if __name__ == "__main__":
    raise SystemExit(main())
