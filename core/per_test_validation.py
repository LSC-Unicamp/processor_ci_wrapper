"""Opt-in, Wrapper-local isolation for existing simulation results.

This runner preserves each validator result as returned.  In particular, a
signature pass remains a smoke result unless the validator itself promotes it.
"""

from dataclasses import dataclass
from pathlib import Path
import re
from collections.abc import Sequence

from core.hdl_process import validate_wrapper_simulation


_SAFE_ID = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_-]*\Z", re.ASCII)


@dataclass(frozen=True)
class TestCase:
    test_id: str
    memory_file: str | Path
    simulation_cycles: int
    timeout: int
    data_memory_file: str | Path | None = None
    directed_workload: str | None = None


def run_per_test_validation(
    cases: Sequence[TestCase],
    *,
    cpu_name: str,
    files_list: Sequence[str],
    include_flags: Sequence[str],
    wrapper_path: str | Path,
    build_dir: str | Path,
    extra_flags: Sequence[str] = (),
    config_path: str | Path | None = None,
    second_memory: bool = False,
    is_vhdl: bool = False,
    simulation_mode: str = "compatibility",
    vhdl_work_library: str | None = None,
    vhdl_generics: dict[str, object] | None = None,
    vhdl_source_libraries: Sequence[str | None] | None = None,
    vhdl_standard: str | None = None,
) -> dict[str, dict]:
    """Run preflighted cases in deterministic child builds, keyed by test ID.

    The caller supplies the wrapper and backend inputs explicitly.  All case
    validation finishes before the first validator invocation or build mkdir.
    """
    prepared: list[TestCase] = []
    seen: set[str] = set()
    for case in cases:
        if not isinstance(case, TestCase):
            raise TypeError("cases must contain TestCase records")
        if not isinstance(case.test_id, str) or not _SAFE_ID.fullmatch(case.test_id):
            raise ValueError(f"unsafe test id: {case.test_id!r}")
        if case.test_id in seen:
            raise ValueError(f"duplicate test id: {case.test_id!r}")
        seen.add(case.test_id)
        if not isinstance(case.memory_file, (str, Path)) or not Path(case.memory_file).is_file():
            raise ValueError(f"missing memory image for {case.test_id!r}: {case.memory_file!r}")
        if case.data_memory_file is not None and (not second_memory or is_vhdl):
            raise ValueError(
                f"data_memory_file requires second_memory=True and is_vhdl=False "
                f"for {case.test_id!r}"
            )
        if case.data_memory_file is not None and (
            not isinstance(case.data_memory_file, (str, Path))
            or not Path(case.data_memory_file).is_file()
        ):
            raise ValueError(f"missing data image for {case.test_id!r}: {case.data_memory_file!r}")
        if type(case.simulation_cycles) is not int or case.simulation_cycles <= 0:
            raise ValueError(f"simulation_cycles must be positive for {case.test_id!r}")
        if type(case.timeout) is not int or case.timeout <= 0:
            raise ValueError(f"timeout must be positive for {case.test_id!r}")
        prepared.append(case)

    root = Path(build_dir).resolve()
    results: dict[str, dict] = {}
    for case in prepared:
        results[case.test_id] = validate_wrapper_simulation(
            cpu_name=cpu_name,
            files_list=list(files_list),
            include_flags=list(include_flags),
            extra_flags=list(extra_flags),
            wrapper_path=wrapper_path,
            config_path=config_path,
            build_dir=root / case.test_id,
            second_memory=second_memory,
            is_vhdl=is_vhdl,
            simulation_mode=simulation_mode,
            simulation_cycles=case.simulation_cycles,
            timeout=case.timeout,
            memory_file=case.memory_file,
            data_memory_file=case.data_memory_file,
            directed_workload=case.directed_workload,
            vhdl_work_library=vhdl_work_library,
            vhdl_generics=dict(vhdl_generics) if vhdl_generics is not None else None,
            vhdl_source_libraries=(list(vhdl_source_libraries)
                                   if vhdl_source_libraries is not None else None),
            vhdl_standard=vhdl_standard,
        )
    return results
