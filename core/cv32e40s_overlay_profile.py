"""Frozen source identity for explicit CV32E40S RV-Bench overlay selection."""

import hashlib
import json
import os
import stat
import subprocess
from pathlib import Path


CONFIG_SHA256 = "a494b346757a8834116ec4548cc584734f462cbf8d72202b780000f569c799d8"
CORE_REVISION = "9d9cae78b01a11458953133d1173c61933a2ba86"
SOURCE_SET_SHA256 = "5ee8b792379eeb2db8f92f7dfe31c88f788bdfc0cb51936c935a85b2ef85049b"
OVERLAY_SHA256 = "a956e7efae78fbc3b01716d5e10f610453136d50b512b73fa6c2f06ff3d17a20"


def _regular_bytes(path: Path) -> bytes:
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
        with os.fdopen(fd, "rb") as file:
            if not stat.S_ISREG(os.fstat(file.fileno()).st_mode):
                raise ValueError(f"CV32E40S selected input is not regular: {path}")
            return file.read()
    except OSError as error:
        raise ValueError(f"CV32E40S selected input is missing or linked: {path}") from error


def check_cv32e40s_overlay_profile(config_path: Path, source_root: Path,
                                    overlay: Path) -> None:
    """Admit only the reviewed flat config, core files, and passing C overlay."""
    if hashlib.sha256(_regular_bytes(config_path)).hexdigest() != CONFIG_SHA256:
        raise ValueError("CV32E40S config SHA-256 drift")
    config = json.loads(config_path.read_text(encoding="utf-8"))
    if config.get("name") != "cv32e40s" or config.get("top_module") != "cv32e40s_core":
        raise ValueError("CV32E40S selected config/top drift")
    entries = config.get("files")
    if not isinstance(entries, list) or len(entries) != 50 or len(set(entries)) != 50:
        raise ValueError("CV32E40S selected source list drift")
    revision = subprocess.run(["git", "-C", str(source_root), "rev-parse", "HEAD"],
                              capture_output=True, text=True, check=False, timeout=10)
    if revision.returncode != 0 or revision.stdout.strip() != CORE_REVISION:
        raise ValueError("CV32E40S core revision drift")
    digest = hashlib.sha256()
    for name in entries:
        if (not isinstance(name, str) or not name or Path(name).is_absolute() or
                any(part in ("", ".", "..") for part in name.split("/"))):
            raise ValueError("CV32E40S selected source path drift")
        source = source_root / name
        data = _regular_bytes(source)
        digest.update(name.encode("utf-8"))
        digest.update(b"\0")
        digest.update(hashlib.sha256(data).digest())
        digest.update(b"\n")
    if digest.hexdigest() != SOURCE_SET_SHA256:
        raise ValueError("CV32E40S selected RTL source SHA-256 drift")
    if hashlib.sha256(_regular_bytes(overlay)).hexdigest() != OVERLAY_SHA256:
        raise ValueError("CV32E40S overlay SHA-256 drift")
