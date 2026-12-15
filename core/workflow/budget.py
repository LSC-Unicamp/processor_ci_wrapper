"""Host-owned limits for one private CLI/MCP workflow state directory."""

from __future__ import annotations

import fcntl
import json
import os
import resource
import shutil
import stat
import tempfile
import time
from pathlib import Path

from core.workflow.initial import WorkflowInputError, _state_dir


LIMITS = {"read": 128, "proposal": 16, "compile": 16, "simulation": 16}
MAX_ELAPSED_S = 3600
_COMPILE = {"compile-wrapper"}
_SIMULATION = {"validate-wrapper", "validate-patch", "validate-state-machine-patch"}
_PROPOSAL = {"propose-connections", "render-wrapper", "propose-patch",
             "propose-state-machine-patch"}
MIN_AVAILABLE_MEMORY = 12 * 1024**3
MIN_SCRATCH_FREE = 4 * 1024**3
MAX_PROCESS_ADDRESS_BYTES = 8 * 1024**3
MAX_SINGLE_FILE_BYTES = 2 * 1024**3
MAX_SCRATCH_BYTES = 2 * 1024**3


def apply_process_limits(operation: str) -> None:
    """Children inherit these ceilings for compiler and oracle subprocesses."""
    if operation not in _COMPILE | _SIMULATION:
        return
    for kind, ceiling in ((resource.RLIMIT_AS, MAX_PROCESS_ADDRESS_BYTES),
                          (resource.RLIMIT_FSIZE, MAX_SINGLE_FILE_BYTES)):
        soft, hard = resource.getrlimit(kind)
        if soft == resource.RLIM_INFINITY or soft > ceiling:
            resource.setrlimit(kind, (ceiling if hard == resource.RLIM_INFINITY
                                      else min(ceiling, hard), hard))


def reserve_operation(state_dir: str | Path, operation: str) -> None:
    """Reserve before work; an interrupted process still consumes its call."""
    state = _state_dir(state_dir)
    costs = ({"compile": 1, "simulation": 1} if operation == "validate-patch" else
             {"compile": 8, "simulation": 8} if operation == "validate-state-machine-patch" else
             {"compile": 1} if operation in _COMPILE else
             {"simulation": 1} if operation in _SIMULATION else
             {"proposal": 1} if operation in _PROPOSAL else {"read": 1})
    if "compile" in costs or "simulation" in costs:
        with open("/proc/meminfo", encoding="ascii") as stream:
            available = next((int(line.split()[1]) * 1024 for line in stream
                              if line.startswith("MemAvailable:")), 0)
        if available < MIN_AVAILABLE_MEMORY:
            raise WorkflowInputError("workflow memory preflight failed")
        if shutil.disk_usage(state.parent).free < MIN_SCRATCH_FREE:
            raise WorkflowInputError("workflow scratch preflight failed")
    lock_path = state / "workflow-budget.lock"
    fd = os.open(lock_path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                or info.st_mode & 0o077):
            raise WorkflowInputError("workflow budget lock is not owner-only")
        fcntl.flock(fd, fcntl.LOCK_EX)
        record_path = state / "workflow-budget.json"
        if record_path.exists() or record_path.is_symlink():
            if record_path.is_symlink():
                raise WorkflowInputError("workflow budget record is a symlink")
            info = record_path.stat()
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                    or info.st_mode & 0o077 or info.st_size > 4096):
                raise WorkflowInputError("workflow budget record is invalid")
            record = json.loads(record_path.read_text(encoding="utf-8"))
        else:
            record = {"version": 1, "started_at": int(time.time()),
                      "counts": {key: 0 for key in LIMITS}}
        now = int(time.time())
        if (record.get("version") != 1 or type(record.get("started_at")) is not int
                or not isinstance(record.get("counts"), dict)
                or set(record["counts"]) != set(LIMITS)
                or any(type(record["counts"][key]) is not int or
                       record["counts"][key] < 0 for key in LIMITS)):
            raise WorkflowInputError("workflow budget record is malformed")
        if now < record["started_at"] or now - record["started_at"] >= MAX_ELAPSED_S:
            raise WorkflowInputError("workflow elapsed-time budget exhausted")
        for category, cost in costs.items():
            if record["counts"][category] + cost > LIMITS[category]:
                raise WorkflowInputError(f"workflow {category} budget exhausted")
        for category, cost in costs.items():
            record["counts"][category] += cost
        temp_fd, temporary_name = tempfile.mkstemp(prefix=".workflow-budget-", dir=state)
        temporary = Path(temporary_name)
        try:
            with os.fdopen(temp_fd, "w", encoding="utf-8") as stream:
                json.dump(record, stream, sort_keys=True, separators=(",", ":"))
                stream.write("\n")
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, record_path)
        finally:
            temporary.unlink(missing_ok=True)
    finally:
        os.close(fd)
