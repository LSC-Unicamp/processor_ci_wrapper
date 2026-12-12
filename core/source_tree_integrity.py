"""Bounded opt-in source-tree byte snapshot for generated SV promotion."""

import hashlib
import os
import stat
from pathlib import Path


MAX_FILES = 2048
MAX_BYTES = 128 * 1024 * 1024
MAX_ENTRIES = 4096


def snapshot_source_tree(root: Path) -> dict[str, str]:
    """Hash a confined regular-file tree; ignore only root Git metadata."""
    root = Path(root)
    if root.is_symlink() or not root.is_dir():
        raise RuntimeError(f"Source-tree integrity requires a real directory: {root}")
    root = root.resolve(strict=True)
    result: dict[str, str] = {}
    total_bytes = 0
    visited_entries = 0

    def visit(directory: Path) -> None:
        nonlocal total_bytes, visited_entries
        with os.scandir(directory) as entries:
            for entry in entries:
                path = Path(entry.path)
                mode = entry.stat(follow_symlinks=False).st_mode
                if stat.S_ISLNK(mode):
                    raise RuntimeError(f"Source-tree integrity rejects symlink: {path}")
                if directory == root and entry.name == ".git":
                    continue
                visited_entries += 1
                if visited_entries > MAX_ENTRIES:
                    raise RuntimeError("Source-tree integrity entry-count cap exceeded")
                if stat.S_ISDIR(mode):
                    visit(path)
                    continue
                if not stat.S_ISREG(mode):
                    raise RuntimeError(f"Source-tree integrity rejects nonregular entry: {path}")
                if len(result) >= MAX_FILES:
                    raise RuntimeError("Source-tree integrity file-count cap exceeded")
                try:
                    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
                    with os.fdopen(fd, "rb") as file:
                        info = os.fstat(file.fileno())
                        if not stat.S_ISREG(info.st_mode):
                            raise RuntimeError(f"Source-tree integrity rejects nonregular file: {path}")
                        if total_bytes + info.st_size > MAX_BYTES:
                            raise RuntimeError("Source-tree integrity byte cap exceeded")
                        data = file.read()
                except OSError as error:
                    raise RuntimeError(f"Source-tree integrity cannot read regular file: {path}") from error
                total_bytes += len(data)
                if total_bytes > MAX_BYTES:
                    raise RuntimeError("Source-tree integrity byte cap exceeded")
                result[path.relative_to(root).as_posix()] = hashlib.sha256(data).hexdigest()

    visit(root)
    if not result:
        raise RuntimeError("Source-tree integrity requires at least one regular file")
    return result


def assert_source_tree(root: Path, expected: dict[str, str]) -> None:
    actual = snapshot_source_tree(root)
    if actual != expected:
        changed = sorted(set(actual) ^ set(expected) |
                         {name for name in actual.keys() & expected.keys()
                          if actual[name] != expected[name]})
        raise RuntimeError(f"Source-tree integrity changed before promotion: {changed[:4]}")
