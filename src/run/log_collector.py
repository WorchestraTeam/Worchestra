import json
import logging
import os
from datetime import UTC, datetime
from pathlib import Path
from selectors import EVENT_READ, DefaultSelector
from subprocess import Popen
from time import monotonic
from typing import TextIO

from pydantic import MISSING

from src.common.generated.models import JobRun, JobRunState, LogEntry, LogPage
from src.common.generated.models import LogEntryStream as Stream

LOG_PATH = Path("logs") / "execution.log"
logger = logging.getLogger(__name__)


def create_log_file(workspace: Path) -> Path:
    log_path = workspace / LOG_PATH
    log_path.touch(exist_ok=False)
    return log_path


def _write_entry(log: TextIO, stream: Stream, message: str) -> None:
    entry = {"timestamp": datetime.now(UTC).isoformat(), "stream": stream, "message": message}
    log.write(json.dumps(entry, ensure_ascii=False) + "\n")


def collect_logs(process: Popen[bytes], log_path: Path) -> None:
    pending = {Stream.stdout: bytearray(), Stream.stderr: bytearray()}
    with (
        process.stdout,
        process.stderr,
        DefaultSelector() as selector,
        log_path.open("a", encoding="utf-8", buffering=1) as log,
    ):
        selector.register(process.stdout, EVENT_READ, Stream.stdout)
        selector.register(process.stderr, EVENT_READ, Stream.stderr)
        drain_deadline = None
        while selector.get_map():
            # Descendants may keep writing to inherited pipes after the job has exited.
            if drain_deadline is None and process.poll() is not None:
                drain_deadline = monotonic() + 1
            ready = selector.select(timeout=0.2 if drain_deadline is None else 0)
            if drain_deadline is not None and (not ready or monotonic() >= drain_deadline):
                break
            for key, _ in ready:
                stream = key.data
                chunk = os.read(key.fd, 64 * 1024)
                if not chunk:
                    selector.unregister(key.fd)
                    if tail := pending.pop(stream):
                        _write_entry(log, stream, tail.decode("utf-8", "replace"))
                    continue
                pending[stream].extend(chunk)
                if b"\n" in chunk:
                    lines = pending[stream].split(b"\n")
                    pending[stream] = lines.pop()
                    for line in lines:
                        _write_entry(log, stream, line.decode("utf-8", "replace").removesuffix("\r"))
        for stream, tail in pending.items():
            if tail:
                _write_entry(log, stream, tail.decode("utf-8", "replace"))


def log_orchestrator_error(log_path: Path, error: Exception) -> None:
    try:
        with log_path.open("a", encoding="utf-8", errors="backslashreplace") as log:
            _write_entry(log, Stream.orchestrator, f"{type(error).__name__}: {error}")
    except OSError:
        # A logging failure must not replace the original run error.
        logger.exception("Could not write to %s", log_path)


def read_log_page(path: Path, run: JobRun, offset: int, limit: int) -> LogPage:
    if offset < 0 or not 1 <= limit <= 1000:
        raise ValueError("Expected offset >= 0 and limit between 1 and 1000")

    complete = run.state in (JobRunState.success, JobRunState.failed)
    error = None
    if run.failure is not MISSING and run.failure.step == "logs":
        error = run.failure.message

    entries = []
    try:
        with path.open("rb") as log:
            log.seek(offset)
            for _ in range(limit):
                line = log.readline()
                if not line.endswith(b"\n"):
                    if line and complete:
                        error = error or "Incomplete final log entry"
                    break
                entries.append(LogEntry(offset=offset, **json.loads(line)))
                offset = log.tell()
    except FileNotFoundError:
        if complete:
            error = error or "Log file not found"
    except (OSError, ValueError, TypeError) as exc:
        error = error or str(exc)

    return LogPage(
        run_id=run.id, entries=entries, next_offset=offset,
        complete=complete and not error, collection_error=error,
    )
