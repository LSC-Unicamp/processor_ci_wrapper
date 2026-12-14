"""Bounded opt-in source-tree byte snapshot for generated SV promotion."""

import hashlib
import os
import re
import stat
from pathlib import Path


MAX_FILES = 2048
MAX_BYTES = 128 * 1024 * 1024
MAX_ENTRIES = 4096
_INCLUDE_TOKEN = re.compile(rb'`include\b')
_LITERAL_INCLUDE = re.compile(rb'^[ \t]*`include[ \t]+"([^"\r\n]+)"[ \t]*$')


def assert_literal_includes(root: Path, expected: dict[str, str],
                            include_dirs: tuple[str, ...]) -> None:
    """Reject include forms outside a bounded in-tree literal subset."""
    available = set(expected)
    for relative in sorted(available):
        source = root / relative
        for line in source.read_bytes().splitlines():
            if not _INCLUDE_TOKEN.search(line):
                continue
            match = _LITERAL_INCLUDE.fullmatch(line)
            if match is None:
                raise RuntimeError(f"Source-tree integrity rejects nonliteral include: {relative}")
            try:
                name = match.group(1).decode("utf-8")
            except UnicodeDecodeError as error:
                raise RuntimeError(f"Source-tree integrity rejects include path: {relative}") from error
            if (not name or "\\" in name or "\x00" in name or name.startswith("/") or
                    any(part in ("", ".", "..") for part in name.split("/"))):
                raise RuntimeError(f"Source-tree integrity rejects include path: {name!r}")
            parent = Path(relative).parent
            candidates = [parent / name, *(Path(directory) / name for directory in include_dirs),
                          Path(name)]
            if not any(candidate.as_posix() in available for candidate in candidates):
                raise RuntimeError(f"Source-tree integrity rejects unresolved include: {name!r}")


def selected_source_tree_paths(config_data: dict) -> tuple[str, ...]:
    """Bound the opt-in route to in-tree authored inputs and include dirs."""
    if config_data.get("extra_flags") or config_data.get("simulation_extra_flags"):
        raise RuntimeError("Source-tree integrity rejects unreviewed path-bearing flags")
    entries = config_data.get("files") or config_data.get("sim_files") or []
    if not isinstance(entries, list) or not entries:
        raise RuntimeError("Source-tree integrity requires selected source files")
    directories = config_data.get("include_dirs", [])
    if not isinstance(directories, list):
        raise RuntimeError("Source-tree integrity requires an include_dirs list")
    include_files = config_data.get("include_files", [])
    if not isinstance(include_files, list):
        raise RuntimeError("Source-tree integrity requires an include_files list")

    def relative(name: object) -> str:
        if (not isinstance(name, str) or not name or "\\" in name or "\x00" in name or
                name.startswith("/") or any(part in ("", ".", "..") for part in name.split("/"))):
            raise RuntimeError(f"Source-tree integrity rejects out-of-tree path: {name!r}")
        return name

    for entry in entries:
        relative(entry if isinstance(entry, str) else entry.get("file")
                 if isinstance(entry, dict) else entry)
    for name in include_files:
        relative(name)
    return tuple(relative(name) for name in directories)


def copy_verified_source_tree(root: Path, destination: Path,
                              expected: dict[str, str], include_dirs: tuple[str, ...]) -> None:
    """Copy only hashed regular files through no-follow directory descriptors."""
    root = Path(root)
    destination = Path(destination)
    destination.mkdir()
    total_bytes = 0
    if len(expected) > MAX_FILES:
        raise RuntimeError("Source-tree integrity file-count cap exceeded")
    try:
        root_fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    except OSError as error:
        raise RuntimeError(f"Source-tree integrity cannot open root: {root}") from error
    try:
        for name, digest in sorted(expected.items()):
            parts = name.split("/")
            if not parts or any(part in ("", ".", "..") for part in parts):
                raise RuntimeError(f"Source-tree integrity rejects out-of-tree path: {name!r}")
            directory_fd = os.dup(root_fd)
            try:
                for part in parts[:-1]:
                    next_fd = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                                      dir_fd=directory_fd)
                    os.close(directory_fd)
                    directory_fd = next_fd
                file_fd = os.open(parts[-1], os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW,
                                  dir_fd=directory_fd)
                with os.fdopen(file_fd, "rb") as source:
                    info = os.fstat(source.fileno())
                    if not stat.S_ISREG(info.st_mode):
                        raise RuntimeError(f"Source-tree integrity rejects nonregular file: {name}")
                    data = source.read(MAX_BYTES - total_bytes + 1)
            except OSError as error:
                raise RuntimeError(f"Source-tree integrity cannot copy regular file: {name}") from error
            finally:
                os.close(directory_fd)
            total_bytes += len(data)
            if total_bytes > MAX_BYTES:
                raise RuntimeError("Source-tree integrity byte cap exceeded")
            if hashlib.sha256(data).hexdigest() != digest:
                raise RuntimeError(f"Source-tree integrity changed during private copy: {name}")
            target = destination.joinpath(*parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
    finally:
        os.close(root_fd)
    for name in include_dirs:
        source = root / name
        if not source.is_dir() or source.is_symlink():
            raise RuntimeError(f"Source-tree integrity rejects include directory: {name}")
        (destination / name).mkdir(parents=True, exist_ok=True)
    assert_source_tree(root, expected)
    assert_source_tree(destination, expected)
    assert_literal_includes(destination, expected, include_dirs)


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
