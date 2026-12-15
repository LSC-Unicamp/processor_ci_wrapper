import os
import sys
import json
import colorlog
import logging
import argparse
import subprocess
import hashlib
import shutil
import re
import tempfile
import stat
from contextlib import ExitStack, contextmanager
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Mapping
from core import BUILD_DIR
from core.hdl_process import (
    process_verilog,
    process_vhdl,
    simulate_to_check,
    validate_wrapper_simulation,
)
from core.interface_resolve import (
    extract_interface_and_memory_ports,
    connect_interfaces,
    # Accepted strict prompt-selection preflight (929bba9). main.py already
    # reuses private core helpers (_order_sv_files/_order_vhdl_files), so the
    # guard reuses the validator instead of duplicating its predicate.
    _validate_strict_prompt_selection,
)
from core.make_wrapper import generate_instance, generate_instance_vhdl, generate_wrapper
from core.contract_json import contract_to_json
from core.checked_sv_instance import render_checked_sv_instance, _PICO_WB_SHA256
from core.interface_plan import ConnectionPlan, EndpointPolicy, InterfaceSpec, PortSpec
from core.observed_protocol import admit_typed_wishbone_single
from core.verilator_port_evidence import observe_sv_top
from core.validation_report import from_legacy_result
from core.order_files import _order_sv_files, _order_vhdl_files
from core.preparation_isolation import (
    assert_input_hashes, assert_input_path_identities, check_source_links,
    run_isolated_script, selected_input_hashes, selected_input_path_identities,
)
from core.f03x_checked_binding import check_identity as check_f03x_identity, check_binding as check_f03x_binding
from core.neutral_input import resolve_wrapper_inputs, wrapper_validation_stage
from core.typed_vhdl_binding_manifest import load_typed_vhdl_binding_manifest
from core.typed_vhdl_binding_consumer import consume_typed_vhdl_binding, TypedBindingReceipt
from core.cv32e40s_overlay_profile import check_cv32e40s_overlay_profile
from core.source_tree_integrity import (snapshot_source_tree, assert_source_tree,
                                        selected_source_tree_paths, copy_verified_source_tree)

DEFAULT_CONFIG_PATH = '/eda/processor_ci/config'
PROCESSOR_CI_PATH = os.getenv('PROCESSOR_CI_PATH', '/eda/processor_ci')

# Reviewed RV-Bench AHB record/phase wrappers. An explicit per-run selection
# uses exactly these bytes; flat 2.0 configs are neither edited nor inferred.
PINNED_VHDL_OVERLAYS = {
    'NOEL-V': ('noelvcpu', '5161452a768ab89d7dd0f40dd8cc58c1d4de25a6f9a2b8550df8c5d32696223f'),
    'ReonV': ('leon3x', '683165194278937536243472230e7be329207cac294f1fb19c0b19c9f2dab4e0'),
    'F03x': ('klessydra_f0_3th_core', 'a7c6dec66126748d8a3a04d40edb3768ff78ac998d38037cd25f9f298a71a575'),
}
PINNED_SV_OVERLAYS = {
    'ibex': ('ibex_top', '7b2949d92a9ac19205d7c7cdadfd95b787eca1ed9796a3c0d447378661194627'),
    'cv32e40s': ('cv32e40s_core', 'a956e7efae78fbc3b01716d5e10f610453136d50b512b73fa6c2f06ff3d17a20'),
}
GHDL_LATCHES_COMPAT_TOPS = {
    'F03x': 'klessydra_f0_3th_core',
    'T02x': 'klessydra_t0_2th_core',
}


@dataclass(frozen=True)
class TypedSVDirectSelection:
    """Explicit inputs for the bounded, public SV Wishbone direct route."""

    roles: Mapping[str, str]
    wrapper_spec: InterfaceSpec
    plan: ConnectionPlan
    expected_source_sha256: str
    parameter_overrides: Mapping[str, int] | None = None
    endpoint_policy: EndpointPolicy | None = None


@dataclass(frozen=True)
class VexRiscvDualSimulationSelection:
    """Explicit simulation-only inputs for one pinned VexRiscv Dual route."""

    stage: str
    sink_policy: str
    core_quiescence_input: str
    data_quiescence_input: str


_TYPED_SV_SINGLE_WRAPPER_SPEC = InterfaceSpec(
    'interface-spec/v1', 'wishbone-classic', (
        PortSpec('clk_core', 'input', 1, 'clock'),
        PortSpec('rst_core', 'input', 1, 'reset'),
        PortSpec('core_cyc', 'output', 1, 'unified'),
        PortSpec('core_stb', 'output', 1, 'unified'),
        PortSpec('core_we', 'output', 1, 'unified'),
        PortSpec('core_sel', 'output', 4, 'unified'),
        PortSpec('core_addr', 'output', 32, 'unified'),
        PortSpec('core_data_out', 'output', 32, 'unified'),
        PortSpec('core_ack', 'input', 1, 'unified'),
        PortSpec('core_data_in', 'input', 32, 'unified'),
    ),
)


def _ghdl_compatible_flags(
    flags: list[str], processor: str, top: str, enabled: bool,
) -> list[str]:
    if not enabled:
        return list(flags)
    if GHDL_LATCHES_COMPAT_TOPS.get(processor) != top:
        raise ValueError(f'No reviewed GHDL --latches compatibility for {processor!r} top {top!r}')
    if flags.count('--latches') != 1:
        raise ValueError('Reviewed GHDL compatibility requires exactly one --latches flag')
    return [flag for flag in flags if flag != '--latches']


def _ghdl_pipelined_generic(
    flags: list[str], processor: str, top: str, enabled: bool,
) -> tuple[list[str], dict[str, bool] | None]:
    if not enabled:
        return list(flags), None
    if GHDL_LATCHES_COMPAT_TOPS.get(processor) != top:
        raise ValueError(f'No reviewed GHDL pipelined generic for {processor!r} top {top!r}')
    if flags.count('-DPIPELINED_WISHBONE') != 1:
        raise ValueError('Reviewed GHDL generic translation requires exactly one -DPIPELINED_WISHBONE')
    return [flag for flag in flags if flag != '-DPIPELINED_WISHBONE'], {'PIPELINED_WISHBONE': True}


def _require_pipelined_vhdl_generic(wrapper: Path) -> None:
    text = wrapper.read_text(encoding='utf-8')
    if not re.search(r'\bentity\s+processorci_top\s+is\b', text, re.IGNORECASE) or \
            not re.search(r'\bPIPELINED_WISHBONE\s*:\s*boolean\b', text, re.IGNORECASE):
        raise ValueError(f'Selected VHDL wrapper lacks boolean PIPELINED_WISHBONE generic: {wrapper}')


def _checked_vhdl_overlay(path: str | None, processor: str, top: str) -> Path | None:
    if path is None:
        return None
    expected = PINNED_VHDL_OVERLAYS.get(processor)
    if expected is None or top != expected[0]:
        raise ValueError(f'No pinned VHDL overlay for {processor!r} top {top!r}')
    selected = Path(path).resolve(strict=True)
    if not selected.is_file():
        raise ValueError(f'VHDL overlay is not a file: {selected}')
    digest = hashlib.sha256(selected.read_bytes()).hexdigest()
    if digest != expected[1]:
        raise ValueError(f'Pinned VHDL overlay SHA-256 mismatch for {processor}: {digest}')
    return selected


def _checked_sv_overlay(path: str | None, processor: str, top: str) -> Path | None:
    if path is None:
        return None
    expected = PINNED_SV_OVERLAYS.get(processor)
    if expected is None or top != expected[0]:
        raise ValueError(f'No pinned SV overlay for {processor!r} top {top!r}')
    selected = Path(path).resolve(strict=True)
    if not selected.is_file():
        raise ValueError(f'SV overlay is not a file: {selected}')
    digest = hashlib.sha256(selected.read_bytes()).hexdigest()
    if digest != expected[1]:
        raise ValueError(f'Pinned SV overlay SHA-256 mismatch for {processor}: {digest}')
    return selected


def _checked_overlay_request_path_count(overlay: Path, *, is_vhdl: bool) -> int:
    """Count external request endpoints in an already SHA-pinned overlay."""
    text = overlay.read_text(encoding='utf-8')
    pattern = (r'\bentity\s+processorci_top\s+is\b.*?\bport\s*\((.*)\)\s*;'
               r'\s*end\s+entity\s+processorci_top\b'
               if is_vhdl else r'\bmodule\s+processorci_top\s*\((.*?)\)\s*;')
    match = re.search(pattern, text, re.I | re.S)
    if match is None:
        raise ValueError('Pinned overlay lacks processorci_top external ports')
    header = match[1]
    def direction(name: str) -> str | None:
        if is_vhdl:
            match = re.search(rf'\b{re.escape(name)}\s*:\s*(in|out)\b', header, re.I)
            return match[1].lower() if match else None
        match = re.search(rf'\b(input|output)\s+(?:logic|wire)?\s*'
                          rf'(?:\[[^]]+\]\s*)?{re.escape(name)}\b', header, re.I)
        return {'input': 'in', 'output': 'out'}.get(match[1].lower()) if match else None
    core = {'core_cyc': 'out', 'core_stb': 'out', 'core_addr': 'out',
            'core_data_in': 'in', 'core_ack': 'in'}
    data = {'data_mem_cyc': 'out', 'data_mem_stb': 'out',
            'data_mem_addr': 'out', 'data_mem_data_in': 'in', 'data_mem_ack': 'in'}
    if any(direction(name) != expected for name, expected in core.items()):
        raise ValueError('Pinned overlay lacks a complete primary request endpoint')
    selected_data = tuple(direction(name) for name in data)
    if any(selected_data) and not all(selected_data):
        raise ValueError('Pinned overlay has an incomplete second request endpoint')
    if any(actual != expected for actual, expected in zip(selected_data, data.values())
           if actual is not None):
        raise ValueError('Pinned overlay second request endpoint direction differs')
    count = 2 if all(selected_data) else 1
    if not is_vhdl and (r'`define ENABLE_SECOND_MEMORY' in text) != (count == 2):
        raise ValueError('Pinned overlay second-path define conflicts with external ports')
    return count


def _checked_typed_request_path_count(port_map: Mapping[str, str]) -> int:
    """Require the selected typed source map to bind both external roles."""
    roles = {str(name).casefold(): value for name, value in port_map.items()}
    expected = {
        'instr_req_o': 'core_cyc', 'instr_addr_o': 'core_addr_raw',
        'instr_rdata_i': 'core_data_in_mux',
        'data_req_o': 'data_mem_cyc', 'data_addr_o': 'data_mem_addr',
        'data_rdata_i': 'data_mem_data_in_mux',
    }
    if any(roles.get(name) != value for name, value in expected.items()):
        raise ValueError('Typed source binding lacks checked instruction/data request paths')
    return 2


def _check_overlay_request_path_metadata(config_data: dict, *, is_vhdl: bool,
                                         count: int) -> None:
    """Reject an authored topology that contradicts pinned wrapper ports."""
    key = 'interface' if is_vhdl or 'interface_sv' not in config_data else 'interface_sv'
    selected = config_data.get(key)
    if isinstance(selected, dict) and 'memory_interface' in selected:
        if selected['memory_interface'] not in ('Single', 'Dual') or (
                (selected['memory_interface'] == 'Dual') != (count == 2)):
            raise ValueError('Authored interface topology conflicts with pinned overlay request paths')


def _vhdl_without_comments(text: str) -> str:
    """Remove VHDL line comments without treating quoted text as comments."""
    result = []
    index = 0
    while index < len(text):
        if text[index] == '"':
            start = index
            index += 1
            while index < len(text):
                if text[index] == '"':
                    index += 1
                    if index < len(text) and text[index] == '"':
                        index += 1
                    else:
                        break
                else:
                    index += 1
            result.append(text[start:index])
        elif text[index] == "'" and index + 2 < len(text) and text[index + 2] == "'":
            result.append(text[index:index + 3])
            index += 3
        elif text.startswith('--', index):
            while index < len(text) and text[index] != '\n':
                index += 1
            result.append(' ')
        else:
            result.append(text[index])
            index += 1
    return ''.join(result)


def _vhdl_expression_tokens(expression: str) -> tuple[str, ...]:
    """Normalize only the lexical expression subset used by direct maps."""
    tokens = []
    pattern = re.compile(r'[A-Za-z_][A-Za-z0-9_]*|[0-9]+|\'(?:[^\']|\'\')*\'|'
                         r'"(?:[^"]|"")*"|=>|[(),.+*/-]')
    index = 0
    depth = 0
    while index < len(expression):
        if expression[index].isspace():
            index += 1
            continue
        match = pattern.match(expression, index)
        if match is None:
            raise ValueError(f'Unsupported typed VHDL port expression: {expression!r}')
        token = match.group()
        if token == '(':
            depth += 1
        elif token == ')':
            depth -= 1
            if depth < 0:
                raise ValueError(f'Unbalanced typed VHDL port expression: {expression!r}')
        elif token == '=>' and depth == 0:
            raise ValueError(f'Ambiguous typed VHDL port expression: {expression!r}')
        tokens.append(token if token[0] in ('\'', '"') else token.lower())
        index = match.end()
    if depth != 0:
        raise ValueError(f'Unbalanced typed VHDL port expression: {expression!r}')
    if not tokens:
        raise ValueError('Empty typed VHDL port expression')
    return tuple(tokens)


def _check_typed_overlay_port_map(wrapper: Path, expected: Mapping[str, str]) -> None:
    """Check one direct u_processor named map against the immutable receipt."""
    text = _vhdl_without_comments(wrapper.read_text(encoding='utf-8'))
    instances = list(re.finditer(r'\bu_processor\s*:', text, re.I))
    maps = list(re.finditer(r'\bport\s+map\s*\(', text, re.I))
    if len(instances) != 1 or len(maps) != 1:
        raise ValueError('Typed VHDL overlay requires one direct u_processor port map')
    head = text[instances[0].start():maps[0].start()]
    if not re.fullmatch(r'u_processor\s*:\s*(?:entity\s+)?'
                        r'(?:[A-Za-z_][A-Za-z0-9_]*\.)?[A-Za-z_][A-Za-z0-9_]*\s*',
                        head, re.I):
        raise ValueError('Unsupported typed VHDL u_processor instantiation')
    start = maps[0].end()
    depth = 1
    entries = []
    entry_start = start
    index = start
    while index < len(text):
        if text[index] == '"':
            index += 1
            while index < len(text):
                if text[index] == '"':
                    index += 1
                    if index < len(text) and text[index] == '"':
                        index += 1
                    else:
                        break
                else:
                    index += 1
            continue
        if text[index] == "'" and index + 2 < len(text) and text[index + 2] == "'":
            index += 3
            continue
        if text[index] == '(':
            depth += 1
        elif text[index] == ')':
            depth -= 1
            if depth == 0:
                entries.append(text[entry_start:index])
                break
        elif text[index] == ',' and depth == 1:
            entries.append(text[entry_start:index])
            entry_start = index + 1
        index += 1
    if depth != 0 or not re.match(r'\s*;', text[index + 1:]):
        raise ValueError('Malformed typed VHDL u_processor port map')
    actual = {}
    for entry in entries:
        match = re.fullmatch(r'\s*([A-Za-z_][A-Za-z0-9_]*)\s*=>\s*(.*?)\s*', entry, re.S)
        if match is None:
            raise ValueError(f'Unsupported positional or ambiguous typed VHDL port association: {entry!r}')
        name = match[1].lower()
        if name in actual:
            raise ValueError(f'Duplicate typed VHDL port association: {match[1]}')
        actual[name] = _vhdl_expression_tokens(match[2])
    wanted = {name.lower(): _vhdl_expression_tokens(value) for name, value in expected.items()}
    if actual != wanted:
        for name in dict.fromkeys([*wanted, *actual]):
            if actual.get(name) != wanted.get(name):
                raise ValueError(f'Typed VHDL port association mismatch: {name}')


def _resolve_patch_path(config_dir: Path, patch_file: str) -> Path:
    requested = Path(patch_file)
    if not requested.is_absolute() and '..' in requested.parts:
        raise ValueError(f'Configured relative patch path escapes its roots: {patch_file}')
    candidates = [requested] if requested.is_absolute() else [
        config_dir.parent / 'comments' / requested,
        config_dir.parent / requested,
        config_dir / requested,
    ]
    for candidate in candidates:
        if candidate.is_file():
            return candidate.resolve()
    # RV-Bench flat configs live in <bench>/config/cores while their authored
    # overlay patches are rooted at <bench>/overlay. Keep this fallback narrow
    # so unrelated config directories retain their existing lookup behavior.
    if (not requested.is_absolute() and config_dir.name == 'cores' and
            config_dir.parent.name == 'config' and
            requested.parts[:2] == ('overlay', '_repos')):
        bench_root = config_dir.parent.parent.resolve()
        candidate = bench_root / requested
        candidates.append(candidate)
        if candidate.is_file():
            resolved = candidate.resolve()
            if not resolved.is_relative_to(bench_root / 'overlay'):
                raise ValueError(f'Configured patch path escapes RV-Bench overlay: {patch_file}')
            return resolved
    searched = ', '.join(str(candidate) for candidate in candidates)
    raise RuntimeError(f'Configured patch not found: {patch_file} (searched: {searched})')


def _git_apply(repo_path: Path, *arguments: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ['git', 'apply', *arguments],
        cwd=repo_path,
        capture_output=True,
        text=True,
        check=False,
    )


@contextmanager
def temporary_config_patch(config_data: dict, config_dir: Path, processor_path: Path):
    """Apply a config patch for wrapper generation and restore the checkout."""
    patch_file = str(config_data.get('patch', '')).strip()
    if not patch_file:
        yield
        return

    patch_path = _resolve_patch_path(config_dir, patch_file)
    patch_subdir = str(config_data.get('patch_subdir', '')).strip()
    repo_root = processor_path.resolve()
    patch_repo = (repo_root / patch_subdir).resolve()
    try:
        patch_repo.relative_to(repo_root)
    except ValueError as error:
        raise RuntimeError(
            f'Configured patch_subdir escapes the processor repository: {patch_subdir!r}'
        ) from error
    if not patch_repo.is_dir() or not (patch_repo / '.git').exists():
        raise RuntimeError(f'Patch target is not a Git work tree: {patch_repo}')

    forward = _git_apply(patch_repo, '--check', '--binary', str(patch_path))
    applied_here = False
    if forward.returncode == 0:
        applied = _git_apply(patch_repo, '--binary', str(patch_path))
        if applied.returncode != 0:
            raise RuntimeError(
                f'Failed to apply configured patch {patch_path}: '
                f'{applied.stderr.strip() or applied.stdout.strip()}'
            )
        applied_here = True
        logging.info('Temporarily applied configured patch: %s', patch_path)
    else:
        reverse = _git_apply(
            patch_repo, '--reverse', '--check', '--binary', str(patch_path)
        )
        if reverse.returncode != 0:
            forward_error = forward.stderr.strip() or forward.stdout.strip()
            reverse_error = reverse.stderr.strip() or reverse.stdout.strip()
            raise RuntimeError(
                f'Configured patch cannot be applied or reversed: {patch_path}. '
                f'Forward check: {forward_error}. Reverse check: {reverse_error}'
            )
        logging.info('Configured patch is already applied: %s', patch_path)

    try:
        yield
    finally:
        if applied_here:
            restored = _git_apply(
                patch_repo, '--reverse', '--binary', str(patch_path)
            )
            if restored.returncode != 0:
                raise RuntimeError(
                    f'Failed to restore repository after wrapper generation: '
                    f'{restored.stderr.strip() or restored.stdout.strip()}'
                )
            logging.info('Restored processor repository after wrapper generation.')


def detect_hdl_type(files: list[str]) -> str:
    """
    Detect if the project is VHDL or Verilog based on file extensions.
    Returns 'vhdl' or 'verilog'.
    """
    has_vhdl = any(f.endswith(('.vhd', '.vhdl')) for f in files)
    has_verilog = any(f.endswith(('.sv', '.v', '.vh')) for f in files)
    
    # If both types present, VHDL takes precedence (as it's the conversion target)
    if has_vhdl:
        return 'vhdl'
    elif has_verilog:
        return 'verilog'
    else:
        return 'verilog'  # default


def _legacy_source_entry(entry: str | dict) -> tuple[str, str | None]:
    """Read a flat-config source entry without changing its authored form."""
    if isinstance(entry, str):
        return entry, None
    if not isinstance(entry, dict) or not isinstance(entry.get('file'), str):
        raise ValueError(f'Invalid Wrapper source entry: {entry!r}')
    library = entry.get('library')
    if library is not None and (not isinstance(library, str) or not library):
        raise ValueError(f'Invalid VHDL source library: {library!r}')
    if not entry['file'].lower().endswith(('.vhd', '.vhdl')):
        raise ValueError('Library-tagged source entries require VHDL files')
    return entry['file'], library


def run_config_pre_script(config_data: dict, processor_path: Path,
                          candidate_output: Path | None = None) -> None:
    """Run an optional repository preparation command before reading HDL files."""
    pre_script = str(config_data.get('pre_script', '')).strip()
    if not pre_script:
        return

    logging.info('Running configured pre-script: %s', pre_script)
    result = run_isolated_script(pre_script, processor_path, candidate_output)
    if result.returncode != 0:
        details = result.stderr.strip() or result.stdout.strip()
        raise RuntimeError(
            f'Configured pre-script failed with status {result.returncode}: '
            f'{pre_script}. {details}'
        )


def _regular_validation_input_digest(path: Path, description: str) -> str:
    """Hash a regular validation input without following its final symlink."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
        with os.fdopen(fd, 'rb') as file:
            if not stat.S_ISREG(os.fstat(file.fileno()).st_mode):
                raise RuntimeError(f'{description} is not a regular file: {path}')
            return hashlib.sha256(file.read()).hexdigest()
    except OSError as exc:
        raise RuntimeError(f'{description} is missing or not a regular file: {path}') from exc


def _regular_validation_source_digest(source: Path) -> str:
    """Hash an extant regular validation unit without following a final symlink."""
    return _regular_validation_input_digest(source, 'Resolved validation RTL source')


def _regular_candidate_digest(candidate: Path) -> str:
    """Hash staged wrapper bytes without accepting a final symlink."""
    try:
        fd = os.open(candidate, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
        with os.fdopen(fd, 'rb') as file:
            if not stat.S_ISREG(os.fstat(file.fileno()).st_mode):
                raise RuntimeError(f'Staged wrapper candidate is not a regular file: {candidate}')
            return hashlib.sha256(file.read()).hexdigest()
    except OSError as exc:
        raise RuntimeError(f'Staged wrapper candidate is missing or not a regular file: {candidate}') from exc


def _regular_existing_wrapper_digest(wrapper: Path) -> str:
    """Hash an existing validation wrapper without following a final symlink."""
    try:
        fd = os.open(wrapper, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
        with os.fdopen(fd, 'rb') as file:
            if not stat.S_ISREG(os.fstat(file.fileno()).st_mode):
                raise RuntimeError(f'Validation wrapper is not a regular file: {wrapper}')
            return hashlib.sha256(file.read()).hexdigest()
    except OSError as exc:
        raise RuntimeError(f'Validation wrapper is missing or not a regular file: {wrapper}') from exc


def _validate_staged_wrapper(candidate: Path, snapshots: dict[Path, str] | None,
                             *args, **kwargs) -> None:
    """Bind the candidate bytes seen by a public validator to promotion."""
    if snapshots is None:
        simulate_to_check(*args, **kwargs)
        return
    before = _regular_candidate_digest(candidate)
    simulate_to_check(*args, **kwargs)
    if _regular_candidate_digest(candidate) != before:
        raise RuntimeError(f'Staged wrapper candidate changed during validation: {candidate}')
    snapshots[candidate] = before


def _validate_neutral_generated_candidate(job, *, candidate: Path,
                                          source_root: Path, processor: str,
                                          output: str, simulation_files: list[str],
                                          second_memory: bool,
                                          snapshots: dict[Path, str] | None) -> dict:
    """Execute one staged candidate under its resolved validation job."""
    from core.neutral_validation import plan_neutral_validation, snapshot_include_dirs
    from core.hdl_process import capture_validation_commands

    inputs, receipt = plan_neutral_validation(job, source_root=source_root,
                                              wrapper=candidate)
    if (inputs['rtl_file'] != simulation_files or
            inputs['second_memory'] != second_memory):
        raise ValueError('neutral generation source or memory topology differs from rendered wrapper')
    before = _regular_candidate_digest(candidate)
    is_vhdl = candidate.suffix.lower() in {'.vhd', '.vhdl'}
    generic_map = job.raw.get('integration_wrapper_vhdl_generics') or None
    source_libraries = inputs['vhdl_source_library']
    if is_vhdl and source_libraries and all(name == 'work' for name in source_libraries):
        # The resolver expresses implicit work assignments explicitly. For
        # this generation route they are the legacy combined import job.
        source_libraries = None
    with capture_validation_commands() as commands:
        verdict = validate_wrapper_simulation(
            cpu_name=processor, files_list=inputs['rtl_file'],
            include_flags=[f'-I{path}' for path in inputs['include_dir'] or []],
            extra_flags=inputs['extra_flag'], wrapper_path=candidate,
            output_dir=output, build_dir=Path(output) / 'neutral-build',
            second_memory=inputs['second_memory'], is_vhdl=is_vhdl,
            simulation_cycles=inputs['simulation_cycles'], timeout=inputs['timeout'],
            memory_file=inputs['memory_file'], data_memory_file=inputs['data_memory_file'],
            simulation_mode=inputs['simulation_mode'],
            **({'vhdl_standard': inputs['vhdl_standard'],
                'vhdl_work_library': inputs['vhdl_work_library'],
                'vhdl_source_libraries': source_libraries,
                'vhdl_generics': generic_map} if is_vhdl else {}),
        )
    if (_regular_candidate_digest(candidate) != before or
            snapshot_include_dirs(receipt['include_dirs']) != receipt['include_tree']):
        raise RuntimeError('neutral generation candidate or include tree changed during validation')
    if verdict.get('status') != 'pass':
        raise RuntimeError('neutral generation staged validation failed: '
                           f"{verdict.get('status')} / {verdict.get('stage')}: "
                           f"{str(verdict.get('reason', ''))[:300]}")
    if snapshots is not None:
        snapshots[candidate] = before
    return receipt | {
        'schema': 'wrapper-neutral-generation/v1',
        'commands': commands,
        'validation': {key: verdict.get(key) for key in
                       ('status', 'stage', 'signature_found', 'smoke_only')},
    }


def _validate_selected_adapter_candidate(candidate: Path, *, family: str,
                                         is_vhdl: bool,
                                         source_files: tuple[Path, ...]) -> dict:
    """Run the selected family's bounded executable check on staged bytes."""
    validators = {
        'ahb_single': ('core.ahb_single_staged_validation',
                       'validate_staged_ahb_single'),
        'axi4lite_single': ('core.axi4lite_single_staged_validation',
                            'validate_staged_axi4lite_single'),
        'simple_axi4_single': ('core.simple_axi4_single_staged_validation',
                               'validate_staged_simple_axi4_single'),
    }
    if family not in validators:
        raise ValueError(f'Unsupported selected adapter validation: {family}')
    import importlib
    module_name, function_name = validators[family]
    validator = getattr(importlib.import_module(module_name), function_name)
    before = _regular_candidate_digest(candidate)
    verdict = validator(candidate, candidate.parent / 'selected-validation',
                        is_vhdl=is_vhdl, source_files=source_files)
    if _regular_candidate_digest(candidate) != before:
        raise RuntimeError('Selected adapter candidate changed during validation')
    return verdict


def _strict_preflight_output_is_vhdl(config_data: dict,
                                     override_hdl_type: bool) -> bool:
    """Mirror the deterministic HDL-type selection of ``_build_wrapper``.

    Used only by the opt-in strict-bus-type preflight in ``build_wrapper``;
    the generation route itself keeps its original detection path. Mirrors:
    ``override_hdl_type`` forces SystemVerilog, otherwise the selected
    sources decide with ``detect_hdl_type``.
    """
    if override_hdl_type:
        return False
    selected_entries = (config_data.get('files') or config_data.get('sim_files')
                        or [])
    files = [_legacy_source_entry(entry)[0] for entry in selected_entries]
    return detect_hdl_type(files) == 'vhdl'


def _preflight_strict_bus_authored_interface(config_data: dict,
                                             override_hdl_type: bool) -> None:
    """Reject unsupported authored interface metadata before any staging.

    Opt-in strict prompt-selection preflight for the generation route. When
    the flat config authors interface metadata under the same
    ``interface``/``interface_sv`` selection ``_build_wrapper`` would make,
    validate it before source preparation, staging, model prompts and wrapper
    generation. Missing or empty metadata still routes to model extraction;
    a partial or malformed authored value fails here rather than silently
    replacing the authored selection with model output.
    """
    is_vhdl = _strict_preflight_output_is_vhdl(config_data, override_hdl_type)
    interface_info = (
        config_data.get('interface_sv', config_data.get('interface'))
        if not is_vhdl else config_data.get('interface')
    )
    if interface_info is None or interface_info == {}:
        return
    _validate_strict_prompt_selection(interface_info)


def _preflight_decoupled_write_opt_in(config_data: dict,
                                     override_hdl_type: bool,
                                     generated_route: bool) -> bool:
    """Select only an authored, complete supported AXI-Lite opt-in."""
    key = 'decoupled_write_opt_in'
    profile_key = 'axi4lite_capability_profile'
    profile = 'lite32-serial-okay-cancel-v1'
    if key in config_data:
        raise ValueError(f'{key} must be inside the selected interface')
    if profile_key in config_data:
        raise ValueError(f'{profile_key} must be inside the selected interface')
    is_vhdl = _strict_preflight_output_is_vhdl(config_data, override_hdl_type)
    selected_key = 'interface' if is_vhdl or 'interface_sv' not in config_data else 'interface_sv'
    other_key = 'interface_sv' if selected_key == 'interface' else 'interface'
    other = config_data.get(other_key)
    if isinstance(other, dict):
        for authored_key in (key, profile_key):
            if authored_key in other:
                raise ValueError(f'{authored_key} in unselected {other_key} is ambiguous')
    selected = config_data.get(selected_key)
    if not isinstance(selected, dict) or key not in selected:
        if isinstance(selected, dict) and profile_key in selected:
            raise ValueError(f'{profile_key} requires {key}=true')
        return False
    value = selected[key]
    if type(value) is not bool:
        raise ValueError(f'{key} must be a JSON Boolean')
    if not value and profile_key in selected:
        raise ValueError(f'{profile_key} requires {key}=true')
    if not {'bus_type', 'memory_interface'}.issubset(selected):
        raise ValueError(f'{key} requires complete authored interface metadata')
    if selected['bus_type'] != 'AXI-Lite' or selected['memory_interface'] not in ('Single', 'Dual'):
        raise ValueError(f'{key} requires AXI-Lite Single or Dual interface')
    if not generated_route:
        raise ValueError(f'{key} is unsupported for overlay or typed routes')
    if profile_key in selected:
        if type(selected[profile_key]) is not str or selected[profile_key] != profile or not value:
            raise ValueError(f'{profile_key} requires exact {profile} with {key}=true')
    if value:
        # A legacy true selection may omit the named profile, but it must not
        # assert behavior that the selected adapter cannot provide.
        unsupported = {'beats', 'max_beats', 'awlen', 'arlen', 'wlast', 'rlast',
                       'data_width', 'addr_width', 'id_width', 'max_outstanding',
                       'w_before_aw', 'read_write_overlap', 'uncanceled_late_ack',
                       'unaligned', 'error_response'}
        conflicts = sorted(name for name in selected
                           if name.casefold() in unsupported)
        if conflicts:
            raise ValueError(f'{key} conflicts with authored capability {conflicts[0]}')
    return value


def _preflight_ahb_single_opt_in(config_data: dict,
                                 override_hdl_type: bool,
                                 generated_route: bool) -> bool:
    """Select only an authored 32-bit NONSEQ SINGLE AHB subset."""
    key = 'ahb_single_opt_in'
    profile_key = 'ahb_capability_profile'
    profile = 'ahb32-nonseq-single-okay-v1'
    if key in config_data or profile_key in config_data:
        raise ValueError(f'{key} and {profile_key} belong in the selected interface')
    is_vhdl = _strict_preflight_output_is_vhdl(config_data, override_hdl_type)
    selected_key = 'interface' if is_vhdl or 'interface_sv' not in config_data else 'interface_sv'
    other_key = 'interface_sv' if selected_key == 'interface' else 'interface'
    other = config_data.get(other_key)
    if isinstance(other, dict) and (key in other or profile_key in other):
        raise ValueError(f'{key} in unselected {other_key} is ambiguous')
    selected = config_data.get(selected_key)
    if not isinstance(selected, dict) or key not in selected:
        if isinstance(selected, dict) and profile_key in selected:
            raise ValueError(f'{profile_key} requires {key}=true')
        return False
    value = selected[key]
    if type(value) is not bool:
        raise ValueError(f'{key} must be a JSON Boolean')
    if not value:
        if profile_key in selected:
            raise ValueError(f'{profile_key} requires {key}=true')
        return False
    if (selected.get('bus_type') != 'AHB' or
            selected.get('memory_interface') != 'Single' or
            type(selected.get(profile_key)) is not str or
            selected[profile_key] != profile or override_hdl_type or
            not generated_route):
        raise ValueError(f'{key} requires generated AHB Single and exact {profile}')
    unsupported = {'beats', 'max_beats', 'burst', 'hburst', 'seq', 'busy',
                   'data_width', 'addr_width', 'hresp', 'error_response',
                   'unaligned', 'max_outstanding', 'uncanceled_late_ack'}
    conflicts = sorted(name for name in selected if name.casefold() in unsupported)
    if conflicts:
        raise ValueError(f'{profile_key} conflicts with {conflicts[0]}')
    return True


def _preflight_accepted_handshake_opt_in(config_data: dict,
                                         override_hdl_type: bool,
                                         generated_route: bool) -> bool:
    """Select the explicitly declared simple, one-beat AXI4 subset."""
    key = 'accepted_handshake_opt_in'
    profile_key = 'axi4_capability_profile'
    profile = 'simple32-id4-onebeat-okay-v1'
    # These authored requests cannot be implemented by the simple adapter.
    # Its 32-bit and four-bit ID port checks are enforced separately against
    # the selected Processor source, not inferred from metadata here.
    incompatible_capabilities = {'beats', 'max_beats', 'awlen', 'arlen',
                                 'bresp', 'rresp', 'unaligned'}
    if key in config_data:
        raise ValueError(f'{key} must be inside the selected interface')
    if profile_key in config_data:
        raise ValueError(f'{profile_key} must be inside the selected interface')
    is_vhdl = _strict_preflight_output_is_vhdl(config_data, override_hdl_type)
    selected_key = 'interface' if is_vhdl or 'interface_sv' not in config_data else 'interface_sv'
    other_key = 'interface_sv' if selected_key == 'interface' else 'interface'
    other = config_data.get(other_key)
    if isinstance(other, dict):
        for authored_key in (key, profile_key):
            if authored_key in other:
                raise ValueError(f'{authored_key} in unselected {other_key} is ambiguous')
    selected = config_data.get(selected_key)
    if not isinstance(selected, dict) or key not in selected:
        if isinstance(selected, dict) and profile_key in selected:
            raise ValueError(f'{profile_key} requires {key}=true')
        return False
    value = selected[key]
    if type(value) is not bool:
        raise ValueError(f'{key} must be a JSON Boolean')
    if not value and profile_key in selected:
        raise ValueError(f'{profile_key} requires {key}=true')
    if not {'bus_type', 'memory_interface'}.issubset(selected):
        raise ValueError(f'{key} requires complete authored interface metadata')
    if (selected['bus_type'] != 'AXI' or
            selected['memory_interface'] not in ('Single', 'Dual') or
            override_hdl_type):
        raise ValueError(
            f'{key} requires SV or VHDL AXI Single or Dual without HDL override')
    if not generated_route:
        raise ValueError(f'{key} is unsupported for overlay or typed routes')
    if value:
        if selected.get(profile_key) != profile or type(selected.get(profile_key)) is not str:
            raise ValueError(f'{profile_key} requires exact {profile}')
        conflicts = sorted(
            authored_key for authored_key in selected
            if authored_key != profile_key and (
                authored_key.casefold() in incompatible_capabilities or
                authored_key.casefold().startswith('axi4_') or
                authored_key.casefold().endswith('width') or
                any(token in authored_key.casefold()
                    for token in ('burst', 'last', 'error')))
        )
        if conflicts:
            raise ValueError(f'{profile_key} conflicts with authored capability {conflicts[0]}')
    return value


def _preflight_vhdl_axi4_dual_source(config_data: dict, processor_path: str,
                                      selected: bool) -> None:
    """Require the exact bundled VHDL adapter in a selected Dual compile set."""
    if not selected or _strict_preflight_output_is_vhdl(config_data, False) is False:
        return
    interface = config_data.get('interface')
    if not isinstance(interface, dict) or interface.get('memory_interface') != 'Dual':
        return
    adapter = Path(__file__).resolve().parent / 'internal/axi4_to_wishbone.vhd'
    pinned_sha = '138585911aab4a9e51264c3b1d563243e984f48ce4b87d37a0ff3e06a7e8c551'
    if adapter.is_symlink() or not adapter.is_file() or (
            hashlib.sha256(adapter.read_bytes()).hexdigest() != pinned_sha):
        raise ValueError('selected VHDL AXI Dual adapter source changed')
    root = Path(processor_path).resolve()
    paths = []
    for entry in config_data.get('files') or config_data.get('sim_files') or ():
        raw, _library = _legacy_source_entry(entry)
        path = Path(raw)
        if not path.is_absolute():
            path = root / path
        if path.is_symlink():
            raise ValueError('selected VHDL AXI Dual source symlink is unsupported')
        paths.append(path.resolve())
    if paths.count(adapter.resolve()) != 1:
        raise ValueError('selected VHDL AXI Dual requires exactly one pinned adapter source')


def _preflight_t02x_readonly_instruction_opt_in(config_data: dict,
                                                 processor: str,
                                                 processor_path: str,
                                                 override_hdl_type: bool,
                                                 generated_route: bool) -> bool:
    """Select the pinned T02x read-only instruction output policy explicitly."""
    key = 't02x_readonly_instruction_opt_in'
    if key in config_data:
        raise ValueError(f'{key} must be inside the selected interface')
    is_vhdl = _strict_preflight_output_is_vhdl(config_data, override_hdl_type)
    selected_key = 'interface' if is_vhdl or 'interface_sv' not in config_data else 'interface_sv'
    other_key = 'interface_sv' if selected_key == 'interface' else 'interface'
    other = config_data.get(other_key)
    if isinstance(other, dict) and key in other:
        raise ValueError(f'{key} in unselected {other_key} is ambiguous')
    selected = config_data.get(selected_key)
    if not isinstance(selected, dict) or key not in selected:
        return False
    value = selected[key]
    if type(value) is not bool:
        raise ValueError(f'{key} must be a JSON Boolean')
    if not value:
        return False
    if (not generated_route or not is_vhdl or processor != 'T02x' or
            selected.get('bus_type') != 'Custom' or
            selected.get('memory_interface') != 'Dual' or
            config_data.get('top_module') != 'klessydra_t0_2th_core'):
        raise ValueError(f'{key} requires generated VHDL T02x Custom Dual')
    expected_files = (
        'klessydra-t0-2th/PKG_RiscV_Klessydra_thread_parameters.vhd',
        'klessydra-t0-2th/PKG_RiscV_Klessydra.vhd',
        'klessydra-t0-2th/STR-Klessydra_top.vhd',
        'klessydra-t0-2th/RTL-Processing_Pipeline.vhd',
        'klessydra-t0-2th/RTL-Program_Counter_unit.vhd',
        'klessydra-t0-2th/RTL-CSR_Unit.vhd',
        'klessydra-t0-2th/RTL-Debug_Unit.vhd',
    )
    if tuple(config_data.get('files', ())) != expected_files:
        raise ValueError(f'{key} requires the pinned T02x source inventory')
    source_hashes = (
        'dc23359f8416d8767b54756a63fb011909449ec9c8bce3447cfa6c63f6a5a4c4',
        '8950c817c056c90f3b92ff0fe71c2c3b9e1994e626e101c3b01ed9c008978021',
        'db9d10b8f1a12f98bc56684f76ae0f7c7c1ff6ac5d4e7c40ba9697ea28f11263',
        '16ed7730874a1e7d7da9ec445fd83e382e7ff39eb146053f5b0b14456271b133',
        'd4920b230b2b94cd4bbed6ee0bd49b3fda119258abfde5ef63340aef7f8c1d4b',
        '11ad5e737b9c33d1ee3ab7881bdf04e646d3597d094d592ac4269fc078be52c5',
        '1b8bab4f4176164b9327939af378d443cc0b9800d01605d0e50c7e98c8c40987',
    )
    for relative, expected_hash in zip(expected_files, source_hashes):
        source = Path(processor_path) / relative
        if (not source.is_file() or
                hashlib.sha256(source.read_bytes()).hexdigest() != expected_hash):
            raise ValueError(f'{key} requires pinned T02x source: {relative}')
    connections = config_data.get('connections')
    if not isinstance(connections, dict) or any(
            name not in connections or connections[name] is not None
            for name in ('core_we', 'core_sel', 'core_data_out')):
        raise ValueError(f'{key} requires present-null instruction outputs')
    if connections.get('clock_en_i') != "1'b1":
        raise ValueError(f'{key} requires authored clock_en_i constant')
    if connections.get('fetch_enable_i') != "1'b1":
        raise ValueError(f'{key} requires authored fetch_enable_i constant')
    expected_roles = {
        'core_cyc': 'instr_req_o', 'core_stb': 'instr_req_o',
        'core_addr': 'instr_addr_o', 'core_data_in': 'instr_rdata_i',
        'core_ack': 'instr_rvalid_i',
        'data_mem_cyc': 'data_req_o', 'data_mem_stb': 'data_req_o',
        'data_mem_we': 'data_we_o', 'data_mem_sel': 'data_be_o',
        'data_mem_addr': 'data_addr_o', 'data_mem_data_out': 'data_wdata_o',
        'data_mem_data_in': 'data_rdata_i', 'data_mem_ack': 'data_rvalid_i',
        'instr_gnt_i': '(core_cyc)', 'data_gnt_i': '(data_mem_cyc)',
    }
    if any(connections.get(name) != port for name, port in expected_roles.items()):
        raise ValueError(f'{key} requires the pinned instruction/data roles')
    from core.t02x_semantic_admission import ROLE_GROUPS, admit_selected_t02x_semantics
    protocol = admit_selected_t02x_semantics(
        Path(processor_path), expected_files, source_hashes,
        config_data.get('generic_map'))
    if protocol != 'native/custom':
        raise ValueError(f'{key} requires admitted native/custom T02x CPU semantics')
    from core.pinned_vhdl_split_topology import admit_selected_split_roles
    receipt = admit_selected_split_roles(
        'T02x', protocol, tuple(ROLE_GROUPS['instruction']),
        tuple(ROLE_GROUPS['data']), config_data.get('two_memory'),
    )
    if receipt.status != 'observed_split_roles':
        raise ValueError(f'{key} requires admitted split-role topology: {receipt.reason}')
    return True


def _build_typed_sv_direct_wrapper(
    config: str, processor: str, processor_path: str, output: str,
    selection: TypedSVDirectSelection, *, validate_staged: bool = False,
    p4b_profile: str | None = None,
) -> dict | None:
    """Generate one explicit SV Wishbone Single candidate without model inference."""
    if not isinstance(processor, str) or re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', processor) is None:
        raise ValueError('typed_sv_direct requires a simple processor name')
    if not isinstance(selection, TypedSVDirectSelection):
        raise ValueError('typed_sv_direct requires a TypedSVDirectSelection')
    if selection.wrapper_spec != _TYPED_SV_SINGLE_WRAPPER_SPEC:
        raise ValueError('typed_sv_direct requires the exact Wishbone Single wrapper port spec')
    if not isinstance(selection.roles, Mapping):
        raise ValueError('typed_sv_direct roles must be an explicit mapping')
    roles = dict(selection.roles)
    if any(not isinstance(name, str) or not isinstance(role, str)
           for name, role in roles.items()):
        raise ValueError('typed_sv_direct roles must contain string names and roles')
    if not isinstance(selection.plan, ConnectionPlan):
        raise ValueError('typed_sv_direct requires a ConnectionPlan')
    if (not isinstance(selection.expected_source_sha256, str) or
            re.fullmatch(r'[0-9a-f]{64}', selection.expected_source_sha256) is None):
        raise ValueError('typed_sv_direct requires a lowercase source SHA-256 pin')

    config_path = Path(config).resolve() / f'{processor}.json'
    config_bytes = config_path.read_bytes()
    def unique_config_keys(pairs: list[tuple[str, object]]) -> dict:
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f'typed_sv_direct duplicate config key: {key}')
            result[key] = value
        return result

    config_data = json.loads(config_bytes.decode('utf-8'),
                             object_pairs_hook=unique_config_keys)
    if (not isinstance(config_data, dict) or
            set(config_data) != {'files', 'top_module', 'interface'} or
            config_data['interface'] != {'bus_type': 'Wishbone',
                                         'memory_interface': 'Single'}):
        raise ValueError('typed_sv_direct requires an unprepared Wishbone Single config')
    files = config_data['files']
    top = config_data['top_module']
    pinned_pico = (top == 'picorv32_wb' and
                   selection.expected_source_sha256 == _PICO_WB_SHA256)
    if p4b_profile is not None:
        from core.p4b_generation_profile import PICO_SINGLE
        if p4b_profile != PICO_SINGLE or not pinned_pico or not validate_staged:
            raise ValueError('P4-B profile requires pinned PicoRV32, staged validation '
                             'and the supported 32-bit Single harness profile')
    if (not isinstance(files, list) or len(files) != 1 or
            not isinstance(files[0], str) or
            not (files[0].endswith('.sv') or (pinned_pico and files[0].endswith('.v'))) or
            not isinstance(top, str) or re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', top) is None):
        raise ValueError('typed_sv_direct requires one selected SV source and a named top')
    if pinned_pico:
        if not isinstance(selection.parameter_overrides, Mapping) or not isinstance(
                selection.endpoint_policy, EndpointPolicy):
            raise ValueError('typed_sv_direct pinned PicoRV32 requires explicit parameters and endpoint policy')
        selected_parameters = dict(selection.parameter_overrides)
    elif selection.parameter_overrides is not None or selection.endpoint_policy is not None:
        raise ValueError('typed_sv_direct parameters and endpoint policy require pinned PicoRV32')
    else:
        selected_parameters = None
    source_root = Path(processor_path).resolve(strict=True)
    selected_source = source_root / files[0]
    source = selected_source.resolve(strict=True)
    if (not source.is_relative_to(source_root) or not source.is_file() or
            selected_source.is_symlink()):
        raise ValueError('typed_sv_direct source must be a regular file inside the source root')
    source_bytes = source.read_bytes()
    if re.search(rb'`[ \t]*include\b', source_bytes, re.IGNORECASE):
        raise ValueError('typed_sv_direct rejects include directives in its one-file profile')
    if hashlib.sha256(source_bytes).hexdigest() != selection.expected_source_sha256:
        raise ValueError('typed_sv_direct source SHA-256 pin mismatch')
    observed_ports = observe_sv_top((source,), top, protocol='unclassified',
                                    parameter_overrides=selected_parameters)
    admission = admit_typed_wishbone_single(
        observed_ports, roles, legacy_two_memory=False,
    )
    if (admission.status != 'admitted' or
            observed_ports.source_hashes != ((str(source), selection.expected_source_sha256),)):
        raise ValueError(f'typed_sv_direct protocol/topology admission failed: '
                         f'{admission.status}: {admission.reason}')

    output_dir = Path(output).resolve()
    output_dir.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.wrapper-typed-sv-',
                                     dir=output_dir.parent) as staging:
        checked = render_checked_sv_instance(
            source, top, roles=roles, wrapper_spec=selection.wrapper_spec,
            plan=selection.plan,
            expected_source_sha256=selection.expected_source_sha256,
            parameter_overrides=selected_parameters,
            endpoint_policy=selection.endpoint_policy,
        )
        if checked.assignments or checked.declarations:
            raise ValueError('typed_sv_direct rejects implicit assignments or declarations')
        generate_wrapper(processor, checked.instance, 'Wishbone', False, staging,
                         '', '', is_vhdl=False)
        candidate = Path(staging) / f'{processor}.sv'
        candidate_digest = _regular_candidate_digest(candidate)
        lint = subprocess.run(
            ['verilator', '--lint-only', '--top-module', 'processorci_top',
             '-DSIMULATION', *(['-Wno-fatal'] if pinned_pico else []),
             str(source), str(candidate)],
            capture_output=True, text=True, timeout=120,
        )
        if lint.returncode:
            raise ValueError(f'typed_sv_direct Verilator lint failed: {lint.stderr[:1200]}')
        if validate_staged:
            def assert_staged_inputs() -> None:
                if _regular_candidate_digest(candidate) != candidate_digest:
                    raise RuntimeError('typed_sv_direct candidate changed during validation')
                if hashlib.sha256(config_path.read_bytes()).digest() != hashlib.sha256(config_bytes).digest():
                    raise RuntimeError('typed_sv_direct config changed during validation')
                if (selected_source.is_symlink() or not selected_source.is_file() or
                        selected_source.resolve(strict=True) != source or
                        hashlib.sha256(source.read_bytes()).hexdigest() != selection.expected_source_sha256):
                    raise RuntimeError('typed_sv_direct source changed during validation')

            assert_staged_inputs()
            try:
                verdict = validate_wrapper_simulation(
                    processor, [str(source)], [], wrapper_path=candidate,
                    build_dir=Path(staging) / 'build', simulation_cycles=256,
                    timeout=120,
                    **({'validation_backing': 'single_shared'}
                       if p4b_profile is not None else {}),
                )
            finally:
                assert_staged_inputs()
            if (verdict.get('status') != 'pass' or verdict.get('stage') != 'runtime'
                    or verdict.get('signature_found') is not True):
                raise RuntimeError(
                    'typed_sv_direct staged validation failed: '
                    f"{verdict.get('status')} / {verdict.get('stage')}: "
                    f"{str(verdict.get('reason', ''))[:300]}"
                )
        else:
            if _regular_candidate_digest(candidate) != candidate_digest:
                raise RuntimeError('typed_sv_direct candidate changed during lint')
            if hashlib.sha256(config_path.read_bytes()).digest() != hashlib.sha256(config_bytes).digest():
                raise RuntimeError('typed_sv_direct config changed before promotion')
            if hashlib.sha256(source.read_bytes()).hexdigest() != selection.expected_source_sha256:
                raise RuntimeError('typed_sv_direct source changed before promotion')
        profile = None
        if p4b_profile is not None:
            from core.p4b_generation_profile import admit_pico_single_profile
            profile = admit_pico_single_profile(
                p4b_profile, source_sha256=selection.expected_source_sha256,
                config_sha256=hashlib.sha256(config_bytes).hexdigest(),
                plan_sha256=hashlib.sha256(contract_to_json(selection.plan)).hexdigest(),
                candidate_sha256=candidate_digest,
                harness=verdict.get('validation_machine_profile'),
            )
        output_dir.mkdir(parents=True, exist_ok=True)
        os.replace(candidate, output_dir / candidate.name)
        if profile is not None:
            if _regular_existing_wrapper_digest(output_dir / candidate.name) != candidate_digest:
                raise RuntimeError('P4-B promoted candidate differs from machine profile')
            return profile.projection()
    return None


def _build_vexriscv_dual_simulation_wrapper(
    config: str, processor: str, processor_path: str, output: str,
    selection: VexRiscvDualSimulationSelection,
    validate_staged: bool = False,
    p4b_profile: str | None = None,
) -> dict | None:
    """Select only the exact pinned simulation candidate, without preparation."""
    from core import vexriscv_dual_admission as vex_pin
    from core.vexriscv_dual_protocol import classify_pinned_vexriscv_dual
    from core.vexriscv_dual_direct_plan import build_pinned_vexriscv_dual_direct_plan
    from core.vexriscv_dual_selected_renderer import render_selected_vexriscv_dual_simulation
    if p4b_profile is not None:
        from core.p4b_generation_profile import VEX_DUAL
        if p4b_profile != VEX_DUAL or not validate_staged:
            raise ValueError('P4-B Vex profile requires the supported 32-bit Dual '
                             'independent-sink profile and staged validation')

    if (type(selection) is not VexRiscvDualSimulationSelection or
            selection.stage != 'SIMULATION' or
            selection.sink_policy != 'error-free-sink-v1' or
            selection.core_quiescence_input != 'core_sink_quiesced_i' or
            selection.data_quiescence_input != 'data_mem_sink_quiesced_i'):
        raise ValueError('VexRiscv Dual requires SIMULATION, exact error-free sink policy '
                         'and both explicit quiescence input names')
    if (processor != 'VexRiscv' or
            Path(config).resolve() / 'VexRiscv.json' != vex_pin._CONFIG or
            Path(processor_path).resolve() != vex_pin._CHECKOUT):
        raise ValueError('VexRiscv Dual requires the pinned config, top and source checkout')
    if hashlib.sha256(vex_pin._CONFIG.read_bytes()).hexdigest() != vex_pin._CONFIG_SHA256:
        raise ValueError('VexRiscv Dual config or selected top differs')

    saved = Path(__file__).resolve().parent / 'core/data/p2a-vex-top-observation-2026-12-14.json'
    def checked_render() -> tuple[str, object]:
        top = vex_pin.admit_pinned_vexriscv_dual(
            vex_pin._CONFIG, vex_pin._CHECKOUT, saved, vex_pin.pinned_vexriscv_roles())
        protocol = classify_pinned_vexriscv_dual(
            vex_pin._CONFIG, vex_pin._CHECKOUT, saved)
        plan = build_pinned_vexriscv_dual_direct_plan(
            top, protocol, interrupt_policy='interrupts-low-v1',
            error_policy=selection.sink_policy,
            burst_policy='linear-cti-bte-per-beat-v1')
        return (render_selected_vexriscv_dual_simulation(
            plan, sink_policy=selection.sink_policy), plan)

    text, plan = checked_render()  # All source, tool, plan and endpoint pins precede staging.
    output_dir = Path(output).resolve()
    if output_dir.is_relative_to(vex_pin._CHECKOUT):
        raise ValueError('VexRiscv Dual output must be outside the pinned source checkout')
    output_dir.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.wrapper-vex-simulation-',
                                     dir=output_dir.parent) as staging:
        candidate = Path(staging) / 'VexRiscv.sv'
        candidate.write_text(text)
        digest = _regular_candidate_digest(candidate)
        verdict = None
        if validate_staged:
            from core.vexriscv_dual_staged_validation import validate_staged_vexriscv_dual
            verdict = validate_staged_vexriscv_dual(candidate, Path(staging) / 'validation')
        if checked_render() != (text, plan) or _regular_candidate_digest(candidate) != digest:
            raise RuntimeError('VexRiscv Dual selected source or candidate changed before promotion')
        profile = None
        if p4b_profile is not None:
            from core.p4b_generation_profile import admit_vex_dual_profile
            plan_sha256 = hashlib.sha256(json.dumps(
                asdict(plan), sort_keys=True, separators=(',', ':')).encode()).hexdigest()
            profile = admit_vex_dual_profile(
                p4b_profile, source_sha256=plan.source_sha256,
                config_sha256=vex_pin._CONFIG_SHA256,
                plan_sha256=plan_sha256, candidate_sha256=digest,
                plan=plan, staged_verdict=verdict,
            )
        output_dir.mkdir(parents=True, exist_ok=True)
        os.replace(candidate, output_dir / candidate.name)
        if profile is not None:
            if _regular_existing_wrapper_digest(output_dir / candidate.name) != digest:
                raise RuntimeError('P4-B promoted Vex candidate differs from machine profile')
            return profile.projection()
    return None


def build_wrapper(
    config: str,
    processor: str,
    context: int,
    model: str | None,
    processor_path: str,
    output: str,
    convert: bool,
    format: bool,
    override_hdl_type: bool = False,
    vhdl_overlay: str | None = None,
    sv_overlay: str | None = None,
    ghdl_omit_verilator_latches: bool = False,
    ghdl_pipelined_wishbone_generic: bool = False,
    f03x_checked_binding: bool = False,
    typed_vhdl_binding: str | None = None,
    neutral_core_config: str | None = None,
    neutral_generation: bool = False,
    strict_bus_type: bool = False,
    strict_mapping: bool = False,
    expected_wrapper_sha256: str | None = None,
    source_tree_integrity: bool = False,
    t02x_bundled_sink_contract: bool = False,
    typed_sv_direct: TypedSVDirectSelection | None = None,
    typed_sv_direct_validate: bool = False,
    require_selected_p2b_binding: bool = False,
    vexriscv_dual_simulation: VexRiscvDualSimulationSelection | None = None,
    vexriscv_dual_validate: bool = False,
    selected_adapter_validate: bool = False,
    p4b_profile: str | None = None,
) -> dict | None:
    if type(selected_adapter_validate) is not bool:
        raise ValueError('selected_adapter_validate must be a Boolean')
    if type(vexriscv_dual_validate) is not bool:
        raise ValueError('vexriscv_dual_validate must be a Boolean')
    if vexriscv_dual_validate and vexriscv_dual_simulation is None:
        raise ValueError('vexriscv_dual_validate requires VexRiscv Dual selection')
    if type(require_selected_p2b_binding) is not bool:
        raise ValueError('require_selected_p2b_binding must be a Boolean')
    if vexriscv_dual_simulation is not None:
        if (convert or format or override_hdl_type or vhdl_overlay is not None or
                sv_overlay is not None or ghdl_omit_verilator_latches or
                ghdl_pipelined_wishbone_generic or f03x_checked_binding or
                typed_vhdl_binding is not None or neutral_core_config is not None or
                neutral_generation or
                strict_bus_type or strict_mapping or expected_wrapper_sha256 is not None or
                source_tree_integrity or t02x_bundled_sink_contract or
                typed_sv_direct is not None or typed_sv_direct_validate or
                selected_adapter_validate):
            raise ValueError('VexRiscv Dual simulation conflicts with other generation selections')
        return _build_vexriscv_dual_simulation_wrapper(
            config, processor, processor_path, output, vexriscv_dual_simulation,
            validate_staged=vexriscv_dual_validate, p4b_profile=p4b_profile)
    if type(typed_sv_direct_validate) is not bool:
        raise ValueError('typed_sv_direct_validate must be a Boolean')
    if typed_sv_direct_validate and typed_sv_direct is None:
        raise ValueError('typed_sv_direct_validate requires typed_sv_direct selection')
    if typed_sv_direct is not None:
        if (convert or format or override_hdl_type or vhdl_overlay is not None or
                sv_overlay is not None or ghdl_omit_verilator_latches or
                ghdl_pipelined_wishbone_generic or f03x_checked_binding or
                typed_vhdl_binding is not None or neutral_core_config is not None or
                neutral_generation or
                strict_bus_type or strict_mapping or
                expected_wrapper_sha256 is not None or source_tree_integrity or
                t02x_bundled_sink_contract or require_selected_p2b_binding or
                selected_adapter_validate):
            raise ValueError('typed_sv_direct conflicts with other generation selections')
        return _build_typed_sv_direct_wrapper(
            config, processor, processor_path, output, typed_sv_direct,
            validate_staged=typed_sv_direct_validate, p4b_profile=p4b_profile)
    if p4b_profile is not None and not selected_adapter_validate:
        raise ValueError('P4-B requested profile or width conversion is unsupported for this route')
    typed_route = typed_vhdl_binding is not None or (neutral_core_config is not None and
                                                     not neutral_generation)
    if neutral_generation and (not neutral_core_config or
            (sv_overlay is not None and processor != 'ibex') or
            convert or format or override_hdl_type or f03x_checked_binding or
            source_tree_integrity or selected_adapter_validate or
            p4b_profile is not None or vexriscv_dual_simulation is not None or
            typed_sv_direct is not None or
            ((typed_vhdl_binding is None) != (vhdl_overlay is None))):
        raise ValueError('neutral generation requires a matched generated SV or typed VHDL route')
    if expected_wrapper_sha256 is not None:
        if (not isinstance(expected_wrapper_sha256, str) or
                re.fullmatch(r'[0-9a-f]{64}', expected_wrapper_sha256) is None):
            raise ValueError('expected_wrapper_sha256 requires exactly 64 lowercase hexadecimal characters')
        if (typed_route or vhdl_overlay is not None or sv_overlay is not None or
                f03x_checked_binding):
            raise ValueError('expected_wrapper_sha256 applies only to legacy generated candidates')
    if strict_mapping and (typed_route or vhdl_overlay is not None or
                           sv_overlay is not None or f03x_checked_binding):
        raise ValueError(
            '--strict-mapping applies only to the legacy nonadapter '
            'SystemVerilog route'
        )
    if strict_bus_type and (typed_route or vhdl_overlay is not None or
                            sv_overlay is not None or f03x_checked_binding):
        # Fail closed: the strict guard classifies prompt-selected model
        # routes only. Pinned overlay and typed checked routes render
        # selected artifacts without any interface prompt, so they are not
        # prompt-selected and the combined flag is rejected instead.
        raise ValueError(
            '--strict-bus-type guards the model-generated route only; pinned '
            'overlay and typed checked routes are not prompt-selected'
        )
    if typed_route and (not typed_vhdl_binding or not neutral_core_config or not vhdl_overlay):
        raise ValueError('Typed VHDL binding requires manifest, neutral core config and --vhdl-overlay')
    if typed_route and (f03x_checked_binding or ghdl_pipelined_wishbone_generic or
                        sv_overlay or override_hdl_type):
        raise ValueError('Typed VHDL binding conflicts with legacy binding or output flags')
    config_dir = Path(config).resolve()
    config_path = config_dir / f'{processor}.json'
    with open(config_path, 'rb') as file:
        config_bytes = file.read()
    config_data = json.loads(config_bytes.decode('utf-8'))
    parsed_config_digest = hashlib.sha256(config_bytes).hexdigest()
    neutral_generation_job = None
    neutral_generation_projection = None
    neutral_generation_pins = None
    neutral_include_tree = None
    neutral_include_paths = None
    if neutral_generation:
        from core.neutral_generation import (admit_neutral_sv_generation,
                                             admit_neutral_ibex_overlay)
        from core.neutral_validation import snapshot_include_dirs
        neutral_path = Path(neutral_core_config)
        neutral_sha = _regular_validation_input_digest(neutral_path, 'Neutral generation config')
        neutral_path = neutral_path.resolve(strict=True)
        selected_root = Path(processor_path).resolve(strict=True)
        revision = subprocess.run(
            ['git', 'rev-parse', 'HEAD'], cwd=selected_root, capture_output=True,
            text=True, check=True, timeout=10,
        ).stdout.strip()
        frontend = 'ghdl' if typed_route or processor == 'neorv32' else 'verilator'
        version_line = subprocess.run(
            [frontend, '--version'], capture_output=True, text=True,
            check=True, timeout=10,
        ).stdout.splitlines()[0]
        version_match = re.search(r'\b\d+\.\d+(?:\.\d+)?\b', version_line)
        if version_match is None:
            raise ValueError(f'Cannot parse {frontend} version: {version_line}')
        frontend_name = shutil.which(frontend)
        if frontend_name is None:
            raise ValueError(f'{frontend} is unavailable on PATH')
        frontend_path = Path(frontend_name).resolve(strict=True)
        frontend_sha = _regular_validation_input_digest(frontend_path, 'Neutral generation frontend')
        neutral_generation_job, neutral_generation_projection = resolve_wrapper_inputs(
            neutral_path, stage=wrapper_validation_stage(neutral_path), source_root=selected_root,
            source_revision=revision, catalog=None, defaults={},
            frontend=frontend, frontend_version=version_match.group(),
        )
        if sv_overlay is not None:
            admit_neutral_ibex_overlay(
                neutral_generation_job, neutral_generation_projection,
                config_data, json.loads(neutral_path.read_bytes()))
        elif processor == 'neorv32' and not typed_route:
            from core.neutral_generation import admit_neutral_neorv32_generation
            admit_neutral_neorv32_generation(
                neutral_generation_job, neutral_generation_projection, config_data)
        elif not typed_route:
            admit_neutral_sv_generation(neutral_generation_job, neutral_generation_projection,
                                        config_data, processor)
        elif (neutral_generation_job.raw['rtl_files'] !=
              [entry['file'] if isinstance(entry, dict) else entry
               for entry in config_data.get('files', [])]):
            raise ValueError('neutral typed VHDL source selection differs from flat metadata')
        neutral_generation_pins = {neutral_path: neutral_sha,
                                   frontend_path: frontend_sha}
        for source in neutral_generation_job.raw['rtl_files']:
            selected_source = selected_root / source
            neutral_generation_pins[selected_source] = _regular_validation_input_digest(
                selected_source, 'Neutral generation source')
        if sv_overlay is not None:
            selected_overlay = Path(sv_overlay)
            neutral_generation_pins[selected_overlay] = _regular_validation_input_digest(
                selected_overlay, 'Neutral generation overlay')
        neutral_include_paths = [
            str(selected_root / item) for item in neutral_generation_projection['include_dirs']]
        neutral_include_tree = snapshot_include_dirs(neutral_include_paths)
        assert_input_hashes(neutral_generation_pins)

    if type(source_tree_integrity) is not bool:
        raise ValueError('source_tree_integrity must be a Boolean')
    if source_tree_integrity and (typed_route or vhdl_overlay is not None or
            sv_overlay is not None or f03x_checked_binding or
            override_hdl_type or
            _strict_preflight_output_is_vhdl(config_data, override_hdl_type) or
            config_data.get('patch') or config_data.get('pre_script')):
        raise ValueError('source_tree_integrity supports only unprepared generated SV sources')

    if sv_overlay is not None and processor == 'cv32e40s':
        selected = _checked_sv_overlay(sv_overlay, processor, config_data.get('top_module'))
        check_cv32e40s_overlay_profile(config_path, Path(processor_path).resolve(), selected)

    decoupled_write_opt_in = _preflight_decoupled_write_opt_in(
        config_data, override_hdl_type,
        not (typed_route or vhdl_overlay is not None or sv_overlay is not None
             or f03x_checked_binding),
    )
    axi4lite_named_single = False
    axi4lite_named_dual = False
    if decoupled_write_opt_in:
        selected_is_vhdl = _strict_preflight_output_is_vhdl(config_data, override_hdl_type)
        selected_interface = (config_data.get('interface') if selected_is_vhdl or
                              'interface_sv' not in config_data else config_data.get('interface_sv'))
        axi4lite_named_dual = (
            selected_interface.get('memory_interface') == 'Dual' and
            selected_interface.get('axi4lite_capability_profile') ==
            'lite32-serial-okay-cancel-v1')
        axi4lite_named_single = (
            selected_interface.get('memory_interface') == 'Single' and
            selected_interface.get('axi4lite_capability_profile') ==
            'lite32-serial-okay-cancel-v1')
        if axi4lite_named_single:
            from core.axi4lite_selected_observation import observe_selected_axi4lite_single
            axi4lite_admission = observe_selected_axi4lite_single(
                config_data, Path(processor_path), is_vhdl=selected_is_vhdl)
            if axi4lite_admission.status != 'admitted':
                raise ValueError('AXI4-Lite Single selected-top admission failed: '
                                 + axi4lite_admission.reason)
        if (selected_interface.get('memory_interface') == 'Dual' and
                selected_interface.get('axi4lite_capability_profile') == 'lite32-serial-okay-cancel-v1'):
            from core.axi4lite_dual_selected_observation import observe_selected_axi4lite_dual
            dual_admission = observe_selected_axi4lite_dual(
                config_data, Path(processor_path), is_vhdl=selected_is_vhdl)
            if dual_admission.status != 'admitted':
                raise ValueError('AXI4-Lite Dual selected-top admission failed: '
                                 + dual_admission.reason)
    accepted_handshake_opt_in = _preflight_accepted_handshake_opt_in(
        config_data, override_hdl_type,
        not (typed_route or vhdl_overlay is not None or sv_overlay is not None
             or f03x_checked_binding),
    )
    simple_axi4_named_single = False
    simple_axi4_named_dual = False
    if accepted_handshake_opt_in:
        simple_is_vhdl = _strict_preflight_output_is_vhdl(config_data, override_hdl_type)
        simple_interface = (config_data.get('interface') if simple_is_vhdl or
                            'interface_sv' not in config_data else config_data.get('interface_sv'))
        simple_axi4_named_dual = (
            simple_interface.get('memory_interface') == 'Dual' and
            simple_interface.get('axi4_capability_profile') ==
            'simple32-id4-onebeat-okay-v1')
        simple_axi4_named_single = (
            simple_interface.get('memory_interface') == 'Single' and
            simple_interface.get('axi4_capability_profile') ==
            'simple32-id4-onebeat-okay-v1')
        if simple_interface.get('memory_interface') == 'Single':
            from core.simple_axi4_selected_observation import observe_selected_simple_axi4
            simple_admission = observe_selected_simple_axi4(
                config_data, Path(processor_path), is_vhdl=simple_is_vhdl)
            if simple_admission.status != 'admitted':
                raise ValueError('Simple AXI4 Single selected-top admission failed: '
                                 + simple_admission.reason)
        if simple_interface.get('memory_interface') == 'Dual':
            from core.simple_axi4_dual_selected_observation import observe_selected_simple_axi4_dual
            dual_admission = observe_selected_simple_axi4_dual(
                config_data, Path(processor_path), is_vhdl=simple_is_vhdl)
            if dual_admission.status != 'admitted':
                raise ValueError('Simple AXI4 Dual selected-top admission failed: '
                                 + dual_admission.reason)
    if require_selected_p2b_binding and not (
            axi4lite_named_single or axi4lite_named_dual or
            simple_axi4_named_single or simple_axi4_named_dual):
        raise ValueError(
            'require_selected_p2b_binding requires an admitted named '
            'AXI4-Lite or simple AXI4 selected profile')
    ahb_single_opt_in = _preflight_ahb_single_opt_in(
        config_data, override_hdl_type,
        not (typed_route or vhdl_overlay is not None or sv_overlay is not None
             or f03x_checked_binding),
    )
    if ahb_single_opt_in:
        from core.ahb_selected_observation import observe_selected_ahb_single
        ahb_admission = observe_selected_ahb_single(
            config_data, Path(processor_path),
            is_vhdl=_strict_preflight_output_is_vhdl(config_data, override_hdl_type),
        )
        if ahb_admission.status != 'admitted':
            raise ValueError(f'AHB Single selected-top admission failed: {ahb_admission.reason}')
    selected_adapter_family = None
    if selected_adapter_validate:
        if (typed_route or vhdl_overlay is not None or sv_overlay is not None or
                f03x_checked_binding):
            raise ValueError('selected_adapter_validate requires generated selected adapter')
        families = (
            ('ahb_single', ahb_single_opt_in),
            ('axi4lite_single', axi4lite_named_single),
            ('simple_axi4_single', simple_axi4_named_single),
        )
        selected = [name for name, enabled in families if enabled]
        if len(selected) != 1:
            raise ValueError('selected_adapter_validate requires one named AHB, AXI4-Lite '
                             'or simple AXI4 Single profile')
        selected_adapter_family = selected[0]
    if p4b_profile is not None:
        from core.p4b_generation_profile import (
            reject_authored_single_machine_assumptions,
            selected_single_profile_id,
        )
        if (selected_adapter_family is None or
                p4b_profile != selected_single_profile_id(
                    selected_adapter_family,
                    _strict_preflight_output_is_vhdl(config_data, override_hdl_type))):
            raise ValueError('P4-B requested profile or width conversion is unsupported for this route')
        reject_authored_single_machine_assumptions(config_data, selected_adapter_family)
    _preflight_vhdl_axi4_dual_source(
        config_data, processor_path, accepted_handshake_opt_in)
    t02x_readonly_instruction_opt_in = _preflight_t02x_readonly_instruction_opt_in(
        config_data, processor, processor_path, override_hdl_type,
        not (typed_route or vhdl_overlay is not None or sv_overlay is not None
             or f03x_checked_binding),
    )
    if type(t02x_bundled_sink_contract) is not bool:
        raise ValueError('t02x_bundled_sink_contract must be a Boolean')
    if t02x_bundled_sink_contract and not t02x_readonly_instruction_opt_in:
        raise ValueError('T02x bundled sink contract requires selected read-only T02x generation')
    from core.neorv32_record_binding import preflight as preflight_neorv32_record
    neorv32_record_binding_opt_in = preflight_neorv32_record(
        config_data, processor, Path(processor_path),
        is_vhdl=_strict_preflight_output_is_vhdl(config_data, override_hdl_type),
        generated_route=not (typed_route or vhdl_overlay is not None or
                             sv_overlay is not None or f03x_checked_binding),
    )
    if strict_bus_type:
        # Deterministic authored interface metadata can be rejected before
        # any staging, source preparation, model prompt or wrapper
        # generation. Model-extracted metadata is checked right after
        # extraction inside _build_wrapper.
        _preflight_strict_bus_authored_interface(config_data, override_hdl_type)
    if strict_mapping and _strict_preflight_output_is_vhdl(config_data, override_hdl_type):
        raise ValueError('--strict-mapping does not apply to VHDL generation')

    resolved_processor_path = Path(processor_path).resolve()
    output_dir = Path(output).resolve()
    if source_tree_integrity and output_dir.is_relative_to(resolved_processor_path):
        raise ValueError('source_tree_integrity requires output outside selected source root')
    source_tree_include_dirs = (selected_source_tree_paths(config_data)
                                if source_tree_integrity else ())
    source_tree_hashes = (snapshot_source_tree(Path(processor_path))
                          if source_tree_integrity else None)
    if not typed_route:
        output_dir.parent.mkdir(parents=True, exist_ok=True)
    patch_file = str(config_data.get('patch', '')).strip()
    pre_script = str(config_data.get('pre_script', '')).strip()
    needs_preparation = bool(patch_file or pre_script)
    if needs_preparation:
        check_source_links(resolved_processor_path)
    patch_path = _resolve_patch_path(config_dir, patch_file) if patch_file else None
    selected_path_identities = selected_input_path_identities(
        config_path, config_data, resolved_processor_path, patch_path,
    )
    canonical_hashes = selected_input_hashes(
        config_path, config_data, resolved_processor_path, patch_path,
    )
    assert_input_path_identities(selected_path_identities)
    if canonical_hashes.get(config_path.resolve()) != parsed_config_digest:
        raise RuntimeError(f'Parsed config changed before input snapshot: {config_path}')
    receipt = None
    typed_input_hashes = None
    if typed_route:
        if patch_path is None:
            raise ValueError('Typed VHDL binding requires an authored patch')
        manifest_path = Path(typed_vhdl_binding).resolve(strict=True)
        selected = Path(vhdl_overlay).resolve(strict=True)
        neutral = Path(neutral_core_config).resolve(strict=True)
        typed_input_hashes = {
            path: hashlib.sha256(path.read_bytes()).hexdigest()
            for path in (neutral, manifest_path, selected)
        }
        manifest = load_typed_vhdl_binding_manifest(manifest_path)
        revision = subprocess.run(
            ['git', 'rev-parse', 'HEAD'], cwd=resolved_processor_path,
            capture_output=True, text=True, check=True,
        ).stdout.strip()
        version = subprocess.run(['ghdl', '--version'], capture_output=True,
                                 text=True, check=True).stdout.splitlines()[0]
        match = re.search(r'\b(\d+\.\d+\.\d+)\b', version)
        if match is None:
            raise ValueError(f'Cannot parse GHDL version: {version}')
        job, projection = resolve_wrapper_inputs(
            neutral, stage='simulation', source_root=resolved_processor_path,
            source_revision=revision, catalog=None, defaults={}, frontend='ghdl',
            frontend_version=match.group(1),
        )
        selected_files = [entry['file'] if isinstance(entry, dict) else entry
                          for entry in config_data.get('files', [])]
        if (selected_files != list(job.raw['rtl_files']) or
                projection['top_module'] != 'processorci_top'):
            raise ValueError('Typed VHDL binding flat source/top selection conflicts with neutral job')
        flat_flags = config_data.get('extra_flags', []) + config_data.get('simulation_extra_flags', [])
        selected_names = {name.lower(): value for name, value in manifest.generics.items()}
        conflicting = [flag for flag in flat_flags if
                       flag.startswith('-g') or
                       (flag.startswith('-D') and flag[2:].split('=')[0].lower() in selected_names
                        and not (flag[2:].lower() in selected_names and
                                 selected_names[flag[2:].lower()] is True))]
        for name, value in selected_names.items():
            if value is True and sum(flag.lower() == f'-d{name}' for flag in flat_flags) > 1:
                conflicting.append(f'duplicate -D{name}')
        if 'wrapper_generic_map' in config_data or conflicting:
            raise ValueError('Typed VHDL binding conflicts with flat wrapper generic flag')
        receipt = consume_typed_vhdl_binding(
            manifest, job, selected, source_root=resolved_processor_path,
            legacy_config=config_path, neutral_config=neutral, patch=patch_path,
        )
        _check_typed_overlay_port_map(selected, receipt.port_map)
        assert_input_hashes(typed_input_hashes)
    if f03x_checked_binding:
        if processor != 'F03x' or config_data.get('top_module') != 'klessydra_f0_3th_core':
            raise ValueError('F03x checked binding requires F03x selected klessydra_f0_3th_core')
        selected = _checked_vhdl_overlay(vhdl_overlay, processor, config_data['top_module'])
        check_f03x_identity(config_path, patch_path, resolved_processor_path, selected,
                            config_data.get('files', []))
    checked_request_path_count = (
        _checked_typed_request_path_count(receipt.port_map) if receipt is not None else
        2 if (axi4lite_named_dual or simple_axi4_named_dual or
              t02x_readonly_instruction_opt_in or neorv32_record_binding_opt_in or
              f03x_checked_binding) else
        1 if (axi4lite_named_single or simple_axi4_named_single or ahb_single_opt_in) else
        None)
    if typed_route:
        output_dir.parent.mkdir(parents=True, exist_ok=True)
    # Render and validate away from the caller's known-good wrapper. The
    # staging directory shares its filesystem so os.replace is atomic.
    with tempfile.TemporaryDirectory(prefix='.wrapper-candidate-', dir=output_dir.parent) as staging, \
            ExitStack() as preparation_scope:
        source_root = resolved_processor_path
        resolved_source_hashes: dict[Path, str] = {}
        generated_validation_sources: set[Path] = set()
        candidate_validation_hashes: dict[Path, str] = {}
        if needs_preparation or source_tree_hashes is not None:
            source_temp = preparation_scope.enter_context(
                tempfile.TemporaryDirectory(prefix='wrapper-source-', dir='/var/tmp')
            )
            source_root = Path(source_temp) / 'source'
            if source_tree_hashes is not None:
                copy_verified_source_tree(resolved_processor_path, source_root,
                                          source_tree_hashes, source_tree_include_dirs)
            else:
                shutil.copytree(resolved_processor_path, source_root, symlinks=True)
        try:
            # Keep the disposable source's patch applied until promotion; a
            # restored source would otherwise differ from its validation bytes.
            preparation_scope.enter_context(
                temporary_config_patch(config_data, config_dir, source_root)
            )
            selected_validation_verdict = _build_wrapper(
                config=config,
                processor=processor,
                context=context,
                model=model,
                processor_path=str(source_root),
                output=staging,
                convert=convert,
                format=format,
                override_hdl_type=override_hdl_type,
                vhdl_overlay=vhdl_overlay,
                sv_overlay=sv_overlay,
                ghdl_omit_verilator_latches=ghdl_omit_verilator_latches,
                ghdl_pipelined_wishbone_generic=ghdl_pipelined_wishbone_generic,
                f03x_checked_binding=f03x_checked_binding,
                strict_bus_type=strict_bus_type,
                strict_mapping=strict_mapping,
                typed_receipt=receipt,
                neutral_generation_job=neutral_generation_job,
                neutral_generation_projection=neutral_generation_projection,
                preparation_output=Path(staging) if needs_preparation else None,
                resolved_source_hashes=resolved_source_hashes,
                generated_validation_sources=generated_validation_sources,
                candidate_validation_hashes=candidate_validation_hashes,
                decoupled_write_opt_in=decoupled_write_opt_in,
                **({'axi4lite_named_single': True} if axi4lite_named_single else {}),
                **({'axi4lite_named_dual': True} if axi4lite_named_dual else {}),
                accepted_handshake_opt_in=accepted_handshake_opt_in,
                **({'simple_axi4_named_single': True} if simple_axi4_named_single else {}),
                **({'simple_axi4_named_dual': True} if simple_axi4_named_dual else {}),
                ahb_single_opt_in=ahb_single_opt_in,
                t02x_readonly_instruction_opt_in=t02x_readonly_instruction_opt_in,
                **({'t02x_bundled_sink_contract': True}
                   if t02x_bundled_sink_contract else {}),
                neorv32_record_binding_opt_in=neorv32_record_binding_opt_in,
                selected_adapter_validate=selected_adapter_family,
                checked_request_path_count=checked_request_path_count,
            )
        finally:
            assert_input_hashes(canonical_hashes)
            assert_input_path_identities(selected_path_identities)
            if neutral_generation_pins is not None:
                assert_input_hashes(neutral_generation_pins)
                if snapshot_include_dirs(neutral_include_paths) != neutral_include_tree:
                    raise RuntimeError('Neutral generation include tree changed during staging')
            if source_tree_hashes is not None:
                assert_source_tree(resolved_processor_path, source_tree_hashes)
                assert_source_tree(source_root, source_tree_hashes)

        candidates = [Path(staging) / f'{processor}.{extension}' for extension in ('sv', 'vhd')]
        candidates = [candidate for candidate in candidates if candidate.is_file()]
        if len(candidates) != 1:
            raise RuntimeError(
                f'Expected exactly one validated wrapper artifact for {processor}, '
                f'found {len(candidates)}'
            )
        if candidate_validation_hashes and set(candidate_validation_hashes) != {candidates[0]}:
            raise RuntimeError('Expected exactly one validated wrapper candidate snapshot')
        assert_input_hashes(canonical_hashes)
        assert_input_path_identities(selected_path_identities)
        if neutral_generation_pins is not None:
            assert_input_hashes(neutral_generation_pins)
            if snapshot_include_dirs(neutral_include_paths) != neutral_include_tree:
                raise RuntimeError('Neutral generation include tree changed before promotion')
            current_revision = subprocess.run(
                ['git', 'rev-parse', 'HEAD'], cwd=resolved_processor_path,
                capture_output=True, text=True, check=True, timeout=10,
            ).stdout.strip()
            if current_revision != revision:
                raise RuntimeError('Neutral generation source revision changed before promotion')
        if source_tree_hashes is not None:
            assert_source_tree(resolved_processor_path, source_tree_hashes)
            assert_source_tree(source_root, source_tree_hashes)
        if receipt is not None:
            if hashlib.sha256(candidates[0].read_bytes()).hexdigest() != receipt.wrapper_sha256:
                raise ValueError('Typed VHDL binding candidate wrapper SHA-256 drift')
        output_dir.mkdir(parents=True, exist_ok=True)
        if typed_input_hashes is not None:
            assert_input_hashes(typed_input_hashes)
        for source, digest in resolved_source_hashes.items():
            current_digest = _regular_validation_source_digest(source)
            if current_digest != digest:
                raise RuntimeError(f'Resolved validation RTL source changed: {source}')
        final_candidate_digest = (_regular_candidate_digest(candidates[0])
                                  if candidate_validation_hashes or expected_wrapper_sha256 is not None
                                  or source_tree_hashes is not None
                                  else None)
        if (candidate_validation_hashes and
                final_candidate_digest != candidate_validation_hashes[candidates[0]]):
            raise RuntimeError(f'Staged wrapper candidate changed before promotion: {candidates[0]}')
        if (expected_wrapper_sha256 is not None and
                final_candidate_digest != expected_wrapper_sha256):
            raise ValueError(f'Expected wrapper SHA-256 mismatch: {candidates[0]}')
        profile = None
        if p4b_profile is not None:
            from core.p4b_generation_profile import admit_single_adapter_profile
            if selected_adapter_family is None or len(resolved_source_hashes) != 1:
                raise ValueError('P4-B Single requires one resolved selected source')
            profile = admit_single_adapter_profile(
                p4b_profile, family=selected_adapter_family,
                is_vhdl=candidates[0].suffix == '.vhd',
                source_sha256=next(iter(resolved_source_hashes.values())),
                config_sha256=parsed_config_digest,
                candidate_sha256=final_candidate_digest,
                staged_verdict=selected_validation_verdict,
            )
        promotion_candidate = candidates[0]
        if source_tree_hashes is not None:
            # The validator knew the original staging path. Move the checked
            # inode to a separate private directory before the last checks;
            # later writes through the old path cannot alter promoted bytes.
            promotion_dir = preparation_scope.enter_context(
                tempfile.TemporaryDirectory(prefix='.wrapper-promotion-',
                                            dir=output_dir.parent)
            )
            promotion_candidate = Path(promotion_dir) / candidates[0].name
            os.replace(candidates[0], promotion_candidate)
            if _regular_candidate_digest(promotion_candidate) != final_candidate_digest:
                raise RuntimeError('Staged wrapper candidate changed while sealing promotion')
            assert_source_tree(resolved_processor_path, source_tree_hashes)
            assert_source_tree(source_root, source_tree_hashes)
            if _regular_candidate_digest(promotion_candidate) != final_candidate_digest:
                raise RuntimeError('Staged wrapper candidate changed before sealed promotion')
        assert_input_path_identities(selected_path_identities)
        os.replace(promotion_candidate, output_dir / candidates[0].name)
        if neutral_generation_job is not None:
            promoted = output_dir / candidates[0].name
            if _regular_existing_wrapper_digest(promoted) != final_candidate_digest:
                raise RuntimeError('Neutral generation promoted candidate differs from staged job')
            return selected_validation_verdict | {
                'promoted_wrapper': {'path': str(promoted),
                                     'sha256': final_candidate_digest},
                'flat_config': {'path': str(config_path),
                                'sha256': parsed_config_digest},
                'neutral_config': {'path': str(neutral_path),
                                   'sha256': neutral_sha},
                'frontend_executable': {'path': str(frontend_path),
                                        'sha256': frontend_sha,
                                        'version': version_line},
            }
        if profile is not None:
            if _regular_existing_wrapper_digest(output_dir / candidates[0].name) != final_candidate_digest:
                raise RuntimeError('P4-B promoted Single candidate differs from machine profile')
            return profile.projection()
    return None


def _build_wrapper(
    config: str,
    processor: str,
    context: int,
    model: str | None,
    processor_path: str,
    output: str,
    convert: bool,
    format: bool,
    override_hdl_type: bool = False,
    vhdl_overlay: str | None = None,
    sv_overlay: str | None = None,
    ghdl_omit_verilator_latches: bool = False,
    ghdl_pipelined_wishbone_generic: bool = False,
    f03x_checked_binding: bool = False,
    preparation_output: Path | None = None,
    typed_receipt: TypedBindingReceipt | None = None,
    neutral_generation_job=None,
    neutral_generation_projection: dict | None = None,
    strict_bus_type: bool = False,
    strict_mapping: bool = False,
    resolved_source_hashes: dict[Path, str] | None = None,
    generated_validation_sources: set[Path] | None = None,
    candidate_validation_hashes: dict[Path, str] | None = None,
    decoupled_write_opt_in: bool = False,
    axi4lite_named_single: bool = False,
    axi4lite_named_dual: bool = False,
    accepted_handshake_opt_in: bool = False,
    simple_axi4_named_single: bool = False,
    simple_axi4_named_dual: bool = False,
    ahb_single_opt_in: bool = False,
    t02x_readonly_instruction_opt_in: bool = False,
    t02x_bundled_sink_contract: bool = False,
    neorv32_record_binding_opt_in: bool = False,
    selected_adapter_validate: str | None = None,
    checked_request_path_count: int | None = None,
) -> dict | None:
    logging.info('Reading processor configuration...')

    config_path = os.path.join(config, f'{processor}.json')
    config_data = {}
    with open(config_path, 'r', encoding='utf-8') as file:
        config_data = json.load(file)
    if neutral_generation_job is not None:
        from core.neutral_generation import (admit_neutral_sv_generation,
                                             admit_neutral_neorv32_generation)
        if neutral_generation_projection is None:
            raise ValueError('neutral generation projection is missing')
        if sv_overlay is not None:
            # The outer admission already pinned authored neutral bytes. The
            # projection here is immutable and rechecked before promotion.
            if (processor != 'ibex' or
                    neutral_generation_job.raw.get('config_key') != 'ibex'):
                raise ValueError('neutral selected SV overlay identity changed')
        elif processor == 'neorv32' and typed_receipt is None:
            admit_neutral_neorv32_generation(
                neutral_generation_job, neutral_generation_projection,
                config_data)
        elif typed_receipt is None:
            admit_neutral_sv_generation(neutral_generation_job, neutral_generation_projection,
                                        config_data, processor)
        else:
            if (neutral_generation_job.raw['frontend'] != 'ghdl' or
                    neutral_generation_job.raw['rtl_files'] !=
                    [path for path, _ in typed_receipt.selected_source_hashes] or
                    neutral_generation_projection['top_module'] != 'processorci_top' or
                    neutral_generation_job.raw.get('integration_wrapper_vhdl_generics') !=
                    dict(typed_receipt.generic_map)):
                raise ValueError('neutral typed VHDL job differs from admitted binding')
            selected_flags = [flag for flag in config_data.get('extra_flags', [])
                              if flag != '--latches']
            if neutral_generation_projection['flags'] != selected_flags:
                raise ValueError('neutral typed VHDL frontend flags differ from selected flat job')
            legacy_latches = [flag for flag in config_data.get('extra_flags', [])
                              if flag == '--latches']
        # The flat document remains the reviewed port/bus mapping. These
        # compiler inputs now come from the immutable EffectiveJob.
        config_data = dict(config_data)
        if processor != 'neorv32':
            # Its source-bound record preflight consumes the exact reviewed
            # flat shape. Admission proved source equality, and the neutral
            # job supplies the final GHDL libraries and execution policy.
            config_data['files'] = list(neutral_generation_projection['files'])
            config_data['include_dirs'] = list(neutral_generation_projection['include_dirs'])
            if typed_receipt is None:
                config_data['top_module'] = neutral_generation_projection['top_module']
                config_data['extra_flags'] = list(neutral_generation_projection['flags'])
                config_data['simulation_extra_flags'] = [
                    f'-D{name}' for name in neutral_generation_projection['defines']]
            else:
                # Retain the typed route's explicit legacy --latches omission;
                # the remaining GHDL flags come from the effective job.
                config_data['extra_flags'] = [*neutral_generation_projection['flags'],
                                              *legacy_latches]
    from core.neorv32_record_binding import preflight as preflight_neorv32_record
    selected_neorv32_record = preflight_neorv32_record(
        config_data, processor, Path(processor_path),
        is_vhdl=_strict_preflight_output_is_vhdl(config_data, override_hdl_type),
        generated_route=not (typed_receipt is not None or vhdl_overlay is not None or
                             sv_overlay is not None or f03x_checked_binding),
    )
    if neorv32_record_binding_opt_in and not selected_neorv32_record:
        raise ValueError('NEORV32 record binding selection changed before rendering')
    neorv32_record_binding_opt_in = selected_neorv32_record
    if not selected_neorv32_record and isinstance(config_data.get('interface'), dict):
        # An explicit false marker has the same generated-route inputs as an
        # omitted marker. Keep it out of any legacy interface prompt.
        if 'neorv32_record_binding_opt_in' in config_data['interface']:
            config_data = dict(config_data)
            config_data['interface'] = dict(config_data['interface'])
            del config_data['interface']['neorv32_record_binding_opt_in']

    # Source and include paths are later consumed from the build directory.
    # Keep them absolute so a relative CLI path does not change meaning when
    # the simulation subprocess selects a different working directory.
    processor_path = os.path.abspath(processor_path)
    run_config_pre_script(config_data, Path(processor_path), preparation_output)

    selected_entries = config_data.get('files') or config_data.get('sim_files') or []
    selected_sources = [_legacy_source_entry(entry) for entry in selected_entries]
    files = [path for path, _ in selected_sources]
    has_library_entries = any(isinstance(entry, dict) for entry in selected_entries)
    include_dirs = config_data.get('include_dirs', [])
    top_module = config_data.get('top_module', processor)
    if vhdl_overlay is not None and sv_overlay is not None:
        raise ValueError('Select only one pinned Wrapper overlay')
    selected_overlay = (Path(vhdl_overlay).resolve(strict=True) if typed_receipt is not None
                        else _checked_vhdl_overlay(vhdl_overlay, processor, top_module))
    selected_sv_overlay = _checked_sv_overlay(sv_overlay, processor, top_module)
    extra_flags = config_data.get('extra_flags', [])

    source_is_vhdl = detect_hdl_type(files) == 'vhdl'

    # Detect requested output HDL type early.
    if override_hdl_type:
        is_vhdl = False
        logging.info('Override: Forcing SystemVerilog as HDL type.')
    else:
        is_vhdl = source_is_vhdl
        logging.info(f'Detected HDL type: {"VHDL" if is_vhdl else "Verilog"}')
    if selected_overlay is not None and not is_vhdl:
        raise ValueError('Pinned VHDL overlay requires VHDL source and output')
    if strict_mapping and (is_vhdl or selected_overlay is not None or
                           selected_sv_overlay is not None):
        raise ValueError('--strict-mapping applies only to nonadapter SystemVerilog generation')
    if selected_sv_overlay is not None and (is_vhdl or source_is_vhdl):
        raise ValueError('Pinned SV overlay requires SystemVerilog source and output')
    if ghdl_omit_verilator_latches and not is_vhdl:
        raise ValueError('GHDL --latches compatibility requires VHDL input and output')
    if ghdl_pipelined_wishbone_generic and not is_vhdl:
        raise ValueError('GHDL pipelined generic translation requires VHDL input and output')
    if typed_receipt is not None and ghdl_omit_verilator_latches:
        if extra_flags.count('--latches') != 1:
            raise ValueError('Typed GHDL compatibility requires exactly one --latches flag')
        extra_flags = [flag for flag in extra_flags if flag != '--latches']
    else:
        extra_flags = _ghdl_compatible_flags(
            extra_flags, processor, top_module, ghdl_omit_verilator_latches,
        )
    if ghdl_pipelined_wishbone_generic and '-DPIPELINED_WISHBONE' in extra_flags:
        raise ValueError('Pipelined flag must be authored only in simulation_extra_flags')
    simulation_extra_flags, selected_vhdl_generics = _ghdl_pipelined_generic(
        config_data.get('simulation_extra_flags', []), processor, top_module,
        ghdl_pipelined_wishbone_generic,
    )
    if typed_receipt is not None:
        selected_vhdl_generics = dict(typed_receipt.generic_map)
        legacy_defines = {f'-d{name.lower()}' for name, value in selected_vhdl_generics.items()
                          if value is True}
        simulation_extra_flags = [flag for flag in simulation_extra_flags
                                  if flag.lower() not in legacy_defines]
        extra_flags = [flag for flag in extra_flags if flag.lower() not in legacy_defines]
    if selected_vhdl_generics and 'wrapper_generic_map' in config_data:
        raise ValueError('Reviewed GHDL pipelined translation cannot replace authored wrapper_generic_map')
    if f03x_checked_binding:
        if processor != 'F03x' or selected_overlay is None or not is_vhdl:
            raise ValueError('F03x checked binding requires selected F03x VHDL overlay')
        check_f03x_binding(Path(processor_path) / 'klessydra-f0-3th/STR-Klessydra_top.vhd',
                           selected_overlay, selected_vhdl_generics,
                           legacy_two_memory=config_data.get('two_memory'))

    logging.info('Processing HDL code...')

    if is_vhdl:
        header, other_files, include_flags, files = process_vhdl(
            processor,
            top_module,
            files,
            include_dirs,
            extra_flags,
            processor_path,
            context=context,
            get_files_in_project=neutral_generation_job is None,
        )
        if selected_overlay is not None and not re.search(
            rf'\bentity\s+{re.escape(top_module)}\b', header, re.IGNORECASE
        ):
            raise ValueError(f'Pinned VHDL overlay top {top_module!r} not found in selected sources')
    else:
        header, other_files, include_flags, files = process_verilog(
            processor,
            top_module,
            files,
            include_dirs,
            extra_flags,
            processor_path,
            context=context,
            convert_to_verilog2005=convert,
            format_code=format,
            get_files_in_project=neutral_generation_job is None,
        )

    files = [os.path.relpath(f, start=processor_path) for f in files]
    config_files = [path for path, _ in selected_sources]
    # Stable dedupe preserving first occurrence: the authored selected RTL list
    # (or legacy selection) wins and keeps its authored order first; newly
    # discovered dependencies are appended in their first-seen order. A plain
    # set would lose the ordering the HDL pass produced.
    merged_files: list[str] = []
    seen_files: set[str] = set()
    for source in config_files + files:
        if source not in seen_files:
            seen_files.add(source)
            merged_files.append(source)
    files = merged_files
    # Select simulation inputs according to the requested output mode.  In
    # particular, ``-sv`` may start from VHDL sources but must validate the
    # synthesized Verilog returned by ``process_verilog``.
    #
    # Note on ordering: ``_order_sv_files``/``_order_vhdl_files`` reorder files
    # using regex-detected dependencies (package imports, module/entity
    # instantiations, defines). These are heuristics, not proved dependencies,
    # and can over-approximate or miss real edges; when no repo_root is given
    # they fall back to a stable packages-first pass that preserves the input
    # order. They are intentionally left untouched in this scoped change.
    if is_vhdl:
        files = [f for f in files if f.endswith('.vhd') or f.endswith('.vhdl')]
        # The authored order of library-tagged entries is itself a selected
        # GHDL job input; dependency heuristics cannot move those entries.
        if not has_library_entries:
            files = _order_vhdl_files(files, repo_root=processor_path)
    else:
        files = [f for f in files if f.endswith('.sv') or f.endswith('.v')]
        if neutral_generation_job is None:
            files = _order_sv_files(files, repo_root=processor_path)
    if neutral_generation_job is not None and selected_sv_overlay is not None:
        selected_order = list(neutral_generation_job.raw['rtl_files'])
        if files != selected_order:
            raise ValueError('neutral overlay source closure differs from effective job')
    if neutral_generation_job is not None and processor == 'neorv32':
        selected_order = list(neutral_generation_job.raw['rtl_files'])
        if len(files) != len(selected_order) or set(files) != set(selected_order):
            raise ValueError('neutral NEORV32 source closure differs from effective job')
        files = selected_order

    # Validation must use the complete, dependency-ordered list computed above.
    # Passing ``other_files`` here discarded discovered dependencies and also
    # bypassed the ordering pass, making otherwise-correct configs fail only at
    # the final simulation stage.
    simulation_files = [
        path if os.path.isabs(path) else os.path.join(processor_path, path)
        for path in files
    ]
    if neutral_generation_job is not None:
        selected_neutral_files = [str(Path(processor_path) / path)
                                  for path in neutral_generation_job.raw['rtl_files']]
        if simulation_files != selected_neutral_files:
            raise ValueError('neutral generation resolved source set changed during preparation')
    vhdl_source_libraries = None
    preprocessed_validation_source = None
    if is_vhdl and has_library_entries:
        declared = {}
        for path, library in selected_sources:
            if path in declared and declared[path] != library:
                raise ValueError(f'Conflicting VHDL libraries for {path!r}')
            declared[path] = library
        vhdl_source_libraries = [declared.get(path) for path in files]
    if not is_vhdl and config_data.get('simulation_use_preprocessed', False):
        # Large Bender projects can contain several incompatible vendored
        # revisions with identical module names. The successful preprocessing
        # pass is their authoritative compilation unit.
        simulation_files = [os.path.join(BUILD_DIR, f'{processor}_processed.sv')]
        preprocessed_validation_source = Path(simulation_files[0])
        if generated_validation_sources is not None:
            generated_validation_sources.add(preprocessed_validation_source)

    if resolved_source_hashes is not None:
        # Authored selections keep their separate canonical checks, including
        # an expected absence before preparation. Every resolved validation
        # unit must exist as a regular file after preprocessing and before
        # validation; otherwise it cannot be bound to the later promotion.
        for path in simulation_files:
            source = Path(path)
            resolved_source_hashes[source] = _regular_validation_source_digest(source)

    # The authored input config is never mutated or written here, on either a
    # successful or a failed build; ``files`` is used only for this run.

    logging.debug(f'Extracted header:\n{header}')

    if selected_sv_overlay is not None:
        if not re.search(rf'\bmodule\s+{re.escape(top_module)}\b', header):
            raise ValueError(f'Pinned SV overlay top {top_module!r} not found in selected sources')
        rendered = Path(output) / f'{processor}.sv'
        rendered.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(selected_sv_overlay, rendered)
        if hashlib.sha256(rendered.read_bytes()).hexdigest() != PINNED_SV_OVERLAYS[processor][1]:
            raise ValueError(f'Pinned SV overlay changed while rendering {processor}')
        overlay_paths = _checked_overlay_request_path_count(rendered, is_vhdl=False)
        _check_overlay_request_path_metadata(config_data, is_vhdl=False, count=overlay_paths)
        if checked_request_path_count is not None and checked_request_path_count != overlay_paths:
            raise ValueError('Selected source roles conflict with pinned SV overlay request paths')
        if neutral_generation_job is not None:
            return _validate_neutral_generated_candidate(
                neutral_generation_job, candidate=rendered,
                source_root=Path(processor_path), processor=processor,
                output=output, simulation_files=simulation_files,
                second_memory=overlay_paths == 2, snapshots=candidate_validation_hashes)
        _validate_staged_wrapper(rendered, candidate_validation_hashes,
            processor, simulation_files, include_flags, output,
            second_memory=overlay_paths == 2, is_vhdl=False,
            extra_flags=extra_flags + config_data.get('simulation_extra_flags', []),
        )
        return

    if selected_overlay is not None:
        rendered = Path(output) / f'{processor}.vhd'
        rendered.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(selected_overlay, rendered)
        expected_overlay_sha = (typed_receipt.wrapper_sha256 if typed_receipt is not None
                                else PINNED_VHDL_OVERLAYS[processor][1])
        if hashlib.sha256(rendered.read_bytes()).hexdigest() != expected_overlay_sha:
            raise ValueError(f'Pinned VHDL overlay changed while rendering {processor}')
        overlay_paths = _checked_overlay_request_path_count(rendered, is_vhdl=True)
        _check_overlay_request_path_metadata(config_data, is_vhdl=True, count=overlay_paths)
        if checked_request_path_count is not None and checked_request_path_count != overlay_paths:
            raise ValueError('Selected source roles conflict with pinned VHDL overlay request paths')
        overlay_second_memory = overlay_paths == 2
        if processor == 'F03x' and (config_data.get('interface') or {}).get('memory_interface') != 'Dual':
            raise ValueError('Pinned F03x overlay requires authored Dual interface')
        if selected_vhdl_generics and typed_receipt is None:
            _require_pipelined_vhdl_generic(rendered)
        vhdl_kwargs = {
            'vhdl_work_library': config_data.get('work_library'),
            'vhdl_source_libraries': vhdl_source_libraries,
            'vhdl_standard': config_data.get('language_version'),
        }
        if selected_vhdl_generics:
            vhdl_kwargs['vhdl_generics'] = selected_vhdl_generics
        if neutral_generation_job is not None:
            return _validate_neutral_generated_candidate(
                neutral_generation_job, candidate=rendered,
                source_root=Path(processor_path), processor=processor,
                output=output, simulation_files=simulation_files,
                second_memory=overlay_second_memory,
                snapshots=candidate_validation_hashes)
        _validate_staged_wrapper(rendered, candidate_validation_hashes,
            processor, simulation_files, include_flags, output,
            second_memory=overlay_second_memory, is_vhdl=True,
            extra_flags=extra_flags + simulation_extra_flags,
            **vhdl_kwargs,
        )
        return

    # A present authored key is a selection, including when its value is
    # null. Missing data may use the legacy model only when -m was explicit.
    interface_key = ('interface_sv' if not is_vhdl and 'interface_sv' in config_data
                     else 'interface')
    authored_interface = interface_key in config_data
    interface_and_ports = config_data.get(interface_key)

    logging.info('Extracting interfaces and memory ports...')

    if authored_interface:
        if not isinstance(interface_and_ports, dict):
            raise ValueError(f'{interface_key} must be an object')
        for field in ('bus_type', 'memory_interface'):
            value = interface_and_ports.get(field)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f'{interface_key}.{field} must be a nonempty string')
    ok = authored_interface
    if ok:
        logging.info('Using deterministic interface metadata from config.')
    elif not model:
        raise ValueError(
            'interface metadata is missing; provide interface/interface_sv '
            'or explicitly select legacy Ollama compatibility with -m/--model')
    tentativas = 0
    # Tenta 3 vezes obter um json valido
    while not ok and tentativas < 3:
        tentativas += 1
        logging.debug(f'Attempt {tentativas} of 3...')
        ok, interface_and_ports = extract_interface_and_memory_ports(
            header, model, is_vhdl=is_vhdl
        )

    if tentativas == 3 and not ok:
        logging.error('Error parsing JSON')
        sys.exit(1)

    logging.info(f'Detected interface: {interface_and_ports}')

    if strict_bus_type:
        # Opt-in strict prompt-selection preflight at the generation-route
        # boundary. Authored metadata was already preflighted before staging
        # in build_wrapper; this check also covers interface metadata
        # obtained from the model, which is rejected here immediately after
        # extraction and before the connection prompt. Authored connections
        # cannot bypass it. Prompt-selection preflight only; not a protocol
        # qualification and not final P2-B/P4-A closure.
        _validate_strict_prompt_selection(interface_and_ports)

    logging.info('Connecting interfaces...')

    tentativas = 0
    connections = (
        config_data.get('connections_sv', config_data.get('connections'))
        if not is_vhdl else config_data.get('connections')
    )
    if connections is not None:
        logging.info('Using deterministic interface connections from config.')
    elif not model:
        raise ValueError(
            'interface connections are missing; provide connections/connections_sv '
            'or explicitly select legacy Ollama compatibility with -m/--model')

    while connections is None and tentativas < 3:
        tentativas += 1
        logging.debug(f'Attempt {tentativas} of 3...')
        # strict_bus_type is forwarded to the accepted core preflight so the
        # connection prompt itself is guarded too; the route-level check
        # above already rejected unsupported metadata before this loop.
        connections = connect_interfaces(
            interface_and_ports, header, model, is_vhdl=is_vhdl,
            strict_bus_type=strict_bus_type,
        )

    if tentativas == 3 and connections is None:
        logging.error('Error parsing JSON')
        sys.exit(1)

    logging.debug(f'Interface connections: {connections}')

    authored_dual = interface_and_ports.get('memory_interface', '') == 'Dual'
    if checked_request_path_count is not None:
        if (type(checked_request_path_count) is not int or
                checked_request_path_count not in (1, 2) or
                authored_dual != (checked_request_path_count == 2)):
            raise ValueError('selected source request paths conflict with authored interface topology')
        second_memory = checked_request_path_count == 2
    else:
        second_memory = authored_dual
    use_adapter = interface_and_ports.get('bus_type', '') not in [
        'Wishbone',
        'Custom',
        'Avalon',
    ]
    if strict_mapping and use_adapter:
        raise ValueError('--strict-mapping does not cover adapter-based generation')

    logging.info('Generating instance...')

    if is_vhdl:
        feedback_options = ({'axi4lite_core_feedback': True}
                            if decoupled_write_opt_in else
                            {'axi4_core_feedback': True}
                            if accepted_handshake_opt_in else {})
        instance, assign_list, create_signals, component_declarations, use_clauses = generate_instance_vhdl(
            header,
            connections,
            second_memory=second_memory,
            instance_name='u_processor',
            use_adapter=use_adapter,
            generic_overrides=config_data.get('generic_map', {}),
            source_library=config_data.get('work_library'),
            **feedback_options,
            **({'axi4lite_single_complete': True} if axi4lite_named_single else {}),
            **({'axi4lite_dual_complete': True} if axi4lite_named_dual else {}),
            **({'simple_axi4_dual_complete': True} if simple_axi4_named_dual else {}),
            **({'simple_axi4_single_complete': True} if simple_axi4_named_single else {}),
            ahb_single_selected=ahb_single_opt_in,
            t02x_readonly_instruction_opt_in=t02x_readonly_instruction_opt_in,
            neorv32_record_binding_opt_in=neorv32_record_binding_opt_in,
        )
        if (axi4lite_named_single or axi4lite_named_dual or
                simple_axi4_named_single or simple_axi4_named_dual):
            from core.axi_vhdl_scalar_operations import admit_selected_vhdl_axi_scalars
            admit_selected_vhdl_axi_scalars(instance)
    else:
        feedback_options = ({'axi4lite_core_feedback': True}
                            if decoupled_write_opt_in else
                            {'axi4_core_feedback': True}
                            if accepted_handshake_opt_in else {})
        instance, assign_list, create_signals = generate_instance(
            header,
            connections,
            second_memory=second_memory,
            instance_name='Processor',
            use_adapter=use_adapter,
            strict_mapping=strict_mapping,
            **feedback_options,
            **({'axi4lite_single_complete': True} if axi4lite_named_single else {}),
            **({'axi4lite_dual_complete': True} if axi4lite_named_dual else {}),
            **({'simple_axi4_dual_complete': True} if simple_axi4_named_dual else {}),
            **({'simple_axi4_single_complete': True} if simple_axi4_named_single else {}),
            ahb_single_selected=ahb_single_opt_in,
        )
        if ahb_single_opt_in:
            # The legacy adapter route ties non-Wishbone Processor inputs
            # low. This selected profile needs the three AHB slave outputs.
            for port, declaration in (
                ('HRDATA', r'input\s+logic\s*\[31:0\]\s+HRDATA\b'),
                ('HREADY', r'input\s+logic\s+HREADY\b'),
                ('HRESP', r'input\s+logic\s*\[1:0\]\s+HRESP\b'),
            ):
                if (connections.get(port) != port or
                        not re.search(declaration, header)):
                    raise ValueError(f'AHB selected feedback requires exact input {port}')
                old = re.compile(rf'(\.{port}\s*\()0(\))')
                instance, count = old.subn(rf'\g<1>{port}\g<2>', instance)
                if count != 1:
                    raise ValueError(f'AHB selected feedback binding changed for {port}')

    logging.info('Generating wrapper...')

    wrapper_options = ({'decoupled_write_opt_in': True,
                        **({'axi4lite_single_alignment_guard': True}
                           if axi4lite_named_single else {})}
                       if decoupled_write_opt_in else
                       {'accepted_handshake_opt_in': True,
                        **({'simple_axi4_single_alignment_guard': True}
                           if simple_axi4_named_single else {})}
                       if accepted_handshake_opt_in else
                       {'ahb_single_opt_in': True,
                        'ahb_single_only_runtime_guard': True}
                       if ahb_single_opt_in else {})
    generate_wrapper(
        processor,
        (instance, assign_list, create_signals, component_declarations, use_clauses) if is_vhdl else instance,
        interface_and_ports['bus_type'],
        second_memory,
        output,
        assign_list,
        create_signals,
        is_vhdl=is_vhdl,
        **wrapper_options,
    )
    if is_vhdl and (axi4lite_named_single or axi4lite_named_dual or
                    simple_axi4_named_single or simple_axi4_named_dual):
        from core.axi_vhdl_scalar_operations import admit_named_vhdl_axi_adapter_scalars
        admit_named_vhdl_axi_adapter_scalars(
            Path(output) / f'{processor}.vhd',
            family='axi4lite' if decoupled_write_opt_in else 'simple_axi4',
            dual=second_memory,
        )
    if is_vhdl and axi4lite_named_single:
        from core.axi4lite_vhdl_single_adapter_receipt import admit_named_axi4lite_vhdl_single_adapter
        admit_named_axi4lite_vhdl_single_adapter(Path(output) / f'{processor}.vhd')
    if is_vhdl and axi4lite_named_dual:
        from core.axi4lite_vhdl_single_adapter_receipt import admit_named_axi4lite_vhdl_dual_adapters
        admit_named_axi4lite_vhdl_dual_adapters(Path(output) / f'{processor}.vhd')
    if is_vhdl and (simple_axi4_named_single or simple_axi4_named_dual):
        from core.simple_axi4_vhdl_adapter_receipt import admit_named_simple_axi4_vhdl_adapters
        admit_named_simple_axi4_vhdl_adapters(
            Path(output) / f'{processor}.vhd', dual=second_memory)
    if ahb_single_opt_in:
        from core.ahb_rendered_binding import admit_rendered_ahb_single
        admit_rendered_ahb_single(
            Path(output) / f'{processor}.{"vhd" if is_vhdl else "sv"}',
            is_vhdl=is_vhdl,
        )
    if not is_vhdl:
        scalar_family = None
        if (decoupled_write_opt_in and
                interface_and_ports.get('axi4lite_capability_profile') ==
                'lite32-serial-okay-cancel-v1'):
            scalar_family = 'axi4lite'
        elif (accepted_handshake_opt_in and
                interface_and_ports.get('axi4_capability_profile') ==
                'simple32-id4-onebeat-okay-v1'):
            scalar_family = 'simple_axi4'
        if scalar_family is not None:
            from core.axi_sv_scalar_receipt import admit_named_sv_scalar
            admit_named_sv_scalar(Path(output) / f'{processor}.sv',
                                  family=scalar_family, dual=second_memory)
    if (axi4lite_named_single or axi4lite_named_dual) and not is_vhdl:
        from core.axi4lite_sv_adapter_receipt import admit_named_axi4lite_sv_adapter
        admit_named_axi4lite_sv_adapter(Path(output) / f'{processor}.sv',
                                        dual=axi4lite_named_dual)
    if (simple_axi4_named_single or simple_axi4_named_dual) and not is_vhdl:
        from core.simple_axi4_sv_adapter_receipt import admit_named_simple_axi4_sv_adapter
        admit_named_simple_axi4_sv_adapter(Path(output) / f'{processor}.sv',
                                           dual=simple_axi4_named_dual)
    if selected_vhdl_generics:
        _require_pipelined_vhdl_generic(Path(output) / f'{processor}.vhd')

    logging.info('Starting simulation for verification...')

    # Preserve the omitted-library call shape; only an explicit VHDL library
    # moves source RTL out of the default work library.
    vhdl_library_kwargs = (
        {'vhdl_work_library': config_data['work_library']}
        if is_vhdl and config_data.get('work_library') else {}
    )
    if selected_vhdl_generics:
        vhdl_library_kwargs['vhdl_generics'] = selected_vhdl_generics
    elif is_vhdl and 'wrapper_generic_map' in config_data:
        vhdl_library_kwargs['vhdl_generics'] = config_data['wrapper_generic_map']
    if vhdl_source_libraries is not None:
        vhdl_library_kwargs['vhdl_source_libraries'] = vhdl_source_libraries
        if config_data.get('language_version'):
            vhdl_library_kwargs['vhdl_standard'] = config_data['language_version']
    candidate = Path(output) / f'{processor}.{"vhd" if is_vhdl else "sv"}'
    selected_validation_verdict = None
    if selected_adapter_validate is not None:
        selected_validation_verdict = _validate_selected_adapter_candidate(
            candidate,
            family=selected_adapter_validate, is_vhdl=is_vhdl,
            source_files=tuple(Path(path) for path in simulation_files),
        )
        if candidate_validation_hashes is not None:
            candidate_validation_hashes[candidate] = _regular_candidate_digest(candidate)
    elif neutral_generation_job is not None:
        selected_validation_verdict = _validate_neutral_generated_candidate(
            neutral_generation_job, candidate=candidate,
            source_root=Path(processor_path), processor=processor,
            output=output, simulation_files=simulation_files,
            second_memory=second_memory, snapshots=candidate_validation_hashes)
    else:
        _validate_staged_wrapper(candidate,
            candidate_validation_hashes,
            processor,
            simulation_files,
            include_flags,
            output,
            second_memory=second_memory,
            is_vhdl=is_vhdl,
            extra_flags=(extra_flags if is_vhdl or not source_is_vhdl else [])
            + simulation_extra_flags,
            **vhdl_library_kwargs,
            **({'t02x_bundled_sink_contract': True}
               if t02x_bundled_sink_contract else {}),
            **({'sv_dual_bundled_sink_contract': True}
               if decoupled_write_opt_in and not is_vhdl and second_memory else {}),
        )
    return selected_validation_verdict


def _positive_int(value: str) -> int:
    """argparse type helper: a strictly positive integer."""
    try:
        parsed = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError(
            f'invalid integer value: {value!r} (expected a positive integer)'
        )
    if parsed <= 0:
        raise argparse.ArgumentTypeError(
            f'expected a positive integer, got {value!r}'
        )
    return parsed


def _lower_sha256_arg(value: str) -> str:
    if re.fullmatch(r'[0-9a-f]{64}', value) is None:
        raise argparse.ArgumentTypeError('expected exactly 64 lowercase hexadecimal characters')
    return value


def _emit_validate_result(result: dict, contract_v1: bool) -> bool:
    """Write one legacy or opt-in local v1 record; reject unknown v1 proof."""
    if not contract_v1:
        print(json.dumps(result))
        return True
    try:
        report = from_legacy_result(result)
        payload = contract_to_json(report)
    except (TypeError, ValueError) as error:
        # A malformed legacy result must not become a successful v1 report.
        # Preserve the one-record stdout contract for callers.
        fallback = {
            'status': 'error', 'stage': 'report',
            'reason': f'Invalid legacy validation report: {type(error).__name__}: {error}',
        }
        payload = contract_to_json(from_legacy_result(fallback))
        sys.stdout.write(payload.decode('utf-8'))
        return False
    sys.stdout.write(payload.decode('utf-8'))
    return report.status_level != 'unknown'


def _prepare_neutral_validate_route(
    parser: argparse.ArgumentParser, args: argparse.Namespace,
) -> None:
    """Resolve an opt-in neutral job into the existing model-free route."""
    from core.neutral_input import resolve_wrapper_inputs, wrapper_validation_stage
    from core.neutral_validation import plan_neutral_validation

    if not args.neutral_core_config or not args.processor_path:
        parser.error('--neutral-validation requires --neutral-core-config and --processor-path')
    if args.typed_vhdl_binding is not None or args.report_contract_v1:
        parser.error('--neutral-validation cannot select typed generation or the legacy report projection')
    conflicts = (
        args.rtl_file, args.include_dir, args.extra_flag,
        args.validate_rtl_sha256, args.validate_wrapper_sha256,
        args.memory_file, args.validate_memory_sha256,
        args.data_memory_file, args.validate_data_memory_sha256,
        args.simulation_cycles, args.timeout, args.vhdl_standard,
        args.vhdl_work_library, args.vhdl_source_library, args.vhdl_generic,
        args.strict_warning_waiver, args.strict_define_review,
        args.validation_backing,
    )
    if any(value is not None for value in conflicts) or args.second_memory or args.simulation_mode != 'compatibility':
        parser.error('--neutral-validation derives source, frontend and execution arguments from the effective job')
    if args.sv_dual_bundled_sink_contract or args.vhdl_memory_byte_select or args.t02x_bundled_sink_contract:
        parser.error('--neutral-validation does not admit legacy bundled-sink options')
    try:
        if Path(args.neutral_core_config).is_symlink():
            raise ValueError('neutral core config must be a regular file, not a symlink')
        config = Path(args.neutral_core_config).resolve(strict=True)
        source_root = Path(args.processor_path).resolve(strict=True)
        wrapper = Path(args.wrapper_path).resolve(strict=True)
        frontend = ('ghdl' if wrapper.suffix.lower() in ('.vhd', '.vhdl')
                    else 'verilator' if wrapper.suffix.lower() == '.sv' else None)
        if frontend is None:
            raise ValueError('neutral validation requires a .sv, .vhd or .vhdl wrapper')
        config_sha = _regular_validation_input_digest(config, 'Neutral core config')
        revision = subprocess.run(
            ['git', 'rev-parse', 'HEAD'], cwd=source_root,
            capture_output=True, text=True, check=True, timeout=10,
        ).stdout.strip()
        version_line = subprocess.run(
            [frontend, '--version'], capture_output=True, text=True,
            check=True, timeout=10,
        ).stdout.splitlines()[0]
        match = re.search(r'\b\d+\.\d+(?:\.\d+)?\b', version_line)
        if match is None:
            raise ValueError(f'cannot identify {frontend} version: {version_line}')
        binary_name = shutil.which(frontend)
        if binary_name is None:
            raise ValueError(f'{frontend} is not available on PATH')
        binary = Path(binary_name).resolve(strict=True)
        binary_sha = _regular_validation_input_digest(binary, 'Neutral frontend executable')
        implementation_paths = (
            Path(__file__).resolve(),
            Path(__file__).resolve().parent / 'core/hdl_process.py',
            Path(__file__).resolve().parent / 'core/inputs/neutral_input.py',
            Path(__file__).resolve().parent / 'core/neutral_validation.py',
        )
        implementation_pins = [
            {'path': str(path), 'sha256': _regular_validation_input_digest(path, 'Neutral implementation')}
            for path in implementation_paths
        ]
        defaults = {}
        defaults_snapshot = None
        if args.neutral_execution_defaults is not None:
            if Path(args.neutral_execution_defaults).is_symlink():
                raise ValueError('neutral execution defaults must be a regular file, not a symlink')
            defaults_path = Path(args.neutral_execution_defaults).resolve(strict=True)
            defaults_sha = _regular_validation_input_digest(defaults_path, 'Neutral execution defaults')
            defaults = json.loads(defaults_path.read_bytes())
            if not isinstance(defaults, dict):
                raise ValueError('neutral execution defaults must be a JSON object')
            defaults_snapshot = (defaults_path, defaults_sha)
        job, _ = resolve_wrapper_inputs(
            config, stage=wrapper_validation_stage(config), source_root=source_root,
            source_revision=revision, catalog=None, defaults=defaults,
            frontend=frontend, frontend_version=match.group(),
        )
        if job.raw['config_key'] != args.processor:
            raise ValueError('neutral config_key differs from --processor')
        inputs, receipt = plan_neutral_validation(job, source_root=source_root, wrapper=wrapper)
        if _regular_validation_input_digest(config, 'Neutral core config') != config_sha:
            raise RuntimeError('Neutral core config changed during resolution')
        if defaults_snapshot is not None and _regular_validation_input_digest(defaults_snapshot[0], 'Neutral execution defaults') != defaults_snapshot[1]:
            raise RuntimeError('Neutral execution defaults changed during resolution')
    except Exception as exc:
        parser.error(f'neutral validation preflight failed: {type(exc).__name__}: {exc}')
    for name, value in inputs.items():
        setattr(args, name, value)
    args._neutral_receipt = receipt | {
        'config': {'path': str(config), 'sha256': config_sha},
        'frontend_executable': {'path': str(binary), 'sha256': binary_sha,
                                'version': version_line},
        'implementation': implementation_pins,
        'defaults': ({'path': str(defaults_snapshot[0]), 'sha256': defaults_snapshot[1]}
                     if defaults_snapshot is not None else None),
    }
    args._neutral_config_snapshot = (config, config_sha, source_root, revision,
                                     defaults_snapshot, binary, binary_sha)


def _run_validate_route(
    parser: argparse.ArgumentParser, args: argparse.Namespace,
) -> None:
    """Deterministic, model-free P0-C validation of an existing wrapper.

    This route hands the existing wrapper straight to the
    structured ``validate_wrapper_simulation`` validator. It never calls
    build_wrapper, source preparation, patching, model inference or
    generation, and it compiles in a fresh TemporaryDirectory instead of the
    repository BUILD_DIR or any caller build/output directory. Exactly one
    JSON result (the existing validator status/stage/reason record) is
    emitted on stdout; exit is 0 only for status ``pass``.
    """
    wrapper = Path(args.wrapper_path)
    if not wrapper.is_file():
        parser.error(
            f'--validate requires an existing wrapper file: {args.wrapper_path}'
        )
    suffix = wrapper.suffix.lower()
    is_vhdl = suffix in ('.vhd', '.vhdl')
    if suffix != '.sv' and not is_vhdl:
        parser.error(
            f'--validate requires a .sv, .vhd or .vhdl wrapper: {wrapper}'
        )
    vhdl_options = (
        ('--vhdl-standard', args.vhdl_standard),
        ('--vhdl-work-library', args.vhdl_work_library),
        ('--vhdl-source-library', args.vhdl_source_library),
        ('--vhdl-generic', args.vhdl_generic),
    )
    if not is_vhdl:
        for label, value in vhdl_options:
            if value is not None:
                parser.error(f'{label} requires a VHDL wrapper')
    if args.vhdl_memory_byte_select and not is_vhdl:
        parser.error('--vhdl-memory-byte-select requires a VHDL wrapper')
    library_identifier = re.compile(r'[A-Za-z][A-Za-z0-9_]*\Z')
    for label, names in (
        ('--vhdl-work-library', [args.vhdl_work_library] if args.vhdl_work_library is not None else []),
        ('--vhdl-source-library', args.vhdl_source_library or []),
    ):
        for name in names:
            if library_identifier.fullmatch(name) is None:
                parser.error(f'{label} requires a VHDL library identifier: {name!r}')
    if args.vhdl_source_library is not None and len(args.vhdl_source_library) != len(args.rtl_file or []):
        parser.error('--vhdl-source-library count must match --rtl-file count')
    if args.validate_rtl_sha256 is not None and len(args.validate_rtl_sha256) != len(args.rtl_file or []):
        parser.error('--validate-rtl-sha256 count must match --rtl-file count')
    vhdl_generics = {}
    seen_generics = set()
    for assignment in args.vhdl_generic or []:
        name, separator, value = assignment.partition('=')
        if not separator or library_identifier.fullmatch(name) is None:
            parser.error(f'--vhdl-generic requires NAME=VALUE with a VHDL identifier: {assignment!r}')
        if name.lower() in seen_generics:
            parser.error(f'duplicate --vhdl-generic name: {name!r}')
        seen_generics.add(name.lower())
        if value in ('true', 'false'):
            vhdl_generics[name] = value == 'true'
        elif re.fullmatch(r'(?:0|[1-9][0-9]*|-[1-9][0-9]*)', value):
            vhdl_generics[name] = int(value)
        else:
            parser.error(f'--vhdl-generic requires canonical boolean or decimal integer: {assignment!r}')
    strict_warning_waivers = {}
    for assignment in args.strict_warning_waiver or []:
        name, separator, reason = assignment.partition('=')
        if (not separator or re.fullmatch(r'[A-Za-z0-9_-]+', name) is None
                or not reason.strip() or name == 'fatal'):
            parser.error('--strict-warning-waiver requires WARNING=nonempty reason')
        flag = f'-Wno-{name}'
        if flag in strict_warning_waivers:
            parser.error(f'duplicate --strict-warning-waiver: {name}')
        strict_warning_waivers[flag] = reason
    if args.strict_warning_waiver is not None:
        if args.simulation_mode != 'strict' or is_vhdl:
            parser.error('--strict-warning-waiver requires strict SystemVerilog validation')
        selected_waivers = {
            flag for flag in args.extra_flag or [] if flag.startswith('-Wno-')
        }
        if selected_waivers != set(strict_warning_waivers):
            parser.error('--strict-warning-waiver must match every caller -Wno-* flag exactly')
    strict_define_reviews = {}
    for assignment in args.strict_define_review or []:
        flag, separator, reason = assignment.rpartition('=')
        if (not separator or not reason.strip() or not (
                re.fullmatch(r'-D[A-Za-z_][A-Za-z0-9_]*(?:=[^\s]*)?', flag)
                or re.fullmatch(r'\+define\+[A-Za-z_][A-Za-z0-9_]*(?:=[^\s+]*)?(?:\+[A-Za-z_][A-Za-z0-9_]*(?:=[^\s+]*)?)*', flag))):
            parser.error('--strict-define-review requires DEFINE_TOKEN=nonempty reason')
        if flag in strict_define_reviews:
            parser.error(f'duplicate --strict-define-review: {flag}')
        strict_define_reviews[flag] = reason
    if args.strict_define_review is not None:
        if args.simulation_mode != 'strict' or is_vhdl:
            parser.error('--strict-define-review requires strict SystemVerilog validation')
    if args.simulation_mode == 'strict' and not is_vhdl:
        selected_defines = {
            flag for flag in args.extra_flag or []
            if flag.startswith('-D') or flag.startswith('+define+')
        }
        if selected_defines != set(strict_define_reviews):
            parser.error('--strict-define-review must match every caller define token exactly')
    if args.sv_dual_bundled_sink_contract:
        if is_vhdl or not args.second_memory:
            parser.error('--sv-dual-bundled-sink-contract requires an SV Dual wrapper and --second-memory')
        if not args.rtl_file:
            parser.error('--sv-dual-bundled-sink-contract requires --rtl-file')
        if args.include_dir:
            parser.error('--sv-dual-bundled-sink-contract does not accept --include-dir')
        if any(re.fullmatch(r'-DWRAPPER_MEMORY_ACK_DELAY_CYCLES=[1-9][0-9]*', flag) is None
               for flag in args.extra_flag or []):
            parser.error('--sv-dual-bundled-sink-contract accepts only a positive Memory ACK delay flag')

    rtl_files = []
    for entry in args.rtl_file or []:
        path = Path(entry)
        if not path.is_file():
            parser.error(f'--rtl-file does not exist or is not a file: {entry}')
        source_is_vhdl = path.suffix.lower() in ('.vhd', '.vhdl')
        if is_vhdl and not source_is_vhdl:
            parser.error(
                f'--validate requires VHDL .vhd/.vhdl --rtl-file sources for a VHDL wrapper: {entry}'
            )
        if not is_vhdl and source_is_vhdl:
            parser.error(
                '--validate supports SystemVerilog sources only; '
                f'VHDL source rejected: {entry}'
            )
        # Absolute paths keep a relative CLI argument meaningful once the
        # simulation subprocess selects the temporary build directory.
        rtl_files.append(os.path.abspath(str(path)))

    include_flags = [
        f'-I{os.path.abspath(entry)}' for entry in args.include_dir or []
    ]

    for label, value in (
        ('--memory-file', args.memory_file),
        ('--data-memory-file', args.data_memory_file),
    ):
        if value is not None and not Path(value).is_file():
            parser.error(f'{label} does not exist or is not a file: {value}')
    if args.validate_memory_sha256 is not None and args.memory_file is None:
        parser.error('--validate-memory-sha256 requires --memory-file')
    if args.validate_data_memory_sha256 is not None and args.data_memory_file is None:
        parser.error('--validate-data-memory-sha256 requires --data-memory-file')
    if args.data_memory_file is not None and not args.second_memory:
        parser.error('--data-memory-file requires --second-memory')

    kwargs = {
        'cpu_name': args.processor,
        'files_list': rtl_files,
        'include_flags': include_flags,
        'extra_flags': list(args.extra_flag or []),
        'wrapper_path': os.path.abspath(str(wrapper)),
        'is_vhdl': is_vhdl,
        'second_memory': bool(args.second_memory),
        'simulation_mode': args.simulation_mode,
    }
    if args.t02x_bundled_sink_contract:
        kwargs['t02x_bundled_sink_contract'] = True
    if args.vhdl_memory_byte_select:
        kwargs['vhdl_memory_byte_select'] = True
    if args.validation_backing is not None:
        kwargs['validation_backing'] = args.validation_backing
    if args.sv_dual_bundled_sink_contract:
        kwargs['sv_dual_bundled_sink_contract'] = True
    if args.simulation_cycles is not None:
        kwargs['simulation_cycles'] = args.simulation_cycles
    if args.timeout is not None:
        kwargs['timeout'] = args.timeout
    if args.memory_file is not None:
        kwargs['memory_file'] = args.memory_file
    if args.data_memory_file is not None:
        kwargs['data_memory_file'] = args.data_memory_file
    if args.vhdl_standard is not None:
        kwargs['vhdl_standard'] = args.vhdl_standard
    if args.vhdl_work_library is not None:
        kwargs['vhdl_work_library'] = args.vhdl_work_library
    if args.vhdl_source_library is not None:
        kwargs['vhdl_source_libraries'] = list(args.vhdl_source_library)
    if args.vhdl_generic is not None:
        kwargs['vhdl_generics'] = vhdl_generics
    if args.strict_warning_waiver is not None:
        kwargs['strict_warning_waivers'] = strict_warning_waivers
    if args.strict_define_review is not None:
        kwargs['strict_define_reviews'] = strict_define_reviews

    logging.info(
        'Validating existing wrapper with the model-free validator; '
        'no generation, patching or model inference runs.'
    )
    try:
        image_pins = tuple(
            (Path(os.path.abspath(path)), expected, description)
            for path, expected, description in (
                (args.memory_file, args.validate_memory_sha256, 'Validation memory image'),
                (args.data_memory_file, args.validate_data_memory_sha256, 'Validation data memory image'),
            ) if expected is not None
        )
        if args.validate_wrapper_sha256 is not None:
            if _regular_existing_wrapper_digest(wrapper) != args.validate_wrapper_sha256:
                raise RuntimeError(f'Validation wrapper SHA-256 mismatch before validation: {wrapper}')
        if args.validate_rtl_sha256 is not None:
            for source, expected in zip(rtl_files, args.validate_rtl_sha256):
                if _regular_validation_source_digest(Path(source)) != expected:
                    raise RuntimeError(f'Validation RTL SHA-256 mismatch before validation: {source}')
        for path, expected, description in image_pins:
            if _regular_validation_input_digest(path, description) != expected:
                raise RuntimeError(f'{description} SHA-256 mismatch before validation: {path}')
        if hasattr(args, '_neutral_receipt'):
            from core.neutral_validation import snapshot_include_dirs
            if snapshot_include_dirs(args._neutral_receipt['include_dirs']) != args._neutral_receipt['include_tree']:
                raise RuntimeError('Neutral include tree changed before validation')
        with tempfile.TemporaryDirectory(
            prefix='processorci-validate-'
        ) as build_root:
            kwargs['build_dir'] = build_root
            if hasattr(args, '_neutral_receipt'):
                from core.hdl_process import capture_validation_commands
                with capture_validation_commands() as commands:
                    result = validate_wrapper_simulation(**kwargs)
                args._neutral_receipt['commands'] = commands
            else:
                result = validate_wrapper_simulation(**kwargs)
            if args.validate_wrapper_sha256 is not None:
                if _regular_existing_wrapper_digest(wrapper) != args.validate_wrapper_sha256:
                    raise RuntimeError(f'Validation wrapper SHA-256 mismatch after validation: {wrapper}')
            if args.validate_rtl_sha256 is not None:
                for source, expected in zip(rtl_files, args.validate_rtl_sha256):
                    if _regular_validation_source_digest(Path(source)) != expected:
                        raise RuntimeError(f'Validation RTL SHA-256 mismatch after validation: {source}')
            for path, expected, description in image_pins:
                if _regular_validation_input_digest(path, description) != expected:
                    raise RuntimeError(f'{description} SHA-256 mismatch after validation: {path}')
            if hasattr(args, '_neutral_config_snapshot'):
                config, digest, root, revision, defaults_snapshot, binary, binary_sha = args._neutral_config_snapshot
                if _regular_validation_input_digest(config, 'Neutral core config') != digest:
                    raise RuntimeError('Neutral core config changed during validation')
                if defaults_snapshot is not None and _regular_validation_input_digest(defaults_snapshot[0], 'Neutral execution defaults') != defaults_snapshot[1]:
                    raise RuntimeError('Neutral execution defaults changed during validation')
                if _regular_validation_input_digest(binary, 'Neutral frontend executable') != binary_sha:
                    raise RuntimeError('Neutral frontend executable changed during validation')
                for item in args._neutral_receipt['implementation']:
                    if _regular_validation_input_digest(Path(item['path']), 'Neutral implementation') != item['sha256']:
                        raise RuntimeError(f"Neutral implementation changed during validation: {item['path']}")
                if snapshot_include_dirs(args._neutral_receipt['include_dirs']) != args._neutral_receipt['include_tree']:
                    raise RuntimeError('Neutral include tree changed during validation')
                current_revision = subprocess.run(
                    ['git', 'rev-parse', 'HEAD'], cwd=root,
                    capture_output=True, text=True, check=True, timeout=10,
                ).stdout.strip()
                if current_revision != revision:
                    raise RuntimeError('Neutral source checkout changed during validation')
    except Exception as exc:
        # Ordinary validator failures are already structured results; an
        # unexpected error still emits exactly one JSON result instead of a
        # traceback on stdout.
        logging.error('Validation raised %s: %s', type(exc).__name__, exc)
        failure_result = {
            'processor': args.processor,
            'wrapper_path': str(wrapper),
            'config_path': '',
            'status': 'error',
            'stage': 'validate',
            'reason': f'{type(exc).__name__}: {exc}',
            'stdout_tail': '',
            'stderr_tail': '',
            'command': [],
            'vcd_path': '',
            'smoke_only': False,
            'signature_found': False,
        }
        if hasattr(args, '_neutral_receipt'):
            failure_result['neutral_job'] = args._neutral_receipt
        _emit_validate_result(failure_result, args.report_contract_v1)
        sys.exit(1)
    if hasattr(args, '_neutral_receipt'):
        result = dict(result)
        result['neutral_job'] = args._neutral_receipt
    valid_report = _emit_validate_result(result, args.report_contract_v1)
    sys.exit(0 if valid_report and result.get('status') == 'pass' else 1)


def main() -> None:
    parser = argparse.ArgumentParser(
        description='Processor CI Conector',
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )

    parser.add_argument(
        '-c',
        '--config',
        type=str,
        default=DEFAULT_CONFIG_PATH,
        help='Path to the configuration directory',
    )
    parser.add_argument(
        '-p',
        '--processor',
        type=str,
        help='Processor name (e.g., Grande-Risco-5)',
        required=True,
    )
    parser.add_argument(
        '-n',
        '--context',
        type=int,
        default=10,
        help='Number of context lines after the module definition',
    )
    parser.add_argument(
        '-m',
        '--model',
        type=str,
        default=None,
        help='Explicit legacy Ollama compatibility model for missing interface metadata or connections; requires OLLAMA_HOST or SERVER_URL',
    )
    parser.add_argument(
        '-P',
        '--processor-path',
        type=str,
        help='Path to the processor source code (required for generation; '
             'not needed for --validate)',
    )
    parser.add_argument(
        '-v',
        '--verbose',
        action='store_true',
        help='Display detailed logs',
    )
    parser.add_argument(
        '-o',
        '--output',
        type=str,
        default='outputs',
        help='Output directory',
    )
    parser.add_argument(
        '--convert-to-verilog2005',
        action='store_true',
        help='Convert source code to Verilog 2005 using sv2v',
    )
    parser.add_argument(
        '-f',
        '--format-code',
        action='store_true',
        help='Format code to a human-readable style using Verible',
    )
    parser.add_argument(
        '-sv',
        '--system_verilog',
        action='store_true',
        help='Overrides the VHDL detection and forces the use of SystemVerilog',
    )
    parser.add_argument(
        '--vhdl-overlay',
        type=str,
        help='Explicit pinned NOEL-V/ReonV AHB wrapper artifact for this run',
    )
    parser.add_argument(
        '--sv-overlay',
        type=str,
        help='Explicit pinned ibex or CV32E40S dual-bus wrapper artifact for this run',
    )
    parser.add_argument(
        '--source-tree-integrity', action='store_true',
        help='For an explicit generated SV source root, fail promotion if any regular source-tree file changes',
    )
    parser.add_argument(
        '--ghdl-omit-verilator-latches',
        action='store_true',
        help='For reviewed F03x/T02x runs, omit the Verilator-only --latches token from GHDL',
    )
    parser.add_argument(
        '--ghdl-pipelined-wishbone-generic',
        action='store_true',
        help='For reviewed F03x/T02x VHDL runs, forward the authored pipelined intent as a typed wrapper generic',
    )
    parser.add_argument(
        '--t02x-bundled-sink-contract', action='store_true',
        help='Opt in to exact bundled VHDL Memory job identity for selected T02x Dual validation; external sinks are unsupported',
    )
    parser.add_argument(
        '--f03x-checked-binding',
        action='store_true',
        help='Require complete source-pinned F03x core binding before selected overlay simulation',
    )
    parser.add_argument(
        '--strict-bus-type',
        action='store_true',
        help='Generation route only: reject unsupported or malformed bus_type '
             'with the strict prompt-selection preflight before interface-connection '
             'prompts or wrapper generation (authored connections cannot bypass it; '
             'prompt-selection guard only, not protocol qualification; not '
             'applicable to --validate)',
    )
    parser.add_argument(
        '--strict-mapping', action='store_true',
        help='Generation route only: reject unknown bare controller-port identifiers '
             'in nonadapter SystemVerilog mappings before the legacy fallback',
    )
    parser.add_argument(
        '--require-selected-p2b-binding', action='store_true',
        help='Generation route only: require an admitted named AXI4-Lite, '
             'simple AXI4, or exact pinned VexRiscv Dual simulation binding '
             'and its generated receipts; '
             'does not qualify adapter protocol timing',
    )
    parser.add_argument('--vexriscv-dual-stage', type=str, default=None,
                        help='Select the exact pinned VexRiscv Dual simulation renderer; '
                             'only SIMULATION is supported')
    parser.add_argument('--vexriscv-sink-policy', type=str, default=None,
                        help='Explicit VexRiscv sink contract: error-free-sink-v1')
    parser.add_argument('--vexriscv-core-sink-quiescence-input', type=str, default=None,
                        help='Explicit instruction sink attestation input: core_sink_quiesced_i')
    parser.add_argument('--vexriscv-data-sink-quiescence-input', type=str, default=None,
                        help='Explicit data sink attestation input: data_mem_sink_quiesced_i')
    parser.add_argument('--vexriscv-dual-validate', action='store_true',
                        help='Compile and run the exact pinned Vex Dual staged store/load '
                             'candidate before promotion; requires Vex Dual selection')
    parser.add_argument('--selected-adapter-validate', action='store_true',
                        help='Run the bounded staged validator for an exact selected '
                             'AHB, AXI4-Lite or simple AXI4 Single profile before promotion')
    parser.add_argument('--p4b-profile', type=str,
                        help='Generation only: emit a source/candidate-bound P4-B '
                             'machine receipt; currently pico32-single-harness-v1 only')
    parser.add_argument('--typed-vhdl-binding', type=str,
                        help='Opt in to a typed-vhdl-binding/v1 manifest for this build')
    parser.add_argument('--neutral-core-config', type=str,
                        help='Authored core-config/v1 config for selected neutral generation, '
                             'typed VHDL generation or neutral --validate')
    parser.add_argument('--neutral-validation', action='store_true',
                        help='(--validate only) Explicit spelling for resolving sources and execution '
                             'policy from one neutral EffectiveJob')
    parser.add_argument('--neutral-generation', action='store_true',
                        help='(generation only) Use a matched neutral job for selected '
                             'generated SV, Ibex overlay, F03x typed VHDL or NEORV32 record routes')
    parser.add_argument('--neutral-execution-defaults', type=str,
                        help='(neutral --validate only) Versioned JSON execution-policy defaults')
    parser.add_argument('--expected-wrapper-sha256', type=_lower_sha256_arg,
                        help='(generation only) Require exact staged wrapper SHA-256 before promotion; '
                             'legacy generated candidates only')
    parser.add_argument('--validate-wrapper-sha256', type=_lower_sha256_arg,
                        help='(--validate only) Require exact regular wrapper SHA-256 before and '
                             'after model-free validation')
    parser.add_argument('--validate-rtl-sha256', type=_lower_sha256_arg,
                        action='append', default=None,
                        help='(--validate only) Require one regular RTL source SHA-256 per '
                             '--rtl-file in caller order, before and after validation; repeatable')
    parser.add_argument('--validate-memory-sha256', type=_lower_sha256_arg,
                        help='(--validate only) Require exact regular --memory-file SHA-256 '
                             'before and after validation')
    parser.add_argument('--validate-data-memory-sha256', type=_lower_sha256_arg,
                        help='(--validate only) Require exact regular --data-memory-file SHA-256 '
                             'before and after validation')

    # Explicit P0-C validation route for an already-existing HDL
    # wrapper. These arguments are used only with --validate; the generation
    # route ignores them and keeps its own required/defaults unchanged.
    parser.add_argument(
        '--validate',
        action='store_true',
        help='Validate an existing wrapper with the deterministic model-free '
             'validator (no generation, patching or model inference); emits '
             'one JSON result on stdout',
    )
    parser.add_argument(
        '--report-contract-v1', action='store_true',
        help='(--validate only) Emit the Wrapper-local validation-report/v1 JSON '
             'projection instead of legacy JSON; this is not a shared schema',
    )
    parser.add_argument(
        '--wrapper-path',
        type=str,
        help='(--validate) Existing .sv, .vhd or .vhdl wrapper file to validate',
    )
    parser.add_argument(
        '--rtl-file',
        action='append',
        default=None,
        help='(--validate) Source file matching the wrapper HDL; repeatable, used in '
             'caller order',
    )
    parser.add_argument('--vhdl-standard', choices=('08', '93c'), default=None,
                        help='(--validate) Explicit VHDL language standard')
    parser.add_argument('--vhdl-memory-byte-select', action='store_true',
                        help='(--validate) Bind reviewed 4-bit VHDL CORE/DATA byte selects to bundled Memory')
    parser.add_argument('--validation-backing',
                        choices=('single_shared', 'dual_separate'), default=None,
                        help='(--validate) Require a reviewed 32-bit SV Single shared or Dual separate bundled backing')
    parser.add_argument('--vhdl-work-library', default=None,
                        help='(--validate) VHDL source work library')
    parser.add_argument('--vhdl-source-library', action='append', default=None,
                        help='(--validate) Library for each --rtl-file in the same order; repeatable')
    parser.add_argument('--vhdl-generic', action='append', default=None,
                        help='(--validate) Wrapper generic NAME=VALUE; canonical boolean or decimal integer; repeatable')
    parser.add_argument(
        '--sv-dual-bundled-sink-contract', action='store_true',
        help='(--validate) Select the pinned 32-bit SV Dual bundled cancellation sink; '
             'requires --second-memory and source files without transitive includes',
    )
    parser.add_argument(
        '--include-dir',
        action='append',
        default=None,
        help='(--validate) Include directory forwarded as a -I flag; '
             'repeatable',
    )
    parser.add_argument(
        '--extra-flag',
        action='append',
        default=None,
        help='(--validate) Extra flag forwarded unchanged to the validator; '
             'repeatable (use --extra-flag=-DFOO for values starting with '
             'a dash)',
    )
    parser.add_argument(
        '--strict-warning-waiver',
        action='append',
        default=None,
        metavar='WARNING=REASON',
        help='(--validate, strict SystemVerilog only) Review reason for an exact '
             'caller -Wno-WARNING flag; repeatable',
    )
    parser.add_argument(
        '--strict-define-review',
        action='append',
        default=None,
        metavar='DEFINE_TOKEN=REASON',
        help='(--validate, strict SystemVerilog only) Review reason for one exact '
             'caller -DNAME or +define+NAME token; repeatable',
    )
    parser.add_argument(
        '--second-memory',
        action='store_true',
        help='(--validate) Enable the second-memory harness define',
    )
    parser.add_argument(
        '--memory-file',
        type=str,
        help='(--validate) Signature test memory image (validator default)',
    )
    parser.add_argument(
        '--data-memory-file',
        type=str,
        help='(--validate) Data memory image; requires --second-memory',
    )
    parser.add_argument(
        '--simulation-cycles',
        type=_positive_int,
        default=None,
        help='(--validate) Simulation cycle budget (positive integer; '
             'validator default when omitted)',
    )
    parser.add_argument(
        '--timeout',
        type=_positive_int,
        default=None,
        help='(--validate) Per-command timeout in seconds (positive '
             'integer; no timeout when omitted)',
    )
    parser.add_argument(
        '--simulation-mode',
        type=str,
        choices=('compatibility', 'strict'),
        default='compatibility',
        help='(--validate) Simulator control policy; strict VHDL supports only '
             'VHDL-2008 default-library jobs without caller tool flags or generic overrides',
    )

    args = parser.parse_args()

    handler = colorlog.StreamHandler()
    formatter = colorlog.ColoredFormatter(
        '%(log_color)s%(asctime)s [%(name)s] %(levelname)s:%(reset)s %(message)s',
        datefmt='%H:%M:%S',
        log_colors={
            'DEBUG': 'cyan',
            'INFO': 'green',
            'WARNING': 'yellow',
            'ERROR': 'red',
            'CRITICAL': 'bold_red,bg_white',
        },
    )
    handler.setFormatter(formatter)

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        handlers=[handler],
    )

    logging.debug('Detailed logging enabled.')

    if args.validate:
        # Validation route: --processor-path, config, model and generation
        # arguments are not required and never run here.
        if args.strict_bus_type:
            # Explicit inapplicability choice: the strict guard classifies
            # prompt-selected generation routes, and --validate is
            # model-free and preparation-free, so the combination is
            # rejected instead of silently ignored.
            parser.error(
                '--strict-bus-type is a generation-route guard and does not '
                'apply to the model-free, preparation-free --validate route'
            )
        if args.neutral_generation:
            parser.error('--neutral-generation applies only to generated wrappers')
        if args.strict_mapping:
            parser.error('--strict-mapping applies to generation, not --validate')
        if args.p4b_profile is not None:
            parser.error('--p4b-profile applies only to selected generation')
        if args.require_selected_p2b_binding:
            parser.error('--require-selected-p2b-binding applies to generation, not --validate')
        if args.selected_adapter_validate:
            parser.error('--selected-adapter-validate applies to generation, not --validate')
        if any(value is not None for value in (
                args.vexriscv_dual_stage, args.vexriscv_sink_policy,
                args.vexriscv_core_sink_quiescence_input,
                args.vexriscv_data_sink_quiescence_input)) or args.vexriscv_dual_validate:
            parser.error('VexRiscv Dual simulation selection applies to generation, not --validate')
        if args.expected_wrapper_sha256 is not None:
            parser.error('--expected-wrapper-sha256 applies to generation, not --validate')
        if args.source_tree_integrity:
            parser.error('--source-tree-integrity applies to generation, not --validate')
        if not args.wrapper_path:
            parser.error(
                'the following arguments are required for --validate: '
                '--wrapper-path'
            )
        if args.neutral_validation or args.neutral_core_config is not None:
            _prepare_neutral_validate_route(parser, args)
        elif args.neutral_execution_defaults is not None:
            parser.error('--neutral-execution-defaults requires --neutral-core-config')
        _run_validate_route(parser, args)
        return

    if args.neutral_validation or args.neutral_execution_defaults is not None:
        parser.error('--neutral-validation and its defaults require --validate')
    if args.neutral_core_config is not None and not (args.neutral_generation or
                                                     args.typed_vhdl_binding):
        parser.error('--neutral-core-config requires --neutral-generation or --typed-vhdl-binding')

    if args.sv_dual_bundled_sink_contract:
        parser.error('--sv-dual-bundled-sink-contract applies only to --validate')
    if args.vhdl_memory_byte_select:
        parser.error('--vhdl-memory-byte-select applies only to --validate')
    if args.validation_backing is not None:
        parser.error('--validation-backing applies only to --validate')
    if args.validate_wrapper_sha256 is not None:
        parser.error('--validate-wrapper-sha256 applies only to --validate')
    if args.validate_rtl_sha256 is not None:
        parser.error('--validate-rtl-sha256 applies only to --validate')
    if args.validate_memory_sha256 is not None:
        parser.error('--validate-memory-sha256 applies only to --validate')
    if args.validate_data_memory_sha256 is not None:
        parser.error('--validate-data-memory-sha256 applies only to --validate')
    if args.report_contract_v1:
        parser.error('--report-contract-v1 applies only to --validate')
    if args.strict_warning_waiver is not None:
        parser.error('--strict-warning-waiver applies only to --validate')
    if args.strict_define_review is not None:
        parser.error('--strict-define-review applies only to --validate')
    if args.simulation_mode != 'compatibility':
        parser.error('--simulation-mode strict requires --validate; generation simulation uses compatibility')

    # Legacy generation route: preserve the required processor-path behavior.
    if not args.processor_path:
        parser.error(
            'the following arguments are required: -P/--processor-path'
        )

    vex_selection = None
    if any(value is not None for value in (
            args.vexriscv_dual_stage, args.vexriscv_sink_policy,
            args.vexriscv_core_sink_quiescence_input,
            args.vexriscv_data_sink_quiescence_input)):
        vex_selection = VexRiscvDualSimulationSelection(
            args.vexriscv_dual_stage, args.vexriscv_sink_policy,
            args.vexriscv_core_sink_quiescence_input,
            args.vexriscv_data_sink_quiescence_input)

    profile = build_wrapper(
        config=args.config,
        processor=args.processor,
        context=args.context,
        model=args.model,
        processor_path=args.processor_path,
        output=args.output,
        convert=args.convert_to_verilog2005,
        format=args.format_code,
        override_hdl_type=args.system_verilog,
        vhdl_overlay=args.vhdl_overlay,
        sv_overlay=args.sv_overlay,
        ghdl_omit_verilator_latches=args.ghdl_omit_verilator_latches,
        ghdl_pipelined_wishbone_generic=args.ghdl_pipelined_wishbone_generic,
        f03x_checked_binding=args.f03x_checked_binding,
        typed_vhdl_binding=args.typed_vhdl_binding,
        neutral_core_config=args.neutral_core_config,
        neutral_generation=args.neutral_generation,
        strict_bus_type=args.strict_bus_type,
        strict_mapping=args.strict_mapping,
        require_selected_p2b_binding=args.require_selected_p2b_binding,
        vexriscv_dual_simulation=vex_selection,
        vexriscv_dual_validate=args.vexriscv_dual_validate,
        selected_adapter_validate=args.selected_adapter_validate,
        p4b_profile=args.p4b_profile,
        expected_wrapper_sha256=args.expected_wrapper_sha256,
        source_tree_integrity=args.source_tree_integrity,
        t02x_bundled_sink_contract=args.t02x_bundled_sink_contract,
    )
    if args.p4b_profile is not None or args.neutral_generation:
        print(json.dumps(profile, sort_keys=True))


if __name__ == '__main__':
    main()
