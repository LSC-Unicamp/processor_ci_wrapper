"""Opt-in, Wrapper-local isolation for existing simulation results.

This runner preserves each validator result as returned.  In particular, a
signature pass remains a smoke result unless the validator itself promotes it.
Each case receives a byte snapshot of its memory images before any case runs.
"""

from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re
from collections.abc import Mapping, Sequence

from core.hdl_process import (EXPECTED_SIGNATURE, _STRICT_FORBIDDEN_CALLER_TOKENS,
                              _strict_forbidden_caller_define, validate_wrapper_simulation)
from core.vhdl_response_oracle import VhdlAckEvent
from core.validation_report import from_legacy_result
from core.contract_json import contract_to_json


_SAFE_ID = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_-]*\Z", re.ASCII)


@dataclass(frozen=True)
class TestCase:
    test_id: str
    memory_file: str | Path
    simulation_cycles: int
    timeout: int
    data_memory_file: str | Path | None = None
    directed_workload: str | None = None
    vhdl_expected_ack_events: tuple[VhdlAckEvent, ...] | None = None
    vhdl_final_write: tuple[int, int] | None = None
    vhdl_completion_on_signature: bool = False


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
    validation_backing: str | None = None,
    is_vhdl: bool = False,
    simulation_mode: str = "compatibility",
    strict_warning_waivers: Mapping[str, str] | None = None,
    strict_define_reviews: Mapping[str, str] | None = None,
    vhdl_work_library: str | None = None,
    vhdl_generics: dict[str, object] | None = None,
    vhdl_source_libraries: Sequence[str | None] | None = None,
    vhdl_standard: str | None = None,
    report_path: str | Path | None = None,
) -> dict[str, dict]:
    """Run preflighted cases in deterministic child builds, keyed by test ID.

    The caller supplies the wrapper and backend inputs explicitly.  All case
    validation finishes before the first validator invocation or build mkdir.
    """
    if strict_warning_waivers is not None and not isinstance(strict_warning_waivers, Mapping):
        raise ValueError("strict_warning_waivers must map exact warning flags to reasons")
    warning_reviews = dict(strict_warning_waivers or {})
    if strict_define_reviews is not None and not isinstance(strict_define_reviews, Mapping):
        raise ValueError('strict_define_reviews must map exact define tokens to reasons')
    define_reviews = dict(strict_define_reviews or {})
    if define_reviews and simulation_mode != 'strict':
        raise ValueError('strict_define_reviews require strict simulation_mode')
    for flag, reason in define_reviews.items():
        if (not isinstance(flag, str) or not isinstance(reason, str) or not reason.strip()
                or not (re.fullmatch(r'-D[A-Za-z_][A-Za-z0-9_]*(?:=[^\s]*)?', flag)
                        or re.fullmatch(r'\+define\+[A-Za-z_][A-Za-z0-9_]*(?:=[^\s+]*)?(?:\+[A-Za-z_][A-Za-z0-9_]*(?:=[^\s+]*)?)*', flag))):
            raise ValueError('strict_define_reviews require exact define tokens and nonempty reasons')
    if warning_reviews and simulation_mode != "strict":
        raise ValueError("strict_warning_waivers require strict simulation_mode")
    for flag, reason in warning_reviews.items():
        if (not isinstance(flag, str) or
                re.fullmatch(r"-Wno-[A-Za-z0-9_-]+", flag) is None or
                flag == "-Wno-fatal" or not isinstance(reason, str) or
                not reason.strip()):
            raise ValueError("strict_warning_waivers require an exact -Wno-* flag and nonempty reason")
    if simulation_mode == "strict":
        for source, flags in (('extra_flags', extra_flags), ('include_flags', include_flags)):
            for flag in flags:
                if flag in _STRICT_FORBIDDEN_CALLER_TOKENS or _strict_forbidden_caller_define(flag):
                    raise ValueError(f'strict simulation_mode forbids {source} token {flag!r}')
        caller_defines = {
            flag for flags in (extra_flags, include_flags) for flag in flags
            if isinstance(flag, str) and (flag.startswith('-D') or flag.startswith('+define+'))
        }
        if caller_defines != define_reviews.keys():
            raise ValueError('strict caller defines require exact per-run reasons')
        caller_waivers = {
            flag for flags in (extra_flags, include_flags) for flag in flags
            if isinstance(flag, str) and flag.startswith("-Wno-")
        }
        if caller_waivers != warning_reviews.keys():
            raise ValueError("strict warning waivers require exact per-run reasons")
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
        if case.data_memory_file is not None and not second_memory:
            raise ValueError(
                f"data_memory_file requires second_memory=True "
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
        if type(case.vhdl_completion_on_signature) is not bool:
            raise ValueError(f"vhdl_completion_on_signature must be bool for {case.test_id!r}")
        directed_vhdl = (case.vhdl_expected_ack_events is not None
                         or case.vhdl_final_write is not None
                         or case.vhdl_completion_on_signature)
        if directed_vhdl:
            if not is_vhdl:
                raise ValueError(f"VHDL directed ACK options require is_vhdl=True for {case.test_id!r}")
            if vhdl_standard not in (None, "08"):
                raise ValueError(f"VHDL directed ACK report requires VHDL 2008 for {case.test_id!r}")
            events = case.vhdl_expected_ack_events
            final = case.vhdl_final_write
            if (not isinstance(events, tuple) or not events
                    or any(not isinstance(event, VhdlAckEvent)
                           or type(event.we) is not bool
                           or any(type(getattr(event, field)) is not int
                                  or not 0 <= getattr(event, field) <= 0xFFFFFFFF
                                  for field in ("addr", "wdata", "rdata"))
                           for event in events)):
                raise ValueError(f"VHDL directed ACK events must be a nonempty tuple of 32-bit VhdlAckEvent records for {case.test_id!r}")
            if (not isinstance(final, tuple) or len(final) != 2
                    or any(type(value) is not int or not 0 <= value <= 0xFFFFFFFF
                           for value in final)):
                raise ValueError(f"VHDL directed ACK report requires a 32-bit final write for {case.test_id!r}")
            if ((final == EXPECTED_SIGNATURE) != case.vhdl_completion_on_signature
                    or not any(event.we and (event.addr, event.wdata) == EXPECTED_SIGNATURE
                               for event in events)
                    or not events[-1].we
                    or (events[-1].addr, events[-1].wdata) != final):
                raise ValueError(f"Expected ACK plan must include signature and end with the selected completion write for {case.test_id!r}")
        prepared.append(case)

    selected_sources: dict[str, str] = {}
    report_target = None
    if report_path is not None:
        if not isinstance(report_path, (str, Path)):
            raise ValueError('report_path must be a path')
        report_target = Path(report_path).resolve()
        if report_target.exists():
            raise ValueError('refusing to replace an existing per-test report')
        for selected in (wrapper_path, *files_list, *((config_path,) if config_path is not None else ())):
            if not isinstance(selected, (str, Path)):
                raise ValueError('per-test report requires explicit source paths')
            path = Path(selected)
            if path.is_symlink() or not path.is_file():
                raise ValueError(f'per-test report source must be a regular file: {path}')
            selected_sources[str(path.resolve())] = hashlib.sha256(path.read_bytes()).hexdigest()

    # Capture the whole batch before the first simulator invocation. Otherwise
    # an earlier case (or a concurrent writer) can change the image used by a
    # later case even though the two build directories are distinct.
    snapshots: list[tuple[TestCase, bytes, bytes | None]] = []
    for case in prepared:
        try:
            instruction = Path(case.memory_file).read_bytes()
            data = (Path(case.data_memory_file).read_bytes()
                    if case.data_memory_file is not None else None)
        except OSError as exc:
            raise ValueError(f"cannot snapshot memory image for {case.test_id!r}: {exc}") from exc
        snapshots.append((case, instruction, data))

    root = Path(build_dir).resolve()
    staged: list[tuple[TestCase, Path, Path | None]] = []
    for case, instruction, data in snapshots:
        child = root / case.test_id
        child.mkdir(parents=True, exist_ok=True)
        instruction_path = child / "instruction.hex"
        instruction_path.write_bytes(instruction)
        data_path = None
        if data is not None:
            data_path = child / "data.hex"
            data_path.write_bytes(data)
        staged.append((case, instruction_path, data_path))

    results: dict[str, dict] = {}
    for case, instruction_path, data_path in staged:
        results[case.test_id] = validate_wrapper_simulation(
            cpu_name=cpu_name,
            files_list=list(files_list),
            include_flags=list(include_flags),
            extra_flags=list(extra_flags),
            wrapper_path=wrapper_path,
            config_path=config_path,
            build_dir=root / case.test_id,
            second_memory=second_memory,
            **({'validation_backing': validation_backing}
               if validation_backing is not None else {}),
            is_vhdl=is_vhdl,
            simulation_mode=simulation_mode,
            **({"strict_warning_waivers": dict(warning_reviews)}
               if strict_warning_waivers is not None else {}),
            **({"strict_define_reviews": dict(define_reviews)}
               if strict_define_reviews is not None else {}),
            simulation_cycles=case.simulation_cycles,
            timeout=case.timeout,
            memory_file=instruction_path,
            data_memory_file=data_path,
            directed_workload=case.directed_workload,
            vhdl_work_library=vhdl_work_library,
            vhdl_generics=dict(vhdl_generics) if vhdl_generics is not None else None,
            vhdl_source_libraries=(list(vhdl_source_libraries)
                                   if vhdl_source_libraries is not None else None),
            vhdl_standard=vhdl_standard,
            vhdl_expected_ack_events=case.vhdl_expected_ack_events,
            vhdl_final_write=case.vhdl_final_write,
            vhdl_completion_on_signature=case.vhdl_completion_on_signature,
        )
    if report_target is not None:
        first_failure = None
        rows = []
        for case, instruction, data in snapshots:
            result = results[case.test_id]
            projected = json.loads(contract_to_json(from_legacy_result(result)))
            if first_failure is None and projected['status_level'] in ('failed', 'unknown'):
                first_failure = {'test_id': case.test_id, 'status_level': projected['status_level'],
                                 'stage': projected['stage'], 'reason': projected['reason']}
            rows.append({
                'test_id': case.test_id,
                'build_dir': str(root / case.test_id),
                'timeout': case.timeout,
                'simulation_cycles': case.simulation_cycles,
                'instruction_sha256': hashlib.sha256(instruction).hexdigest(),
                'data_sha256': hashlib.sha256(data).hexdigest() if data is not None else None,
                'report': projected,
            })
        for selected, expected_hash in selected_sources.items():
            path = Path(selected)
            if path.is_symlink() or not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != expected_hash:
                first_failure = {'test_id': None, 'status_level': 'unknown',
                                 'stage': 'source_recheck', 'reason': f'selected source changed: {selected}'}
                break
        payload = {'schema_version': 'per-test-validation/v1',
                   'simulation_mode': simulation_mode,
                   'selected_source_sha256': selected_sources,
                   'cases': rows, 'first_failure': first_failure}
        report_target.parent.mkdir(parents=True, exist_ok=True)
        with report_target.open('x') as output:
            output.write(json.dumps(payload, sort_keys=True, indent=2) + '\n')
    return results
