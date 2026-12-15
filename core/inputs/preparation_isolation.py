"""Disposable source preparation for the public Wrapper generation path."""

import hashlib
import os
import shutil
import stat
import subprocess
from pathlib import Path


def check_source_links(source_root: Path) -> None:
    """Reject links that could make a host path writable through the copy."""
    for parent, dirs, files in os.walk(source_root, followlinks=False):
        for name in dirs + files:
            path = Path(parent) / name
            if not path.is_symlink():
                continue
            target = Path(os.readlink(path))
            if target.is_absolute():
                raise RuntimeError(f'Unsupported preparation: absolute source symlink: {path}')
            try:
                path.resolve(strict=True).relative_to(source_root)
            except (OSError, ValueError, RuntimeError) as error:
                raise RuntimeError(f'Unsupported preparation: escaping or broken source symlink: {path}') from error


def selected_input_hashes(config_path: Path, config_data: dict, source_root: Path,
                          patch_path: Path | None = None) -> dict[Path, str | None]:
    """Pin authored inputs, including a missing generated source's absence."""
    entries = config_data.get('files') or config_data.get('sim_files') or []
    paths = [config_path]
    if patch_path is not None:
        paths.append(patch_path)
    for entry in entries:
        name = entry if isinstance(entry, str) else entry['file']
        paths.append(source_root / name)
    if 'include_files' in config_data:
        include_files = config_data['include_files']
        if not isinstance(include_files, list):
            raise RuntimeError('Unsupported preparation: include_files must be a list')
        included = set()
        for name in include_files:
            if (not isinstance(name, str) or not name or '\\' in name or '\x00' in name or
                    any(part in ('', '.', '..') for part in name.split('/')) or
                    Path(name).is_absolute()):
                raise RuntimeError(f'Unsupported preparation: invalid include_files path: {name!r}')
            path = source_root / name
            # Resolve no links here: every authored component must identify the
            # same source-root entry that is hashed and later checked.
            current = source_root
            for part in name.split('/'):
                current = current / part
                try:
                    mode = current.lstat().st_mode
                except OSError as error:
                    raise RuntimeError(f'Unsupported preparation: missing include_files path: {path}') from error
                if stat.S_ISLNK(mode):
                    raise RuntimeError(f'Unsupported preparation: symlink include_files path: {path}')
            if not stat.S_ISREG(mode):
                raise RuntimeError(f'Unsupported preparation: nonregular include_files path: {path}')
            canonical = path.resolve(strict=True)
            if canonical in included:
                raise RuntimeError(f'Unsupported preparation: duplicate include_files path: {path}')
            included.add(canonical)
            paths.append(canonical)
    result = {}
    for path in paths:
        canonical = path.resolve()
        if canonical.is_file():
            result[canonical] = hashlib.sha256(canonical.read_bytes()).hexdigest()
        elif not canonical.exists():
            result[canonical] = None
        else:
            raise RuntimeError(f'Unsupported preparation input is not a file: {canonical}')
    return result


def selected_input_path_identities(config_path: Path, config_data: dict,
                                   source_root: Path,
                                   patch_path: Path | None = None) -> dict[Path, Path]:
    """Pin lexical selected paths as well as the targets used for byte hashes."""
    entries = config_data.get('files') or config_data.get('sim_files') or []
    paths = [config_path]
    if patch_path is not None:
        paths.append(patch_path)
    for entry in entries:
        name = entry if isinstance(entry, str) else entry['file']
        paths.append(source_root / name)
    include_files = config_data.get('include_files', [])
    if isinstance(include_files, list):
        for name in include_files:
            if isinstance(name, str):
                paths.append(source_root / name)
    return {path: path.resolve() for path in paths}


def assert_input_path_identities(expected: dict[Path, Path]) -> None:
    for path, target in expected.items():
        if path.resolve() != target:
            raise RuntimeError(f'Selected input path identity changed: {path}')


def assert_input_hashes(expected: dict[Path, str | None]) -> None:
    for path, digest in expected.items():
        try:
            # O_NOFOLLOW binds the read to a regular final file. A link to
            # byte-identical contents is still a changed selected input.
            descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
        except FileNotFoundError:
            if digest is None:
                continue
            raise RuntimeError(f'Canonical preparation input changed: {path}') from None
        except OSError as error:
            raise RuntimeError(f'Canonical preparation input changed: {path}') from error
        with os.fdopen(descriptor, 'rb') as stream:
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                raise RuntimeError(f'Canonical preparation input changed: {path}')
            actual = hashlib.sha256(stream.read()).hexdigest()
        if digest is None or actual != digest:
            raise RuntimeError(f'Canonical preparation input changed: {path}')


def run_isolated_script(script: str, source_root: Path, candidate_output: Path | None = None) -> subprocess.CompletedProcess:
    """Run an authored command with a read-only host and bounded write mounts."""
    backend = shutil.which('bwrap')
    if backend is None:
        raise RuntimeError('Unsupported preparation: bubblewrap isolation backend is unavailable')
    source_root = source_root.resolve(strict=True)
    if candidate_output is not None:
        candidate_output = candidate_output.resolve(strict=True)
    if not Path('/bin/bash').is_file():
        raise RuntimeError('Unsupported preparation: required read-only bash tool mount is unavailable')
    command = [backend, '--ro-bind', '/', '/', '--dev', '/dev',
               '--proc', '/proc', '--tmpfs', '/tmp', '--unshare-all',
               '--die-with-parent', '--bind', str(source_root), str(source_root)]
    if candidate_output is not None:
        command += ['--bind', str(candidate_output), str(candidate_output)]
    command += ['--chdir', str(source_root), '--']
    env = os.environ.copy()
    env.update(HOME='/tmp', TMPDIR='/tmp', XDG_CACHE_HOME='/tmp/.cache')
    # The probe uses precisely the same mounts and runtime as the command.
    try:
        probe = subprocess.run(command + ['/bin/bash', '-c', 'true'], capture_output=True,
                               text=True, check=False, env=env)
    except OSError as error:
        raise RuntimeError(f'Unsupported preparation: bubblewrap isolation unavailable: {error}') from error
    if probe.returncode != 0:
        detail = probe.stderr.strip() or probe.stdout.strip()
        raise RuntimeError(f'Unsupported preparation: bubblewrap isolation failed: {detail}')
    try:
        return subprocess.run(command + ['/bin/bash', '-c', script], capture_output=True,
                              text=True, check=False, env=env)
    except OSError as error:
        raise RuntimeError(f'Unsupported preparation: isolated script runtime unavailable: {error}') from error
