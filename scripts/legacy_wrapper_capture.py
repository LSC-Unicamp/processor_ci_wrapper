"""Read-only capture of the legacy Wrapper validation API command shape.

This module does not run HDL tools or the Wrapper generation path. The
comparison against the pinned five-case baseline is a separate step.
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from unittest import mock

from core.hdl_process import validate_wrapper_simulation


def capture_api_argv(
    case: str,
    source_root: Path,
    wrapper_path: Path,
    ordered_rtl: list[str],
    include_dirs: list[str],
    flags: list[str],
    build_dir: Path,
    *,
    is_vhdl: bool,
) -> list[list[str]]:
    """Capture the commands the existing validation API would invoke.

    Inputs are already selected and ordered by the caller. ``build_dir`` must
    be a disposable directory. An absent selected source is a caller-level
    unavailable condition; this function requires present source/wrapper files.
    """
    files_list = [str(source_root / item) for item in ordered_rtl]
    include_flags = [f'-I{source_root / item}' for item in include_dirs]
    commands: list[list[str]] = []

    def fake_capture(cmd, cwd=None, env=None, timeout=None):
        commands.append(list(map(str, cmd)))
        if cmd[0] == 'verilator':
            marker = build_dir / 'build' / 'Vverification_top'
            marker.parent.mkdir(parents=True, exist_ok=True)
            marker.touch()
        return subprocess.CompletedProcess(cmd, 0, '', '')

    with mock.patch('core.hdl_process._run_capture', side_effect=fake_capture):
        validate_wrapper_simulation(
            case,
            files_list,
            include_flags,
            extra_flags=flags,
            wrapper_path=wrapper_path,
            build_dir=build_dir,
            is_vhdl=is_vhdl,
        )
    return commands
