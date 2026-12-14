import os
import hashlib
import json
import re
import shutil
import stat
import subprocess
import logging
from contextlib import contextmanager
from contextvars import ContextVar
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from core import BUILD_DIR, INTERNAL_DIR
from core.defines import KEYWORDS
from core.directed_workload import (
    KNOWN_WORKLOAD_IDS,
    assess as assess_directed,
    result as directed_result,
    workload_label,
)
from core.vhdl_response_oracle import VhdlAckEvent, compare_vhdl_ack, parse_vhdl_ack_events
try:
    from jinja2 import Environment, FileSystemLoader
except ModuleNotFoundError:
    Environment = None
    FileSystemLoader = None


logger = logging.getLogger(__name__)

_validation_command_log: ContextVar[list[dict] | None] = ContextVar(
    "validation_command_log", default=None)


@contextmanager
def capture_validation_commands():
    """Capture exact subprocess argv only for an explicitly selected job."""
    commands: list[dict] = []
    token = _validation_command_log.set(commands)
    try:
        yield commands
    finally:
        _validation_command_log.reset(token)


EXPECTED_SIGNATURE = (0x3C, 0x5)
_HIGH_INSTRUCTION_MEMORY_PORT = re.compile(
    r'\binput\s+(?:logic\s+)?\[31:0\]\s+core_data_in_hi\b')

_VALIDATION_HARNESS_SHA256 = {
    'sv': (
        ('verification_top.sv', '3b86c2f115d5dfde03dd95c5989a10554881880dcd501fa625810c685eb389bb'),
        ('memory.sv', 'eb742c59324e1ac6435ce8bc1cea5055eb83f79a443f65b7293c5fd82bc2ad4a'),
    ),
    'vhdl': (
        ('verification_top.vhd', '08b9ce18ae6b655025c697bc263d382780922b09eedf0f19726d4e0f2fec52dc'),
        ('memory.vhd', '6860b343fbdfd45596bf18cde7c6bc8efa089d160bb90276bbe6bd4e94cce7c4'),
    ),
}


@dataclass(frozen=True, slots=True)
class ValidationHarnessMachineProfile:
    """Source-pinned harness facts, separate from CPU physical storage."""

    schema_version: str
    language: str
    external_roles: tuple[tuple[str, str], ...]
    validation_backing: str
    cpu_physical_backing: str
    data_width_bits: int
    address_unit: str
    address_base_bytes: int
    backing_word_bytes: int
    capacity_bytes_per_instance: int
    strict_address_checks: bool
    write_mask: str
    system_endianness: str
    memory_clock_edge: str
    wrapper_reset_wire: str
    memory_reset: str
    startup_sequence: str
    harness_source_sha256: tuple[tuple[str, str], ...]


def _validation_harness_machine_profile(
    backing: str, *, is_vhdl: bool, vhdl_memory_byte_select: bool,
    sv_dual_bundled_sink_contract: bool,
) -> ValidationHarnessMachineProfile:
    language = 'vhdl' if is_vhdl else 'sv'
    sources = _VALIDATION_HARNESS_SHA256[language]
    for name, expected in sources:
        if hashlib.sha256((Path(INTERNAL_DIR) / name).read_bytes()).hexdigest() != expected:
            raise ValueError(f'validation backing harness source changed: {name}')
    dual = backing == 'dual_separate'
    return ValidationHarnessMachineProfile(
        schema_version='validation-harness-machine-profile/v1',
        language=language,
        external_roles=(('core', 'instruction'), ('data_mem', 'data')) if dual
                       else (('core', 'unified'),),
        validation_backing=backing,
        cpu_physical_backing='unknown',
        data_width_bits=32,
        address_unit='byte',
        address_base_bytes=0,
        backing_word_bytes=4,
        capacity_bytes_per_instance=4096,
        strict_address_checks=False,
        write_mask=('byte_select' if not is_vhdl or vhdl_memory_byte_select
                    else 'full_word'),
        system_endianness='unknown',
        memory_clock_edge='rising',
        wrapper_reset_wire='rst_n',
        memory_reset=('active_low_pending_cancel' if sv_dual_bundled_sink_contract
                      else 'none' if is_vhdl else 'unknown'),
        startup_sequence='unknown',
        harness_source_sha256=sources,
    )

# Strict simulation-mode policy for validate_wrapper_simulation: the built-in
# Verilator controls that strict mode omits from the compatibility command.
# Strict keeps only -DSIMULATION and -Wall of the built-in defines/warnings;
# everything listed here is an unreviewed built-in control. This policy applies
# only to the built-in control segment assembled by the validator; caller
# extra_flags and the second-memory harness defines are appended separately
# and are never filtered by it. The caller-token guard below rejects exact
# controls that would disable assertions, blackbox unsupported features,
# downgrade all warnings, or change assertion-failure handling, plus the four
# historical defines.
_STRICT_OMITTED_BUILTIN_CONTROLS = frozenset(
    {
        '--no-assert',
        '--bbox-unsup',
        '-Wno-fatal',
        '-DSYNTHESIS',
        '-DSYNTH',
        '-DEN_EXCEPT',
        '-DEN_RVZICSR',
        '-Wno-PROCASSWIRE',
        '-Wno-UNOPTFLAT',
        '-Wno-IMPLICIT',
        '-Wno-TIMESCALEMOD',
        '-Wno-UNUSED',
        '-Wno-EOFNEWLINE',
        '-Wno-DECLFILENAME',
        '-Wno-DEFOVERRIDE',
        '-Wno-PINCONNECTEMPTY',
        '-Wno-PINMISSING',
        '-Wno-WIDTHEXPAND',
        '-Wno-IMPLICITSTATIC',
        '-Wno-MODDUP',
        '-Wno-style',
        '-Wno-BLKANDNBLK',
        '-Wno-SYMRSVDWORD',
        '-Wno-STMTDLY',
        '-Wno-SELRANGE',
    }
)

# Strict-mode caller-token guard. These exact Verilator switches disable
# assertions, blackbox unsupported features, change assertion-failure
# handling, downgrade all warnings, load unchecked arguments, or separate a
# define identifier from its switch. Other caller flags (including reviewed
# fixture-specific -Wno-* waivers and reviewed defines) still append
# unchanged. Strict mode rejects response-file switches instead of
# interpreting their contents; macro source effects require per-run review.
_STRICT_FORBIDDEN_CALLER_TOKENS = {
    '--no-assert': 'it disables Verilator assertions',
    '--no-assert-case': 'it disables Verilator case assertions',
    '--bbox-unsup': 'it blackboxes unsupported language features',
    '-Wno-fatal': 'it makes all Verilator warnings nonfatal',
    '--no-stop-fail': 'it changes assertion-failure handling',
    '-f': 'it loads unreviewed Verilator arguments from a file',
    '-F': 'it loads unreviewed Verilator arguments from a file',
    '-D': 'it leaves the macro identifier in a separate unchecked argument',
}
_STRICT_FORBIDDEN_CALLER_DEFINES = frozenset(
    {'SYNTHESIS', 'SYNTH', 'EN_EXCEPT', 'EN_RVZICSR'}
)


def _strict_forbidden_caller_define(flag: str) -> str | None:
    """Return a forbidden macro identifier in one Verilator define token."""
    if flag.startswith('-D'):
        definitions = (flag[2:],)
    elif flag.startswith('+define+'):
        definitions = flag[len('+define+'):].split('+')
    else:
        return None
    for definition in definitions:
        name = definition.split('=', 1)[0]
        if name in _STRICT_FORBIDDEN_CALLER_DEFINES:
            return name
    return None


def _tail(text: str, lines: int = 40) -> str:
    return '\n'.join((text or '').splitlines()[-lines:])


def _result(
    processor: str,
    wrapper_path,
    config_path,
    status: str,
    stage: str,
    reason: str,
    stdout: str = '',
    stderr: str = '',
    command: list[str] | None = None,
    vcd_path=None,
    *,
    smoke_only: bool = False,
    signature_found: bool = False,
    transaction_validation: dict | None = None,
    directed_validation: dict | None = None,
    bundled_sink_receipt: dict | None = None,
):
    result = {
        'processor': processor,
        'wrapper_path': str(wrapper_path) if wrapper_path else '',
        'config_path': str(config_path) if config_path else '',
        'status': status,
        'stage': stage,
        'reason': reason,
        'stdout_tail': _tail(stdout),
        'stderr_tail': _tail(stderr),
        'command': command or [],
        'vcd_path': str(vcd_path) if vcd_path else '',
        # smoke_only: True means no directed promotion was earned; consult
        # signature_found separately because a failed/unsupported directed
        # attempt can also retain this cap.
        'smoke_only': smoke_only,
        'signature_found': signature_found,
        'transaction_validation': transaction_validation
        if transaction_validation is not None
        else {
            'transactions': [],
            'transaction_count': 0,
            'ordered': False,
            'complete': False,
            'complete_cycle': None,
            'trace_consistent': False,
        },
        'directed_validation': directed_validation
        if directed_validation is not None
        else directed_result('unknown', 'no directed workload selected'),
    }
    if bundled_sink_receipt is not None:
        result['bundled_sink_receipt'] = bundled_sink_receipt
    return result


def _run_capture(cmd: list[str], cwd, env=None, timeout: int | None = None):
    logger.debug(f"[CMD] {' '.join(map(str, cmd))}")
    command_log = _validation_command_log.get()
    input_files = []
    if command_log is not None:
        for item in cmd:
            path = Path(item)
            if path.suffix.lower() in {'.sv', '.v', '.vh', '.vhd', '.vhdl', '.cpp', '.cc'} and path.is_file():
                input_files.append({
                    'path': str(path.resolve()),
                    'sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
                })
    try:
        result = subprocess.run(
            cmd,
            cwd=str(cwd) if cwd else None,
            env=env,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        stdout = exc.stdout.decode(errors='replace') if isinstance(exc.stdout, bytes) else (exc.stdout or '')
        stderr = exc.stderr.decode(errors='replace') if isinstance(exc.stderr, bytes) else (exc.stderr or '')
        stderr = stderr or f'Command timed out after {timeout} seconds'
        result = subprocess.CompletedProcess(cmd, 124, stdout, stderr)
    if command_log is not None:
        for item in input_files:
            path = Path(item['path'])
            if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != item['sha256']:
                raise RuntimeError(f"Neutral validation command input changed: {path}")
        command_log.append({
            "argv": [str(item) for item in cmd],
            "cwd": str(cwd) if cwd else None,
            "timeout_seconds": timeout,
            "returncode": result.returncode,
            "input_files": input_files,
        })
    return result


def _t02x_bundled_sink_receipt(cpu_name: str, is_vhdl: bool,
                               second_memory: bool, memory_source: Path,
                               compiled_memory: Path,
                               rendered_top: Path,
                               compile_argv: list[str],
                               other_sources: list[Path]) -> dict[str, object]:
    """Qualify only this validation job's bundled, combinational VHDL sink."""
    if cpu_name != 'T02x' or not is_vhdl or not second_memory:
        raise ValueError('T02x bundled sink contract requires VHDL T02x Dual')
    root = Path(__file__).resolve().parents[1]
    expected_memory = root / 'internal/memory.vhd'
    expected_top = root / 'internal/verification_top.vhd'
    if memory_source.resolve() != expected_memory or memory_source.is_symlink():
        raise ValueError('T02x bundled sink source path substituted')
    if (not stat.S_ISREG(expected_memory.stat().st_mode) or
            not stat.S_ISREG(expected_top.stat().st_mode) or
            expected_top.is_symlink() or rendered_top.is_symlink() or
            compiled_memory.is_symlink() or
            not stat.S_ISREG(compiled_memory.stat().st_mode)):
        raise ValueError('T02x bundled sink source must be regular files')
    expected_memory_hash = '6860b343fbdfd45596bf18cde7c6bc8efa089d160bb90276bbe6bd4e94cce7c4'
    if (hashlib.sha256(expected_memory.read_bytes()).hexdigest() != expected_memory_hash or
            hashlib.sha256(compiled_memory.read_bytes()).hexdigest() != expected_memory_hash):
        raise ValueError('T02x bundled sink memory source changed')
    if hashlib.sha256(expected_top.read_bytes()).hexdigest() != (
            '08b9ce18ae6b655025c697bc263d382780922b09eedf0f19726d4e0f2fec52dc'):
        raise ValueError('T02x bundled sink top template changed')
    text = rendered_top.read_text(encoding='utf-8')
    if (text.count('MainMemory : entity work.Memory') != 1 or
            text.count('SecondMemory : entity work.Memory') != 1 or
            text.count('ack_o  => core_ack') != 1 or
            text.count('ack_o  => data_mem_ack') != 1):
        raise ValueError('T02x bundled sink rendered bindings changed')
    if (compile_argv.count(str(compiled_memory)) != 1 or
            str(memory_source) in compile_argv or
            compile_argv.count(str(rendered_top)) != 1):
        raise ValueError('T02x bundled sink GHDL argv missing exact sources')
    for source in other_sources:
        if re.search(rb'\bentity\s+memory\s+is\b', source.read_bytes(), re.I):
            raise ValueError('T02x bundled sink job has another Memory entity')
    return {
        'scope': 'selected T02x bundled VHDL verification memory only',
        'memory_path': str(memory_source),
        'compiled_memory_path': str(compiled_memory),
        'memory_sha256': expected_memory_hash,
        'top_template_sha256': hashlib.sha256(expected_top.read_bytes()).hexdigest(),
        'rendered_top_sha256': hashlib.sha256(rendered_top.read_bytes()).hexdigest(),
        'compile_argv': list(compile_argv),
    }


def _parse_signature(stdout: str) -> bool:
    for line in (stdout or '').splitlines():
        values = line.strip().split(',')
        if len(values) != 3:
            continue
        try:
            addr = int(values[0], 16)
            data = int(values[1], 16)
        except ValueError:
            continue
        if (addr, data) == EXPECTED_SIGNATURE:
            return True
    return False


# Machine-readable behavioral bus trace lines emitted by soc_main.cpp:
#   BUS:<W|R>,0x<addr>,0x<wdata>,0x<rdata>,<cycle>
#   END_OF_SIM,<cycle>
_BUS_LINE_RE = re.compile(
    r'^BUS:([WR]),(0x[0-9A-Fa-f]+),(0x[0-9A-Fa-f]+),(0x[0-9A-Fa-f]+),(\d+)\s*$'
)
_COMPLETE_RE = re.compile(r'^END_OF_SIM,(\d+)\s*$')


def _validate_transactions(stdout: str) -> dict:
    """Parse the deterministic bus trace and validate ordering/completion.

    Returns a dict with:
        transactions     : ordered list of observed transaction dicts
        transaction_count: number of observed transactions
        ordered          : True when transaction cycles are strictly increasing
        complete         : True when an explicit COMPLETE marker was emitted
        complete_cycle   : cycle of the END_OF_SIM marker, or None
        trace_consistent : True when there is at least one transaction, the
                           cycles are strictly increasing, and an END_OF_SIM
                           marker was present. This is trace-level consistency
                           only; it is NOT protocol validation (no expected
                           address/data/mask or one-response handshake
                           invariant is checked).
    """
    transactions = []
    complete_cycle = None
    for line in (stdout or '').splitlines():
        line = line.strip()
        match = _BUS_LINE_RE.match(line)
        if match:
            transactions.append(
                {
                    'type': match.group(1),
                    'addr': int(match.group(2), 16),
                    'wdata': int(match.group(3), 16),
                    'rdata': int(match.group(4), 16),
                    'cycle': int(match.group(5)),
                }
            )
            continue
        match = _COMPLETE_RE.match(line)
        if match:
            complete_cycle = int(match.group(1))

    ordered = bool(transactions) and all(
        transactions[i]['cycle'] < transactions[i + 1]['cycle']
        for i in range(len(transactions) - 1)
    )
    complete = complete_cycle is not None
    trace_consistent = bool(transactions) and ordered and complete

    return {
        'transactions': transactions,
        'transaction_count': len(transactions),
        'ordered': ordered,
        'complete': complete,
        'complete_cycle': complete_cycle,
        # trace_consistent is the honest, primary name (trace-level consistency
        # only, not protocol validation: no expected address/data/mask or
        # one-response handshake invariant is checked). There is no fully_valid
        # field; trace consistency is evidence only and never aliases behavioral
        # validity.
        'trace_consistent': trace_consistent,
    }


def _render_vhdl_verification_top(second_memory: bool,
                                  byte_mask_opt_in: bool = False,
                                  core_memory_wait: tuple[int, int] | None = None,
                                  data_memory_wait: tuple[int, int] | None = None) -> str:
    template_path = Path(INTERNAL_DIR) / 'verification_top.vhd'
    if Environment is not None and FileSystemLoader is not None:
        env_loader = Environment(loader=FileSystemLoader(INTERNAL_DIR))
        template = env_loader.get_template('verification_top.vhd')
        text = template.render(second_memory=second_memory)
    else:
        text = template_path.read_text(encoding='utf-8')
        if_else_pattern = (
            r'{%\s*if second_memory\s*%}'
            r'((?:(?!{%\s*if second_memory\s*%}).)*?)'
            r'{%\s*else\s*%}'
            r'((?:(?!{%\s*if second_memory\s*%}).)*?)'
            r'{%\s*endif\s*%}'
        )
        def choose_branch(match):
            return match.group(1) if second_memory else match.group(2)

        text = re.sub(if_else_pattern, choose_branch, text, flags=re.DOTALL)
        if second_memory:
            text = re.sub(r'{%\s*if second_memory\s*%}', '', text)
            text = re.sub(r'{%\s*endif\s*%}', '', text)
        else:
            text = re.sub(
                r'{%\s*if second_memory\s*%}.*?{%\s*endif\s*%}',
                '', text, flags=re.DOTALL,
            )

    if byte_mask_opt_in:
        # Legacy wrappers omit the select outputs. Keep their rendered top
        # byte-identical; only an explicitly selected wrapper binds both roles.
        bindings = [
            ('      core_we       => core_we,\n',
             '      core_we       => core_we,\n      core_sel      => core_sel,\n'),
            ('      we_i   => core_we,\n',
             '      we_i   => core_we,\n      sel_i  => core_sel,\n'),
        ]
        if second_memory:
            bindings += [
                ('      data_mem_we       => data_mem_we,\n',
                 '      data_mem_we       => data_mem_we,\n'
                 '      data_mem_sel      => data_mem_sel,\n'),
                ('      we_i   => data_mem_we,\n',
                 '      we_i   => data_mem_we,\n      sel_i  => data_mem_sel,\n'),
            ]
        for old, new in bindings:
            if text.count(old) != 1:
                raise ValueError('VHDL byte-mask binding template changed')
            text = text.replace(old, new, 1)
        generic = '      MEMORY_SIZE => 4096\n'
        count = 2 if second_memory else 1
        if text.count(generic) != count:
            raise ValueError('VHDL byte-mask memory generic template changed')
        text = text.replace(generic,
                            '      MEMORY_SIZE => 4096,\n'
                            '      BYTE_MASK_OPT_IN => true\n')
    for instance, profile in (('MainMemory', core_memory_wait),
                              ('SecondMemory', data_memory_wait)):
        if profile is None:
            continue
        anchor = f'  {instance} : entity work.Memory\n'
        if text.count(anchor) != 1:
            raise ValueError(f'VHDL wait profile requires one {instance} instance')
        start = text.index(anchor)
        end = text.index('    port map (\n', start)
        generic = text[start:end]
        close = '\n    )\n'
        if generic.count(close) != 1 or not generic.endswith(close):
            raise ValueError(f'VHDL {instance} memory generic map changed')
        cycles, seed = profile
        generic = (generic[:-len(close)] +
            f',\n      ACK_DELAY_CYCLES => {cycles},\n'
            f'      ACK_DELAY_SEED => {seed}{close}')
        text = text[:start] + generic + text[end:]
    return text


def _require_vhdl_memory_byte_select_wrapper(wrapper: Path,
                                             second_memory: bool) -> None:
    """Admit only explicit 4-bit select outputs on the selected VHDL wrapper."""
    if wrapper.is_symlink() or not wrapper.is_file():
        raise ValueError('VHDL byte-select wrapper must be a regular file')
    source = re.sub(r'--[^\n]*', '', wrapper.read_text(encoding='utf-8'))
    entities = re.findall(
        r'\bentity\s+processorci_top\s+is\b(.*?)'
        r'\bend\s+(?:entity\s*)?(?:processorci_top\s*)?;',
        source, re.I | re.S,
    )
    if len(entities) != 1:
        raise ValueError('VHDL byte-select requires one processorci_top entity')
    for name in (('core_sel', 'data_mem_sel') if second_memory else ('core_sel',)):
        declaration = re.compile(
            rf'^\s*{name}\s*:\s*out\s+std_logic_vector\s*'
            r'\(\s*3\s+downto\s*0\s*\)\s*(?:;|$)', re.I | re.M,
        )
        if len(declaration.findall(entities[0])) != 1:
            raise ValueError(f'VHDL byte-select requires one 4-bit output {name}')


def _require_sv_64bit_data_wrapper(wrapper: Path) -> None:
    """Reject an unadapted 32-bit DATA port before selecting a 64-bit sink."""
    if wrapper.is_symlink() or not wrapper.is_file():
        raise ValueError('64-bit DATA wrapper must be a regular file')
    source = wrapper.read_text(encoding='utf-8')
    source = re.sub(r'/\*.*?\*/|//[^\n]*', '', source, flags=re.S)
    modules = re.findall(r'\bmodule\s+processorci_top\s*\((.*?)\)\s*;',
                         source, re.S)
    if len(modules) != 1:
        raise ValueError('64-bit DATA requires one ANSI processorci_top module')
    for name, direction, high in (
        ('data_mem_sel', 'output', 7),
        ('data_mem_data_out', 'output', 63),
        ('data_mem_data_in', 'input', 63),
    ):
        declaration = re.compile(
            rf'\b{direction}\s+(?:logic|wire|reg)\s*'
            rf'\[\s*{high}\s*:\s*0\s*\]\s*{name}\s*(?=,|$)',
        )
        if len(declaration.findall(modules[0])) != 1:
            raise ValueError(f'64-bit DATA requires {direction} {name}[{high}:0]')


def _require_sv_validation_backing_roles(wrapper: Path, dual: bool) -> None:
    """Verify the finite 32-bit bus roles used by an explicit sink choice."""
    if wrapper.is_symlink() or not wrapper.is_file():
        raise ValueError('validation backing wrapper must be a regular file')
    source = re.sub(r'/\*.*?\*/|//[^\n]*', '',
                    wrapper.read_text(encoding='utf-8'), flags=re.S)
    modules = list(re.finditer(r'\bmodule\s+processorci_top\s*\((.*?)\)\s*;',
                               source, re.S))
    if len(modules) != 1:
        raise ValueError('validation backing requires one ANSI processorci_top module')
    # The validator always builds with SIMULATION, and selects
    # ENABLE_SECOND_MEMORY for Dual. A wrapper may also define that macro
    # before the module. Project only these two known header conditionals;
    # scanning inactive declarations can otherwise admit a role that the
    # selected compiler job does not expose.
    macros = {'SIMULATION'} | ({'ENABLE_SECOND_MEMORY'} if dual else set())

    def project(lines: str, *, emit: bool) -> str:
        active = True
        frames: list[tuple[bool, bool, bool]] = []
        selected: list[str] = []
        for line in lines.splitlines(keepends=True):
            stripped = line.strip()
            if not stripped.startswith('`'):
                if emit and active:
                    selected.append(line)
                continue
            parts = stripped[1:].split()
            directive = parts[0] if parts else ''
            if directive in ('ifdef', 'ifndef'):
                if len(parts) != 2 or parts[1] not in ('SIMULATION', 'ENABLE_SECOND_MEMORY'):
                    raise ValueError('validation backing has unsupported SV port conditional')
                condition = parts[1] in macros
                if directive == 'ifndef':
                    condition = not condition
                frames.append((active, condition, False))
                active = active and condition
            elif directive == 'else':
                if len(parts) != 1 or not frames or frames[-1][2]:
                    raise ValueError('validation backing has malformed SV port conditional')
                parent, condition, _ = frames[-1]
                frames[-1] = (parent, condition, True)
                active = parent and not condition
            elif directive == 'endif':
                if len(parts) != 1 or not frames:
                    raise ValueError('validation backing has malformed SV port conditional')
                active = frames.pop()[0]
            elif not emit and directive in ('define', 'undef'):
                if len(parts) >= 2 and parts[1] in ('SIMULATION', 'ENABLE_SECOND_MEMORY') and active:
                    if directive == 'undef':
                        if parts[1] == 'SIMULATION':
                            raise ValueError('validation backing cannot undefine SIMULATION')
                        macros.discard(parts[1])
                    else:
                        macros.add(parts[1])
            elif emit:
                raise ValueError('validation backing has unsupported SV port directive')
        if frames:
            raise ValueError('validation backing has unclosed SV port conditional')
        return ''.join(selected)

    project(source[:modules[0].start()], emit=False)
    ports = project(modules[0].group(1), emit=True)
    if '`' in ports:
        raise ValueError('validation backing has unresolved SV port macro')
    roles = [('sys_clk', 'input', None), ('rst_n', 'input', None)]
    for prefix in (('core', 'data_mem') if dual else ('core',)):
        roles.extend((f'{prefix}_{name}', direction, width) for name, direction, width in (
            ('cyc', 'output', None), ('stb', 'output', None),
            ('we', 'output', None), ('sel', 'output', 3),
            ('addr', 'output', 31), ('data_out', 'output', 31),
            ('data_in', 'input', 31), ('ack', 'input', None),
        ))
    for name, direction, high in roles:
        packed = '' if high is None else rf'\[\s*{high}\s*:\s*0\s*\]\s*'
        declaration = re.compile(
            rf'\b{direction}\s+(?:logic|wire|reg)\s+{packed}{name}\s*(?=,|$)')
        if len(declaration.findall(ports)) != 1:
            raise ValueError(f'validation backing requires {direction} {name}'
                             f'{"" if high is None else f"[{high}:0]"}')
    if not dual and re.search(r'\bdata_mem_[A-Za-z0-9_]+\b', ports):
        raise ValueError('single_shared backing requires no DATA bus ports')


def _require_vhdl_validation_backing_roles(wrapper: Path, dual: bool) -> None:
    """Admit the declared 32-bit VHDL private sink roles."""
    profile = 'dual_separate' if dual else 'single_shared'
    if wrapper.is_symlink() or not wrapper.is_file():
        raise ValueError(f'VHDL {profile} backing requires a regular wrapper')
    source = re.sub(r'--[^\n]*', '', wrapper.read_text(encoding='utf-8'))
    entities = re.findall(
        r'\bentity\s+processorci_top\s+is\b(.*?)'
        r'\bend\s+(?:entity\s*)?(?:processorci_top\s*)?;',
        source, re.I | re.S)
    if len(entities) != 1:
        raise ValueError(f'VHDL {profile} backing requires one processorci_top entity')
    ports = entities[0]
    roles = [('sys_clk', 'in', None), ('rst_n', 'in', None)]
    for prefix in (('core', 'data_mem') if dual else ('core',)):
        roles.extend((f'{prefix}_{name}', direction, width) for name, direction, width in (
            ('cyc', 'out', None), ('stb', 'out', None), ('we', 'out', None),
            *((('sel', 'out', 3),) if dual else ()), ('addr', 'out', 31),
            ('data_out', 'out', 31), ('data_in', 'in', 31),
            ('ack', 'in', None)))
    for name, direction, high in roles:
        if len(re.findall(rf'^\s*{re.escape(name)}\s*:', ports, re.I | re.M)) != 1:
            raise ValueError(f'VHDL {profile} backing requires one {name} port')
        signal_type = ('std_logic' if high is None else
                       rf'std_logic_vector\s*\(\s*{high}\s+downto\s*0\s*\)')
        declaration = re.compile(
            rf'^\s*{re.escape(name)}\s*:\s*{direction}\s+{signal_type}\s*(?:;|$)',
            re.I | re.M)
        if len(declaration.findall(ports)) != 1:
            raise ValueError(f'VHDL {profile} backing requires {direction} {name}'
                             f'{"" if high is None else f"[{high}:0]"}')
    if not dual and re.search(r'\bdata_mem_[A-Za-z0-9_]+\b', ports, re.I):
        raise ValueError('VHDL single_shared backing requires no DATA bus ports')
    top = _render_vhdl_verification_top(dual)
    if not dual and 'SecondMemory : entity work.Memory' in top:
        raise ValueError('VHDL single_shared backing requires no SecondMemory')
    instances = [('MainMemory', 'core', '"/eda/processor_ci_connector/internal/memory.hex"')]
    if dual:
        instances.append(('SecondMemory', 'data_mem', '""'))
    for instance, role, image in instances:
        anchor = f'{instance} : entity work.Memory'
        if top.count(anchor) != 1:
            raise ValueError(f'VHDL {profile} backing requires one {instance}')
        body = top.split(anchor, 1)[1].split('    );', 1)[0]
        for role_binding in (f'cyc_i  => {role}_cyc', f'stb_i  => {role}_stb',
                             f'data_o => {role}_data_in', f'ack_o  => {role}_ack',
                             f'MEMORY_FILE => {image}'):
            if body.count(role_binding) != 1:
                raise ValueError(f'VHDL {profile} backing role changed: {role_binding}')


def _require_vhdl_dual_separate_backing(wrapper: Path) -> None:
    """Preserve the exact Dual role checker used by accepted source tests."""
    _require_vhdl_validation_backing_roles(wrapper, True)


def _vhdl_directed_bench(top_text: str, tb_text: str, *, report_path: Path,
                         final_write: tuple[int, int], cycles: int) -> tuple[str, str]:
    """Add a private edge observer; the wrapper's stdout is never evidence."""
    top_port = '    data_out : out std_logic_vector(31 downto 0)'
    if top_text.count(top_port) != 1:
        raise ValueError('VHDL top output anchor changed')
    top_text = top_text.replace(top_port, top_port +
        ';\n    ack      : out std_logic;\n    data_in  : out std_logic_vector(31 downto 0)', 1)
    selected = 'data_mem' if 'cyc      <= data_mem_cyc;' in top_text else 'core'
    mapping = f'  ack      <= {selected}_ack;\n  data_in  <= {selected}_data_in;\n'
    anchor = '  ----------------------------------------------------------------------------\n  -- Processor Top Instance'
    if top_text.count(anchor) != 1:
        raise ValueError('VHDL top mapping anchor changed')
    top_text = top_text.replace(anchor, mapping + '\n' + anchor, 1)

    tb_text = tb_text.replace('use std.env.all;',
        'use std.env.all;\nuse std.textio.all;')
    tb_text = tb_text.replace('  signal data_out : std_logic_vector(31 downto 0);',
        '  signal data_out : std_logic_vector(31 downto 0);\n'
        '  signal ack      : std_logic;\n'
        '  signal data_in  : std_logic_vector(31 downto 0);')
    tb_text = tb_text.replace('      data_out => data_out\n',
        '      data_out => data_out,\n      ack => ack,\n      data_in => data_in\n')
    # The original monitor stops on the signature. This observer runs until
    # the explicit final write and records both requirements in its own file.
    start = tb_text.index('  monitor_process : process')
    end = tb_text.index('end architecture rtl;', start)
    addr, data = final_write
    # VHDL string literals require doubled quotes; paths with newlines cannot
    # be represented safely and are rejected by the caller.
    path_literal = str(report_path).replace('"', '""')
    monitor = f'''  monitor_process : process
    file report_file : text open write_mode is "{path_literal}";
    variable record_line : line;
    variable cycle_count : natural := 0;
    variable signature_seen : boolean := false;
    variable kind : character;
  begin
    loop
      wait until rising_edge(clk);
      cycle_count := cycle_count + 1;
      if rst_n = '1' and cyc = '1' and stb = '1' and ack = '1' then
        if we = '1' then kind := 'W'; else kind := 'R'; end if;
        write(record_line, "VHDL_ACCEPT:" & kind & ",0x" &
          to_hstring(addr) & ",0x" & to_hstring(data_out) &
          "," & integer'image(cycle_count));
        writeline(report_file, record_line);
        write(record_line, "VHDL_RESPONSE:" & kind & ",0x" &
          to_hstring(data_in) & "," & integer'image(cycle_count));
        writeline(report_file, record_line);
        if we = '1' and addr = EXPECTED_ADDR and data_out = EXPECTED_DATA then
          signature_seen := true;
          write(record_line, string'("HARNESS_SIGNATURE"));
          writeline(report_file, record_line);
          report "Expected output reached at cycle " & integer'image(cycle_count)
            severity note;
        end if;
        if we = '1' and addr = x"{addr:08X}" and data_out = x"{data:08X}" then
          if signature_seen then
            write(record_line, string'("HARNESS_COMPLETE"));
            writeline(report_file, record_line);
            file_close(report_file);
            stop;
          else
            assert false report "Final write preceded signature" severity failure;
          end if;
        end if;
      end if;
      if cycle_count > {cycles} then
        assert false report "Timeout waiting for final write" severity failure;
      end if;
    end loop;
  end process;

'''
    return top_text, tb_text[:start] + monitor + tb_text[end:]


def _vhdl_ack_gated_signature(top_text: str, tb_text: str) -> tuple[str, str]:
    """Require a completed Memory response for an opt-in delayed signature."""
    top_port = '    data_out : out std_logic_vector(31 downto 0)'
    mapping_anchor = '  ----------------------------------------------------------------------------\n  -- Processor Top Instance'
    tb_signal = '  signal data_out : std_logic_vector(31 downto 0);'
    tb_port = '      data_out => data_out\n'
    tb_condition = '        and data_out = EXPECTED_DATA\n'
    for source, anchor in ((top_text, top_port), (top_text, mapping_anchor),
                           (tb_text, tb_signal), (tb_text, tb_port),
                           (tb_text, tb_condition)):
        if source.count(anchor) != 1:
            raise ValueError('VHDL delayed signature monitor anchor changed')
    selected = 'data_mem' if 'cyc      <= data_mem_cyc;' in top_text else 'core'
    top_text = top_text.replace(top_port,
        top_port + ';\n    ack      : out std_logic', 1)
    top_text = top_text.replace(mapping_anchor,
        f'  ack      <= {selected}_ack;\n\n' + mapping_anchor, 1)
    tb_text = tb_text.replace(tb_signal,
        tb_signal + '\n  signal ack      : std_logic;', 1)
    tb_text = tb_text.replace(tb_port,
        '      data_out => data_out,\n      ack      => ack\n', 1)
    tb_text = tb_text.replace(tb_condition,
        tb_condition + "        and ack = '1'\n", 1)
    return top_text, tb_text


def validate_wrapper_simulation(
    cpu_name: str,
    files_list: list[str],
    include_flags: list[str],
    extra_flags: list[str] | None = None,
    wrapper_path=None,
    config_path=None,
    output_dir: str = 'outputs',
    second_memory: bool = False,
    is_vhdl: bool = False,
    build_dir=None,
    simulation_cycles: int = 4000,
    trace_all_writes: bool = False,
    trace_all_transactions: bool = False,
    timeout: int | None = None,
    vhdl_work_library: str | None = None,
    vhdl_generics: dict[str, object] | None = None,
    memory_file: str | Path | None = None,
    data_memory_width: int = 32,
    directed_workload: str | None = None,
    vhdl_source_libraries: list[str | None] | None = None,
    vhdl_standard: str | None = None,
    simulation_mode: str = 'compatibility',
    data_memory_file: str | Path | None = None,
    vhdl_expected_ack_events: Sequence[VhdlAckEvent] | None = None,
    vhdl_final_write: tuple[int, int] | None = None,
    vhdl_completion_on_signature: bool = False,
    t02x_bundled_sink_contract: bool = False,
    sv_dual_bundled_sink_contract: bool = False,
    vhdl_memory_byte_select: bool = False,
    vhdl_core_memory_wait: tuple[int, int] | None = None,
    vhdl_data_memory_wait: tuple[int, int] | None = None,
    validation_backing: str | None = None,
    strict_warning_waivers: Mapping[str, str] | None = None,
    strict_define_reviews: Mapping[str, str] | None = None,
):
    """Compile and run the ProcessorCI wrapper signature simulation.

    This API is intentionally side-effect-light for batch validation: it does
    not mutate caller file lists, uses a caller-provided/per-core build
    directory, and returns structured failure information instead of raising for
    ordinary compile/runtime failures.

    ``simulation_mode`` selects the built-in Verilator control policy for the
    SystemVerilog path: ``'compatibility'`` (default) keeps the historical
    command byte-for-byte, while ``'strict'`` is an explicit opt-in that omits
    the unreviewed built-in controls listed in
    ``_STRICT_OMITTED_BUILTIN_CONTROLS``, retaining only ``-DSIMULATION`` and
    ``-Wall`` of the built-in defines/warning controls. Caller ``extra_flags``
    and the second-memory harness defines append unchanged in both modes, with
    strict-mode exceptions for exact caller switches (``--no-assert``,
    ``--no-assert-case``, ``--bbox-unsup``, ``-Wno-fatal``, ``--no-stop-fail``, ``-f``,
    ``-F``, or a standalone ``-D``) and caller ``-D``/``+define+`` tokens defining ``SYNTHESIS``, ``SYNTH``,
    ``EN_EXCEPT`` or ``EN_RVZICSR``. Both caller flag lists are checked before
    build directory work or subprocess. Response files and other macros are
    not interpreted; caller ``-f`` and ``-F`` response-file switches are
    rejected in strict mode before build work. A standalone ``-D`` is also
    rejected so its following macro identifier cannot bypass this guard.
    A caller ``-Wno-*`` waiver additionally needs an exact entry with a
    nonempty, per-run review reason in ``strict_warning_waivers``; an unused
    entry fails closed. Caller define tokens require exact per-run reasons in
    ``strict_define_reviews``. Compatibility does not use these review maps.
    For VHDL, strict supports only the VHDL-2008 default-library job without
    caller tool flags, library maps or generic overrides, and runs GHDL with
    ``--assert-level=error``. Compatibility retains its historical GHDL argv.
    An explicit ``validation_backing`` adds a versioned 32-bit harness machine
    profile to each result. CPU physical backing and system endianness remain
    unknown. Omitted ``validation_backing`` keeps the original result shape.
    """
    current_dir = Path.cwd()
    if simulation_mode not in ('compatibility', 'strict'):
        raise ValueError(
            'simulation_mode must be "compatibility" or "strict", '
            f'got {simulation_mode!r}'
        )
    if strict_warning_waivers is not None and not isinstance(strict_warning_waivers, Mapping):
        raise ValueError('strict_warning_waivers must map exact warning flags to reasons')
    warning_waivers = dict(strict_warning_waivers or {})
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
    if warning_waivers and simulation_mode != 'strict':
        raise ValueError('strict_warning_waivers require strict simulation_mode')
    for flag, reason in warning_waivers.items():
        if (not isinstance(flag, str) or not re.fullmatch(r'-Wno-[A-Za-z0-9_-]+', flag) or
                flag == '-Wno-fatal' or not isinstance(reason, str) or
                not reason.strip()):
            raise ValueError('strict_warning_waivers require an exact -Wno-* flag and nonempty reason')
    if simulation_mode == 'strict':
        caller_waivers = {
            flag for flags in (extra_flags, include_flags) for flag in (flags or ())
            if isinstance(flag, str) and flag.startswith('-Wno-') and flag != '-Wno-fatal'
        }
        unreviewed = caller_waivers - warning_waivers.keys()
        unused = warning_waivers.keys() - caller_waivers
        if unreviewed or unused:
            raise ValueError(
                'strict warning waivers require exact per-run reasons; '
                f'unreviewed={sorted(unreviewed)!r}, unused={sorted(unused)!r}'
            )
    if is_vhdl and simulation_mode == 'strict':
        if vhdl_standard not in (None, '08'):
            raise ValueError('strict VHDL simulation requires VHDL 2008')
        if extra_flags or include_flags:
            raise ValueError('strict VHDL simulation does not accept caller tool flags')
        if (vhdl_work_library not in (None, 'work') or
                vhdl_source_libraries is not None or vhdl_generics):
            raise ValueError('strict VHDL simulation requires default library and generics')
        if t02x_bundled_sink_contract:
            raise ValueError('strict VHDL simulation does not cover the bundled T02x sink')
    if type(t02x_bundled_sink_contract) is not bool:
        raise ValueError('t02x_bundled_sink_contract must be a Boolean')
    if type(sv_dual_bundled_sink_contract) is not bool:
        raise ValueError('sv_dual_bundled_sink_contract must be a Boolean')
    if type(vhdl_memory_byte_select) is not bool:
        raise ValueError('vhdl_memory_byte_select must be a Boolean')
    if vhdl_memory_byte_select and not is_vhdl:
        raise ValueError('vhdl_memory_byte_select requires a VHDL wrapper')
    for role, profile in (('CORE', vhdl_core_memory_wait),
                          ('DATA', vhdl_data_memory_wait)):
        if profile is None:
            continue
        if (not is_vhdl or not isinstance(profile, tuple) or len(profile) != 2
                or any(type(value) is not int or value < 0 or value > 0x7FFFFFFF
                       for value in profile) or profile[0] == 0):
            raise ValueError(f'VHDL {role} memory wait requires (positive cycles, natural seed)')
    if vhdl_data_memory_wait is not None and not second_memory:
        raise ValueError('VHDL DATA memory wait requires second_memory=True')
    machine_profile = None
    if validation_backing is not None:
        if validation_backing not in ('single_shared', 'dual_separate'):
            raise ValueError('validation_backing must be single_shared or dual_separate; '
                             'Dual shared backing requires a real arbiter')
        if data_memory_width != 32:
            raise ValueError('validation_backing requires 32-bit memory roles')
        dual = validation_backing == 'dual_separate'
        if is_vhdl and not dual and vhdl_memory_byte_select:
            raise ValueError('VHDL single_shared backing supports full-word memory only')
        if second_memory != dual:
            raise ValueError('validation_backing disagrees with selected bus roles')
        if dual and data_memory_file is None:
            raise ValueError('dual_separate backing requires an explicit data_memory_file')
        if (is_vhdl and dual and
                (not isinstance(data_memory_file, (str, Path)) or
                 not Path(data_memory_file).is_file())):
            raise ValueError('VHDL dual_separate backing requires an existing data image')
        if not dual and data_memory_file is not None:
            raise ValueError('single_shared backing has one image')
        for flag in (*(extra_flags or ()), *(include_flags or ())):
            if flag in ('-D', '-U', '-f', '-F') or flag.startswith(('-f', '-F')):
                raise ValueError('validation backing cannot audit caller response files or split macro switches')
            if flag.startswith(('-D', '-U')):
                definitions = (flag[2:],)
            elif flag.startswith('+define+'):
                definitions = tuple(flag[len('+define+'):].split('+'))
            else:
                definitions = ()
            if any(definition.split('=', 1)[0] in
                   ('ENABLE_SECOND_MEMORY', 'RVBENCH_DATA_MEM_WIDTH')
                   for definition in definitions):
                raise ValueError('validation backing owns the harness role and width defines')
        selected_wrapper = Path(wrapper_path) if wrapper_path else (
            current_dir / output_dir / f'{cpu_name}.{"vhd" if is_vhdl else "sv"}')
        if not selected_wrapper.is_absolute():
            selected_wrapper = current_dir / selected_wrapper
        if is_vhdl:
            _require_vhdl_validation_backing_roles(selected_wrapper, dual)
        else:
            _require_sv_validation_backing_roles(selected_wrapper, dual)
            if _HIGH_INSTRUCTION_MEMORY_PORT.search(
                    selected_wrapper.read_text(encoding='utf-8', errors='ignore')):
                raise ValueError('validation backing cannot admit extra HighInstructionMemory')
        machine_profile = _validation_harness_machine_profile(
            validation_backing, is_vhdl=is_vhdl,
            vhdl_memory_byte_select=vhdl_memory_byte_select,
            sv_dual_bundled_sink_contract=sv_dual_bundled_sink_contract,
        )

    def finish(*args, **kwargs):
        result = _result(*args, **kwargs)
        if machine_profile is not None:
            if _validation_harness_machine_profile(
                validation_backing, is_vhdl=is_vhdl,
                vhdl_memory_byte_select=vhdl_memory_byte_select,
                sv_dual_bundled_sink_contract=sv_dual_bundled_sink_contract,
            ) != machine_profile:
                raise ValueError('validation backing harness profile changed during validation')
            result['validation_machine_profile'] = asdict(machine_profile)
        return result
    for source_name, caller_flags in (
        ('extra_flags', extra_flags), ('include_flags', include_flags),
    ):
        if any('WRAPPER_SV_DUAL_CANCEL_SINK' in flag for flag in caller_flags or ()):
            raise ValueError(f'{source_name} must not select the pinned SV dual sink macro')
    if sv_dual_bundled_sink_contract and (is_vhdl or not second_memory or
                                           data_memory_width != 32):
        raise ValueError('SV dual bundled sink requires 32-bit SV Dual validation')
    if t02x_bundled_sink_contract and (cpu_name != 'T02x' or not is_vhdl or
                                       not second_memory):
        raise ValueError('T02x bundled sink contract requires VHDL T02x Dual')
    if t02x_bundled_sink_contract and (extra_flags or include_flags or
                                       vhdl_work_library or vhdl_source_libraries):
        raise ValueError('T02x bundled sink contract requires unmodified GHDL inputs and work library')
    if simulation_mode == 'strict':
        # Reject exact controls that disable assertions, blackbox unsupported
        # features, change assertion-failure handling, or reintroduce a
        # historical define in the original caller lists before build work.
        # All other caller flags append as before.
        for source_name, caller_flags in (
            ('extra_flags', extra_flags),
            ('include_flags', include_flags),
        ):
            for flag in caller_flags or ():
                reason = _STRICT_FORBIDDEN_CALLER_TOKENS.get(flag)
                if reason is not None:
                    raise ValueError(
                        f'strict simulation_mode forbids {source_name} token '
                        f'{flag!r}: {reason}'
                    )
                macro = _strict_forbidden_caller_define(flag)
                if macro is not None:
                    raise ValueError(
                        f'strict simulation_mode forbids {source_name} token '
                        f'{flag!r}: it defines {macro}'
                    )
        caller_defines = {
            flag for flags in (extra_flags, include_flags) for flag in (flags or ())
            if isinstance(flag, str) and (flag.startswith('-D') or flag.startswith('+define+'))
        }
        if caller_defines != define_reviews.keys():
            raise ValueError('strict caller defines require exact per-run reasons; '
                             f'unreviewed={sorted(caller_defines - define_reviews.keys())!r}, '
                             f'unused={sorted(define_reviews.keys() - caller_defines)!r}')
    if data_memory_width < 32 or data_memory_width % 32:
        raise ValueError('data_memory_width must be a positive multiple of 32')
    if is_vhdl and data_memory_width != 32:
        raise ValueError(
            'VHDL validation supports only data_memory_width=32: '
            'verification_top.vhd and memory.vhd have fixed 32-bit data ports'
        )
    if not is_vhdl and data_memory_width not in (32, 64):
        raise ValueError('SV validation supports only data_memory_width=32 or 64')
    if not is_vhdl and data_memory_width == 64:
        if not second_memory:
            raise ValueError('64-bit DATA requires second_memory=True')
        selected_wrapper = Path(wrapper_path) if wrapper_path else (
            current_dir / output_dir / f'{cpu_name}.sv')
        if not selected_wrapper.is_absolute():
            selected_wrapper = current_dir / selected_wrapper
        _require_sv_64bit_data_wrapper(selected_wrapper)
    if vhdl_memory_byte_select:
        selected_wrapper = Path(wrapper_path) if wrapper_path else (
            current_dir / output_dir / f'{cpu_name}.vhd')
        if not selected_wrapper.is_absolute():
            selected_wrapper = current_dir / selected_wrapper
        _require_vhdl_memory_byte_select_wrapper(selected_wrapper, second_memory)
    if data_memory_file is not None and not second_memory:
        raise ValueError('data_memory_file requires second_memory=True')
    if type(vhdl_completion_on_signature) is not bool:
        raise ValueError('vhdl_completion_on_signature must be bool')
    directed_vhdl = (vhdl_expected_ack_events is not None or vhdl_final_write is not None
                     or vhdl_completion_on_signature)
    if directed_vhdl:
        if not is_vhdl:
            raise ValueError('VHDL directed ACK options require is_vhdl=True')
        if vhdl_standard not in (None, '08'):
            raise ValueError('VHDL directed ACK report requires VHDL 2008')
        if (not isinstance(vhdl_expected_ack_events, (list, tuple))
                or not vhdl_expected_ack_events
                or any(not isinstance(event, VhdlAckEvent)
                       or type(event.we) is not bool
                       or any(type(getattr(event, field)) is not int
                              or not 0 <= getattr(event, field) <= 0xFFFFFFFF
                              for field in ('addr', 'wdata', 'rdata'))
                       for event in vhdl_expected_ack_events)):
            raise ValueError('VHDL directed ACK events must be a nonempty sequence of 32-bit VhdlAckEvent records')
        if (not isinstance(vhdl_final_write, tuple) or len(vhdl_final_write) != 2
                or any(type(value) is not int or not 0 <= value <= 0xFFFFFFFF
                       for value in vhdl_final_write)):
            raise ValueError('VHDL directed ACK report requires a 32-bit final write (address, data)')
        if ((vhdl_final_write == EXPECTED_SIGNATURE) != vhdl_completion_on_signature
                or not any(event.we and (event.addr, event.wdata) == EXPECTED_SIGNATURE
                           for event in vhdl_expected_ack_events)
                or not vhdl_expected_ack_events[-1].we
                or (vhdl_expected_ack_events[-1].addr,
                    vhdl_expected_ack_events[-1].wdata) != vhdl_final_write):
            raise ValueError('Expected ACK plan must include signature and end with the selected completion write')
        if int(simulation_cycles) < 1:
            raise ValueError('VHDL directed ACK report requires positive simulation_cycles')
    build_path = Path(build_dir or BUILD_DIR).resolve()
    build_path.mkdir(parents=True, exist_ok=True)
    generated_obj_dir = build_path / 'build'
    if generated_obj_dir.exists():
        shutil.rmtree(generated_obj_dir)

    wrapper = Path(wrapper_path) if wrapper_path else (
        current_dir / output_dir / f'{cpu_name}.{"vhd" if is_vhdl else "sv"}'
    )
    if not wrapper.is_absolute():
        wrapper = (current_dir / wrapper).resolve()

    vcd_path = build_path / 'build' / 'top.vcd'
    env = os.environ.copy()
    env['SIMULATION_CYCLES'] = str(simulation_cycles)
    if trace_all_writes:
        env['TRACE_ALL_WRITES'] = '1'
    if trace_all_transactions:
        env['TRACE_ALL_TRANSACTIONS'] = '1'
    if directed_workload in KNOWN_WORKLOAD_IDS and not is_vhdl:
        env['TRACE_WB_EDGES'] = '1'
    vcd_path.parent.mkdir(parents=True, exist_ok=True)

    if not wrapper.exists():
        return finish(
            cpu_name,
            wrapper,
            config_path,
            'missing_wrapper',
            'setup',
            f'Wrapper file does not exist: {wrapper}',
            vcd_path=vcd_path,
        )
    selected_wrapper_text = wrapper.read_text(encoding='utf-8') if not is_vhdl else ''
    if (selected_wrapper_text.count('.DECOUPLED_WRITE_OPT_IN (1)') == 2 or
            sv_dual_bundled_sink_contract):
        for source_name, caller_flags in (
            ('extra_flags', extra_flags), ('include_flags', include_flags),
        ):
            if any(flag == '-f' or flag == '-F' or
                   flag.startswith(('-f', '-F')) for flag in caller_flags or ()):
                raise ValueError(f'{source_name} response file could hide the pinned SV dual sink macro')
    bundled_sink_sources = {}
    if sv_dual_bundled_sink_contract:
        # This macro controls the checked harness's cancellation wiring. SV
        # compilation shares preprocessor definitions across input files, so
        # caller source and headers must not be able to select it themselves.
        if include_flags:
            raise ValueError('SV dual bundled sink does not accept caller include flags')
        if any(not re.fullmatch(r'-DWRAPPER_MEMORY_ACK_DELAY_CYCLES=[1-9][0-9]*', flag)
               for flag in extra_flags or ()):
            raise ValueError('SV dual bundled sink accepts only a positive ACK delay flag')
        for source_path in [*(Path(path) for path in files_list), wrapper]:
            source_text = source_path.read_text(encoding='utf-8')
            if 'WRAPPER_SV_DUAL_CANCEL_SINK' in source_text:
                raise ValueError(f'SV dual bundled sink macro occurs in selected source: {source_path}')
            if source_path == wrapper:
                # This generated compatibility include is inactive under the
                # validator's built-in -DSIMULATION. Keep all other includes
                # outside this finite bundled-sink contract.
                source_text = source_text.replace(
                    '`ifndef SIMULATION\n`include "processor_ci_defines.vh"\n`endif', '', 1)
            if re.search(r'^\s*`include\b', source_text, re.M):
                raise ValueError(f'SV dual bundled sink cannot audit an included header: {source_path}')
        selected = wrapper.read_text(encoding='utf-8')
        for instance, ack, error in (
            ('u_AXI4Lite_to_Wishbone', 'core_ack', 'core_err'),
            ('u_data_AXI4Lite_to_Wishbone', 'data_mem_ack', 'data_mem_err'),
        ):
            found = re.search(rf'\) {instance} \((.*?)\);', selected, re.S)
            if (found is None or selected.count(f') {instance} (') != 1 or
                    f'.wb_ack_i             ({ack})' not in found.group(1) or
                    f'.wb_err_i             ({error})' not in found.group(1)):
                raise ValueError(f'SV dual bundled sink role changed: {instance}')
        if selected.count('.DECOUPLED_WRITE_OPT_IN (1)') != 2:
            raise ValueError('SV dual bundled sink requires two selected AXI-Lite adapters')
        pinned = {
            'memory.sv': 'eb742c59324e1ac6435ce8bc1cea5055eb83f79a443f65b7293c5fd82bc2ad4a',
            'verification_top.sv': '3b86c2f115d5dfde03dd95c5989a10554881880dcd501fa625810c685eb389bb',
            'axi4lite_to_wishbone.sv': 'f239f2b687ba6e43b3d58a0581521e62a6bef857c34bd8d9ba0ebd6fcc837cca',
        }
        for name, expected in pinned.items():
            source_bytes = (Path(INTERNAL_DIR) / name).read_bytes()
            actual = hashlib.sha256(source_bytes).hexdigest()
            if actual != expected:
                raise ValueError(f'SV dual bundled sink source changed: {name}')
            bundled_sink_sources[name] = source_bytes.decode('utf-8')
    test_memory = Path(memory_file).resolve() if memory_file else Path(INTERNAL_DIR) / 'memory.hex'
    if not test_memory.is_file():
        return finish(
            cpu_name, wrapper, config_path, 'missing_memory_file', 'setup',
            f'Signature test memory file does not exist: {test_memory}', vcd_path=vcd_path,
        )
    test_data_memory = Path(data_memory_file).resolve() if data_memory_file is not None else None
    if is_vhdl and test_data_memory is not None and any(
            char in str(test_data_memory) for char in '"\r\n'):
        raise ValueError('VHDL data_memory_file path contains an invalid character')
    if test_data_memory is not None and not test_data_memory.is_file():
        return finish(
            cpu_name, wrapper, config_path, 'missing_memory_file', 'setup',
            f'Data memory file does not exist: {test_data_memory}', vcd_path=vcd_path,
        )

    if is_vhdl:
        standard = vhdl_standard or '08'
        if standard not in ('08', '93c'):
            raise ValueError(f'Unsupported VHDL standard: {standard!r}')
        std_flag = f'--std={standard}'
        compatibility_flags = ['-fsynopsys'] if standard == '93c' else []
        # GHDL stores analyzed design units in *-objXX.cf files. Reusing one
        # across validations can silently pull a wrapper from an earlier run
        # into the current work library.
        for work_file in build_path.glob('*-obj*.cf'):
            work_file.unlink()

        rendered_verification_top = build_path / 'verification_top.vhd'
        rendered_text = _render_vhdl_verification_top(
            second_memory, byte_mask_opt_in=vhdl_memory_byte_select,
            core_memory_wait=vhdl_core_memory_wait,
            data_memory_wait=vhdl_data_memory_wait)
        if test_data_memory is not None:
            second_instance = 'SecondMemory : entity work.Memory'
            image_token = 'MEMORY_FILE => "",'
            instance_at = rendered_text.find(second_instance)
            if (rendered_text.count(second_instance) != 1 or instance_at < 0
                    or rendered_text[instance_at:].count(image_token) != 1):
                raise ValueError('Expected one SecondMemory empty MEMORY_FILE token')
            rendered_text = (
                rendered_text[:instance_at]
                + rendered_text[instance_at:].replace(
                    image_token, f'MEMORY_FILE => "{test_data_memory}",', 1)
            )
        if vhdl_generics:
            assignments = []
            for name, value in vhdl_generics.items():
                if isinstance(value, bool):
                    rendered_value = str(value).lower()
                else:
                    rendered_value = str(value)
                assignments.append(f'      {name} => {rendered_value}')
            generic_map = '    generic map (\n' + ',\n'.join(assignments) + '\n    )\n'
            rendered_text = rendered_text.replace(
                '  ptop : entity work.processorci_top\n    port map (',
                '  ptop : entity work.processorci_top\n' + generic_map + '    port map (',
                1,
            )
        rendered_text = rendered_text.replace(
            '"/eda/processor_ci_connector/internal/memory.hex"',
            f'"{test_memory}"',
        )
        with open(rendered_verification_top, 'w', encoding='utf-8') as file:
            file.write(rendered_text)

        rendered_verification_tb = build_path / 'verification_tb.vhd'
        with open(os.path.join(INTERNAL_DIR, 'verification_tb.vhd'), 'r', encoding='utf-8') as file:
            tb_text = file.read()
        tb_text = tb_text.replace(
            'if cycle_count > 2000 then',
            f'if cycle_count > {int(simulation_cycles)} then',
        )
        report_path = build_path / 'vhdl_directed_ack_report.txt'
        if directed_vhdl:
            if any(char in str(report_path) for char in '\r\n'):
                raise ValueError('VHDL directed report path contains newline')
            rendered_text, tb_text = _vhdl_directed_bench(
                rendered_text, tb_text, report_path=report_path,
                final_write=vhdl_final_write, cycles=int(simulation_cycles),
            )
            rendered_verification_top.write_text(rendered_text, encoding='utf-8')
            report_path.unlink(missing_ok=True)
        elif vhdl_core_memory_wait is not None or vhdl_data_memory_wait is not None:
            rendered_text, tb_text = _vhdl_ack_gated_signature(rendered_text, tb_text)
            rendered_verification_top.write_text(rendered_text, encoding='utf-8')
        if standard == '93c':
            tb_text = tb_text.replace('use std.env.all;', '')
            tb_text = tb_text.replace('        stop;', '        wait;')
        with open(rendered_verification_tb, 'w', encoding='utf-8') as file:
            file.write(tb_text)

        bundled_memory = Path(INTERNAL_DIR) / 'memory.vhd'
        if t02x_bundled_sink_contract:
            compiled_memory = build_path / 't02x_bundled_memory.vhd'
            shutil.copyfile(bundled_memory, compiled_memory)
        else:
            compiled_memory = bundled_memory
        harness_files = [
            str(wrapper),
            str(compiled_memory) if t02x_bundled_sink_contract else os.path.join(INTERNAL_DIR, 'memory.vhd'),
            str(rendered_verification_top),
            str(rendered_verification_tb),
        ]
        commands = []
        if vhdl_source_libraries is not None:
            if len(vhdl_source_libraries) != len(files_list):
                raise ValueError('VHDL source/library count differs')
            default_library = vhdl_work_library or 'work'
            source_groups: list[tuple[str, list[str]]] = []
            for source, declared_library in zip(files_list, vhdl_source_libraries):
                library = declared_library or default_library
                if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]*', library):
                    raise ValueError(f'Invalid VHDL source library: {library!r}')
                if source_groups and source_groups[-1][0] == library:
                    source_groups[-1][1].append(source)
                else:
                    source_groups.append((library, [source]))
            for library, group_files in source_groups:
                commands.append((
                    'compile',
                    ['ghdl', '-i', std_flag, *compatibility_flags, f'--work={library}',
                     f'--workdir={build_path}', f'-P{build_path}',
                     *(extra_flags or []), *group_files],
                ))
            simulation_files = harness_files
        elif vhdl_work_library and vhdl_work_library.lower() != 'work':
            commands.append((
                'compile',
                [
                    'ghdl',
                    '-i',
                    std_flag,
                    *compatibility_flags,
                    f'--work={vhdl_work_library}',
                    f'--workdir={build_path}',
                    f'-P{build_path}',
                    *(extra_flags or []),
                    *files_list,
                ],
            ))
            simulation_files = harness_files
        else:
            simulation_files = list(files_list) + harness_files

        commands.extend([
            (
                'compile',
                [
                'ghdl',
                '-i',
                std_flag,
                *compatibility_flags,
                '--work=work',
                f'--workdir={build_path}',
                f'-P{build_path}',
                *(extra_flags or []),
                *simulation_files,
                ],
            ),
            (
                'compile',
                [
                'ghdl',
                '-m',
                std_flag,
                *compatibility_flags,
                '--work=work',
                f'--workdir={build_path}',
                f'-P{build_path}',
                *(extra_flags or []),
                'verification_tb',
                ],
            ),
            (
                'runtime',
                [
                'ghdl',
                '-r',
                std_flag,
                *compatibility_flags,
                '--work=work',
                f'--workdir={build_path}',
                f'-P{build_path}',
                *(extra_flags or []),
                'verification_tb',
                *(['--assert-level=error'] if simulation_mode == 'strict' else []),
                f'--vcd={vcd_path}',
                *([f'--stop-time={int(simulation_cycles) * 10 + 20}ns']
                  if standard == '93c' else []),
                ],
            ),
        ])
        bundled_sink_receipt = None
        if t02x_bundled_sink_contract:
            memory_source = bundled_memory
            matching = [argv for stage, argv in commands
                        if stage == 'compile' and str(compiled_memory) in argv]
            if len(matching) != 1:
                raise ValueError('T02x bundled sink requires one exact GHDL memory compile')
            bundled_sink_receipt = _t02x_bundled_sink_receipt(
                cpu_name, is_vhdl, second_memory, memory_source, compiled_memory,
                rendered_verification_top, matching[0],
                [Path(path) for path in files_list] + [wrapper],
            )
        stdout_all = []
        stderr_all = []
        def assert_bundled_sink_bytes() -> None:
            if bundled_sink_receipt is None:
                return
            if (hashlib.sha256(compiled_memory.read_bytes()).hexdigest() !=
                    bundled_sink_receipt['memory_sha256'] or
                    hashlib.sha256(rendered_verification_top.read_bytes()).hexdigest() !=
                    bundled_sink_receipt['rendered_top_sha256']):
                raise ValueError('T02x bundled sink job bytes changed during GHDL')

        for stage, cmd in commands:
            assert_bundled_sink_bytes()
            proc = _run_capture(cmd, build_path, env=env, timeout=timeout)
            assert_bundled_sink_bytes()
            stdout_all.append(proc.stdout)
            stderr_all.append(proc.stderr)
            if proc.returncode != 0:
                if proc.returncode == 124:
                    status = 'timeout'
                else:
                    status = 'compile_error' if stage == 'compile' else 'runtime_error'
                return finish(
                    cpu_name,
                    wrapper,
                    config_path,
                    status,
                    stage,
                    proc.stderr.strip() or proc.stdout.strip() or f'Command failed with status {proc.returncode}',
                    '\n'.join(stdout_all),
                    '\n'.join(stderr_all),
                    cmd,
                    vcd_path,
                    smoke_only=directed_vhdl,
                    directed_validation=(directed_result('failed',
                        f'VHDL directed {stage} failed before report validation',
                        workload_id=directed_workload) if directed_vhdl else None),
                    bundled_sink_receipt=bundled_sink_receipt,
                )
        stdout = '\n'.join(stdout_all)
        if directed_vhdl:
            report = report_path.read_text(encoding='utf-8') if report_path.is_file() else ''
            records = report.splitlines()
            signature_count = records.count('HARNESS_SIGNATURE')
            completion_count = records.count('HARNESS_COMPLETE')
            unknown = [line for line in records if not line.startswith(('VHDL_ACCEPT:', 'VHDL_RESPONSE:'))
                       and line not in ('HARNESS_SIGNATURE', 'HARNESS_COMPLETE')]
            parsed = parse_vhdl_ack_events(report)
            comparison = compare_vhdl_ack(vhdl_expected_ack_events, parsed)
            signature_found = signature_count == 1
            complete = completion_count == 1
            passed = (comparison.status == 'pass' and signature_found and complete
                      and not unknown)
            reason = (comparison.reason if comparison.status != 'pass' else
                      'missing or duplicate trusted signature/completion marker' if not
                      (signature_found and complete) else
                      'unknown trusted report record' if unknown else
                      'VHDL harness ACK sequence, signature, and final write passed')
            directed_validation = directed_result(
                'passed' if passed else 'failed', reason,
                workload_id=directed_workload,
                monitor_status='passed' if signature_found and complete else 'failed',
                oracle_status=comparison.status,
                accepted_count=comparison.observed_count,
                response_count=comparison.observed_count,
                completion_count=completion_count,
                expected_events=[{
                    'we': event.we, 'addr': event.addr, 'wdata': event.wdata,
                    'rdata': event.rdata,
                } for event in vhdl_expected_ack_events],
                observed_events=[{
                    'we': event.we, 'addr': event.addr, 'wdata': event.wdata,
                    'rdata': event.rdata, 'cycle': event.cycle,
                } for event in parsed.events],
                response_events=[{
                    'rdata': event.rdata, 'cycle': event.cycle,
                } for event in parsed.events],
            )
            directed_validation.update({
                'observed_count': comparison.observed_count,
                'expected_count': comparison.expected_count,
                'first_mismatch': comparison.first_mismatch,
                'comparison_status': comparison.status,
                'signature_count': signature_count,
                'completion_count': completion_count,
                'report_path': str(report_path),
            })
            return finish(
                cpu_name, wrapper, config_path,
                'pass' if passed else 'directed_failed', 'directed', reason,
                stdout, '\n'.join(stderr_all), commands[-1][1], vcd_path,
                smoke_only=not passed, signature_found=signature_found,
                directed_validation=directed_validation,
                bundled_sink_receipt=bundled_sink_receipt,
            )
        if 'Expected output reached' in stdout:
            # VHDL signature success is smoke-only / signature-only: behavioral
            # validation remains unsupported until an equivalent
            # accepted-transaction oracle exists.
            return finish(
                cpu_name,
                wrapper,
                config_path,
                'pass',
                'signature',
                'VHDL signature found (smoke-only/signature-only); not behavioral validation.',
                stdout,
                '\n'.join(stderr_all),
                commands[-1][1],
                vcd_path,
                smoke_only=True,
                signature_found=True,
                directed_validation=(
                    directed_result('unsupported', 'VHDL lacks equivalent response-edge evidence',
                                    workload_id=directed_workload)
                    if directed_workload is not None else None
                ),
                bundled_sink_receipt=bundled_sink_receipt,
            )
        return finish(
            cpu_name,
            wrapper,
            config_path,
            'signature_missing',
            'signature',
            'VHDL simulation ran but expected signature not found (signature-only validation).',
            stdout,
            '\n'.join(stderr_all),
            commands[-1][1],
            vcd_path,
            smoke_only=directed_workload is not None,
            signature_found=False,
            directed_validation=(
                directed_result('unsupported', 'VHDL lacks equivalent response-edge evidence',
                                workload_id=directed_workload)
                if directed_workload is not None else None
            ),
            bundled_sink_receipt=bundled_sink_receipt,
            )

    rendered_verification_top = build_path / 'verification_top.sv'
    verification_text = bundled_sink_sources.get('verification_top.sv')
    if verification_text is None:
        verification_text = (Path(INTERNAL_DIR) / 'verification_top.sv').read_text(
            encoding='utf-8'
        )
    verification_text = verification_text.replace(
        '"processor_ci_connector/internal/memory.hex"',
        f'"{test_memory}"',
    )
    if test_data_memory is not None:
        second_memory_token = '.MEMORY_FILE (""),'
        second_instance_marker = ') SecondMemory ('
        marker_at = verification_text.find(second_instance_marker)
        block_at = verification_text.rfind('Memory #(', 0, marker_at)
        if (verification_text.count(second_instance_marker) != 1
                or verification_text.count(second_memory_token) != 1
                or marker_at < 0 or block_at < 0
                or verification_text[block_at:marker_at].count(second_memory_token) != 1):
            raise ValueError('Expected exactly one SecondMemory empty MEMORY_FILE token')
        token_at = verification_text.index(second_memory_token, block_at, marker_at)
        verification_text = (
            verification_text[:token_at]
            + f'.MEMORY_FILE ("{test_data_memory}"),'
            + verification_text[token_at + len(second_memory_token):]
        )

    wrapper_text = wrapper.read_text(encoding='utf-8', errors='ignore')
    if _HIGH_INSTRUCTION_MEMORY_PORT.search(wrapper_text):
        verification_text = verification_text.replace(
            'logic [31:0] core_data_in;  // Dados de saída (para leitura)',
            'logic [31:0] core_data_in;  // Dados de saída (para leitura)\n'
            'logic [31:0] core_data_in_hi;',
            1,
        )
        verification_text = verification_text.replace(
            '.core_data_in      (core_data_in),',
            '.core_data_in      (core_data_in),\n'
            '    .core_data_in_hi   (core_data_in_hi),',
            1,
        )
        high_memory = '''
logic high_memory_ack;
Memory #(
    .MEMORY_FILE ("processor_ci_connector/internal/memory.hex"),
    .MEMORY_SIZE (4096)
) HighInstructionMemory (
    .clk    (clk),
    .cyc_i  (core_cyc),
    .stb_i  (core_stb),
    .we_i   (1'b0),
    .sel_i  (4'b1111),
    .addr_i (core_addr + 32'd4),
    .data_i (32'b0),
    .data_o (core_data_in_hi),
    .ack_o  (high_memory_ack)
);
'''
        verification_text = verification_text.replace(
            'endmodule', high_memory + '\nendmodule', 1
        )
        verification_text = verification_text.replace(
            '"processor_ci_connector/internal/memory.hex"',
            f'"{test_memory}"',
        )

    has_core_memory_module = False
    for source_file in files_list:
        try:
            source_text = Path(source_file).read_text(encoding='utf-8', errors='ignore')
        except OSError:
            continue
        if re.search(r'\bmodule\s+Memory\b', source_text):
            has_core_memory_module = True
            break

    memory_module_name = 'ProcessorCIMemory' if has_core_memory_module else 'Memory'
    if has_core_memory_module:
        verification_text = verification_text.replace('Memory #(', 'ProcessorCIMemory #(')
    with open(rendered_verification_top, 'w', encoding='utf-8') as file:
        file.write(verification_text)

    rendered_memory = build_path / f'{memory_module_name.lower()}.sv'
    memory_text = bundled_sink_sources.get('memory.sv')
    if memory_text is None:
        memory_text = (Path(INTERNAL_DIR) / 'memory.sv').read_text(encoding='utf-8')
    if has_core_memory_module:
        memory_text = memory_text.replace('module Memory #(', 'module ProcessorCIMemory #(')
    with open(rendered_memory, 'w', encoding='utf-8') as file:
        file.write(memory_text)

    selected_axi4lite_adapter = os.path.join(INTERNAL_DIR, 'axi4lite_to_wishbone.sv')
    if sv_dual_bundled_sink_contract:
        selected_axi4lite_adapter = str(build_path / 'axi4lite_to_wishbone.sv')
        Path(selected_axi4lite_adapter).write_text(
            bundled_sink_sources['axi4lite_to_wishbone.sv'], encoding='utf-8')

    # Parse the harness before the wrapper. Wrapper-local preprocessor defines
    # must not silently select which bus the harness monitors; the explicit
    # validator flags/configuration are authoritative.
    simulation_files = list(files_list) + [
        str(rendered_verification_top),
        str(wrapper),
        str(rendered_memory),
        os.path.join(INTERNAL_DIR, 'axi4_to_wishbone.sv'),
        selected_axi4lite_adapter,
        os.path.join(INTERNAL_DIR, 'ahblite_to_wishbone.sv'),
    ]
    wrapper_include_flag = f'-I{wrapper.parent}'
    effective_include_flags = list(include_flags)
    if wrapper_include_flag not in effective_include_flags:
        effective_include_flags.append(wrapper_include_flag)

    validation_extra_flags = [
        flag for flag in (extra_flags or []) if flag not in {'--lint-only'}
    ]

    # Built-in Verilator controls and scaffold, in the exact order the
    # compatibility command has always used. This segment is the byte-for-byte
    # compatibility contract: keep its order and contents stable.
    builtin_cmd = [
        'verilator',
        '--cc',
        '--exe',
        '--build',
        '--trace',
        '--no-assert',
        '--timing',
        '--bbox-unsup',
        '-Wno-fatal',
        '-DSIMULATION',
        '-DSYNTHESIS',
        '-DSYNTH',
        '-DEN_EXCEPT',
        '-DEN_RVZICSR',
        '-Wall',
        '-Wno-PROCASSWIRE',
        '-Wno-UNOPTFLAT',
        '-Wno-IMPLICIT',
        '-Wno-TIMESCALEMOD',
        '-Wno-UNUSED',
        '-Wno-EOFNEWLINE',
        '-Wno-DECLFILENAME',
        '-Wno-DEFOVERRIDE',
        '-Wno-PINCONNECTEMPTY',
        '-Wno-PINMISSING',
        '-Wno-WIDTHEXPAND',
        '-Wno-IMPLICITSTATIC',
        '-Wno-MODDUP',
        '-Wno-style',
        '-Wno-BLKANDNBLK',
        '-Wno-SYMRSVDWORD',
        '-Wno-STMTDLY',
        '-Wno-SELRANGE',
        '--top-module',
        'verification_top',
        '--quiet',
        '--Mdir',
        'build',
    ]
    if simulation_mode == 'strict':
        # Strict opt-in omits the unreviewed built-in controls and keeps only
        # -DSIMULATION and -Wall of the built-in defines/warnings. The filter
        # applies only to this built-in segment; caller extra_flags append
        # after it and are never filtered or reinterpreted, except that the
        # forbidden caller tokens in
        # _STRICT_FORBIDDEN_CALLER_TOKENS were already rejected with a
        # ValueError before any build or subprocess work.
        builtin_cmd = [
            flag for flag in builtin_cmd
            if flag not in _STRICT_OMITTED_BUILTIN_CONTROLS
        ]

    verilator_cmd = builtin_cmd + [
        *validation_extra_flags,
        os.path.join(INTERNAL_DIR, 'soc_main.cpp'),
        *simulation_files,
        *effective_include_flags,
        '-CFLAGS',
        '-std=c++17',
    ]
    if second_memory:
        verilator_cmd.append('-DENABLE_SECOND_MEMORY')
        verilator_cmd.append(f'-DRVBENCH_DATA_MEM_WIDTH={data_memory_width}')
    if sv_dual_bundled_sink_contract:
        verilator_cmd.append('-DWRAPPER_SV_DUAL_CANCEL_SINK')

    compile_proc = _run_capture(verilator_cmd, build_path, env=env, timeout=timeout)
    if compile_proc.returncode != 0:
        status = 'timeout' if compile_proc.returncode == 124 else 'compile_error'
        return finish(
            cpu_name,
            wrapper,
            config_path,
            status,
            'compile',
            compile_proc.stderr.strip() or compile_proc.stdout.strip() or f'Verilator failed with status {compile_proc.returncode}',
            compile_proc.stdout,
            compile_proc.stderr,
            verilator_cmd,
            vcd_path,
        )

    sim_executable = build_path / 'build' / 'Vverification_top'
    if not sim_executable.exists():
        return finish(
            cpu_name,
            wrapper,
            config_path,
            'build_error',
            'build',
            f'Simulation executable not found: {sim_executable}',
            compile_proc.stdout,
            compile_proc.stderr,
            verilator_cmd,
            vcd_path,
        )

    sim_proc = _run_capture(
        [str(sim_executable), f'+MEMORY_HEX={test_memory}'],
        build_path, env=env, timeout=timeout,
    )
    if sim_proc.returncode != 0:
        status = 'timeout' if sim_proc.returncode == 124 else 'runtime_error'
        return finish(
            cpu_name,
            wrapper,
            config_path,
            status,
            'runtime',
            sim_proc.stderr.strip() or sim_proc.stdout.strip() or f'Simulation failed with status {sim_proc.returncode}',
            sim_proc.stdout,
            sim_proc.stderr,
            [str(sim_executable)],
            vcd_path,
        )

    signature_found = _parse_signature(sim_proc.stdout)
    transaction_validation = _validate_transactions(sim_proc.stdout)
    if directed_workload is None:
        directed_validation = directed_result('unknown', 'no directed workload selected')
    elif directed_workload not in KNOWN_WORKLOAD_IDS:
        directed_validation = directed_result(
            'unsupported', 'unknown directed workload', workload_id=directed_workload
        )
    else:
        # The caller explicitly names the workload; never infer one from
        # HDL flags or simulation content.
        directed_validation = assess_directed(
            sim_proc.stdout, signature_found=signature_found,
            workload_id=directed_workload,
        )

    if directed_validation['status'] == 'passed':
        # The profile label is read from the explicit WorkloadPlan selected
        # by the caller's workload ID; it is never re-derived from the ID or
        # from simulation content, and no per-ID branch is needed here.
        profile = workload_label(directed_workload) or 'unknown'
        return finish(
            cpu_name, wrapper, config_path, 'pass', 'directed',
            f'Named synthetic {profile} directed workload passed; '
            'not real-core qualification.',
            sim_proc.stdout, sim_proc.stderr, [str(sim_executable)], vcd_path,
            smoke_only=False, signature_found=True,
            transaction_validation=transaction_validation,
            directed_validation=directed_validation,
        )
    if directed_validation['status'] == 'failed':
        return finish(
            cpu_name, wrapper, config_path, 'directed_failed', 'directed',
            directed_validation['reason'], sim_proc.stdout, sim_proc.stderr,
            [str(sim_executable)], vcd_path,
            smoke_only=True, signature_found=signature_found,
            transaction_validation=transaction_validation,
            directed_validation=directed_validation,
        )

    if signature_found:
        # A signature-only success is smoke-only. trace_consistent
        # (when true) is trace-level evidence only: ordered cycles plus an
        # END_OF_SIM marker. It is NOT protocol validation (no expected
        # address/data/mask or one-response handshake invariant) and never a
        # full behavioral pass.
        evidence = (
            'trace-level consistency evidence (ordered transactions + end-of-sim marker)'
            if transaction_validation['trace_consistent']
            else 'trace-level validation not satisfied'
        )
        return finish(
            cpu_name,
            wrapper,
            config_path,
            'pass',
            'runtime',
            f'Signature found (smoke-only/signature-only); {evidence}; not protocol validation.',
            sim_proc.stdout,
            sim_proc.stderr,
            [str(sim_executable)],
            vcd_path,
            smoke_only=True,
            signature_found=True,
            transaction_validation=transaction_validation,
            directed_validation=directed_validation,
        )

    return finish(
        cpu_name,
        wrapper,
        config_path,
        'signature_missing',
        'signature',
        'Simulation ran but expected signature not found',
        sim_proc.stdout,
        sim_proc.stderr,
        [str(sim_executable)],
        vcd_path,
        smoke_only=False,
        signature_found=False,
        transaction_validation=transaction_validation,
        directed_validation=directed_validation,
    )


def _ghdl_work_library(cpu_name: str, work_lib: str | None = None) -> str:
    """Return a basic VHDL identifier suitable for GHDL's work library."""
    requested = str(work_lib or cpu_name)
    normalized = re.sub(r'[^A-Za-z0-9_]', '_', requested)
    normalized = re.sub(r'_+', '_', normalized).strip('_')
    if not normalized:
        normalized = 'processor'
    if not normalized[0].isalpha():
        normalized = f'processor_{normalized}'
    return normalized


def run_ghdl_import(cpu_name, vhdl_files, work_lib: str | None = None):
    """Importar todos os arquivos VHDL com GHDL -i."""
    logger.info('Importing VHDL files with GHDL (-i)...')
    work_name = _ghdl_work_library(cpu_name, work_lib)
    for work_file in Path(BUILD_DIR).glob(f'{work_name.lower()}-obj*.cf'):
        work_file.unlink()
    cmd = [
        'ghdl',
        '-i',
        '--std=08',
        f'--work={work_name}',
        f'--workdir={BUILD_DIR}',
        f'-P{BUILD_DIR}',
    ] + list(map(str, vhdl_files))
    logger.debug(f"[CMD] {' '.join(cmd)}")
    subprocess.run(cmd, check=True)


def run_ghdl_elaborate(cpu_name, top_module, work_lib: str | None = None, extra_flags: list[str] | None = None):
    """Elaborar com GHDL -m."""
    logger.info('Elaborating project with GHDL (-m)...')
    work_name = _ghdl_work_library(cpu_name, work_lib)
    print(f'Extra flags: {extra_flags}')
    cmd = [
        'ghdl',
        '-m',
        '--std=08',
        *(extra_flags or []),
        f'--work={work_name}',
        f'--workdir={BUILD_DIR}',
        f'-P{BUILD_DIR}',
        f'{top_module}', 
    ]
    print(f'Command: {" ".join(cmd)}')
    logger.debug(f"[CMD] {' '.join(cmd)}")
    subprocess.run(cmd, check=True)


def run_ghdl_simulate(cpu_name, top_module, work_lib: str | None = None, extra_flags: list[str] | None = None):
    """Executar simulação VHDL com GHDL -r."""
    logger.info('Running simulation with GHDL (-r)...')
    work_name = _ghdl_work_library(cpu_name, work_lib)
    print(f'Extra flags: {extra_flags}')
    cmd = [
        'ghdl',
        '-r',
        '--std=08',
        *(extra_flags or []),
        f'--work={work_name}',
        f'--workdir={BUILD_DIR}',
        f'-P{BUILD_DIR}',
        f'{top_module}',
    ]
    print(f'Command: {" ".join(cmd)}')
    logger.debug(f"[CMD] {' '.join(cmd)}")
    subprocess.run(cmd, check=True)


def synthesize_to_verilog(cpu_name, output_file, top_module, extra_flags: list[str]):
    """Sintetizar o VHDL com GHDL para Verilog."""
    logger.info(f'Synthesizing {cpu_name} to Verilog...')
    cmd = [
        'ghdl',
        'synth',
        '--latches',
        '--std=08',
        *(extra_flags or []),
        f'--work={_ghdl_work_library(cpu_name)}',
        f'--workdir={BUILD_DIR}',
        f'-P{BUILD_DIR}',
        '--out=verilog',
        top_module,
    ]
    logger.debug(f"[CMD] {' '.join(cmd)} > {output_file}")
    with open(output_file, 'w') as f:
        subprocess.run(cmd, stdout=f, check=True)

    # GHDL preserves VHDL instance labels in its Verilog output. Labels such
    # as ``reg`` are legal VHDL but reserved Verilog keywords, producing text
    # that Verilator cannot parse. Rename only identifiers in the syntactic
    # module-instance position: <module_type> <instance_name> (.
    synthesized = Path(output_file).read_text(encoding='utf-8')
    # GHDL represents undriven VHDL values with a non-Verilog placeholder.
    # Preserve their unknown semantics using SystemVerilog's unsized unbased
    # literal so downstream tools can parse the synthesized netlist.
    synthesized = synthesized.replace('<unassigned>', "'x")
    reserved_pattern = '|'.join(
        sorted((re.escape(word) for word in KEYWORDS), key=len, reverse=True)
    )
    instance_pattern = re.compile(
        rf'^(\s*[A-Za-z_]\w*\s+)({reserved_pattern})(\s*\()',
        flags=re.MULTILINE,
    )
    renamed = set(instance_pattern.findall(synthesized))
    synthesized = instance_pattern.sub(r'\1\2_inst\3', synthesized)
    Path(output_file).write_text(synthesized, encoding='utf-8')
    if renamed:
        logger.info(
            'Renamed %d synthesized instance label(s) that used Verilog keywords',
            len(renamed),
        )


def convert_to_verilog(cpu_name, vhdl_files, top_module, output_file, extra_flags: list[str] | None = None):
    run_ghdl_import(cpu_name, vhdl_files)
    run_ghdl_elaborate(cpu_name, top_module, extra_flags=extra_flags)
    synthesize_to_verilog(cpu_name, output_file, top_module, extra_flags=extra_flags)


def search_files(text_lines: str, files: list[str]):
    modules = set()
    pattern = re.compile(r'(\w+)\s*(\w+)\s*\(')

    # Verilog/SystemVerilog module pattern
    module_pattern = re.compile(r'^\s*module\s+(\w+)\s*\(')
    # VHDL entity pattern
    entity_pattern = re.compile(r'^\s*entity\s+(\w+)\s+is\b', re.IGNORECASE)

    extensions = ['.sv', '.v', '.vh', '.vhd', '.vhdl']

    for line in text_lines:
        if line.strip() == '' or line.startswith('`line'):
            continue
        strip = line.strip()
        out = pattern.search(strip)
        module_out = module_pattern.search(strip)
        entity_out = entity_pattern.search(strip)

        # Verilog/SystemVerilog module detection
        if strip.endswith('#('):
            split = strip.split(' ')
            if 'module' in split[0]:
                modules.add(split[1])
            else:
                modules.add(split[0])

        elif ' #(' in strip:
            split = strip.split(' ')
            if 'module' in split[0]:
                modules.add(split[1])
            else:
                modules.add(split[0])
        else:
            if module_out:
                modules.add(module_out.group(1))
            elif entity_out:
                # VHDL entity detected
                modules.add(entity_out.group(1))
            elif out and out.group(1).casefold() not in {
                'module', 'function', 'task', 'if', 'else', 'for', 'while',
                'case', 'always', 'always_comb', 'always_ff', 'always_latch',
            }:
                # Accept complete one-line instantiations as well as headers
                # ending in "(". The former is the common style in small RTL
                # cores and was previously invisible to dependency discovery.
                modules.add(out.group(1))

    found_files = set()

    # Check if we have any VHDL files in the file list
    has_vhdl_files = any(f.lower().endswith(('.vhd', '.vhdl')) for f in files)

    # Create patterns based on file types present
    hdl_file_patterns = {}
    for name in modules:
        # Always create Verilog/SystemVerilog module pattern
        hdl_file_patterns[f'module_{name}'] = re.compile(
            rf'^\s*module\s+{re.escape(name)}\b', re.IGNORECASE | re.MULTILINE
        )
        # Only create VHDL entity pattern if we have VHDL files
        if has_vhdl_files:
            hdl_file_patterns[f'entity_{name}'] = re.compile(
                rf'^\s*entity\s+{re.escape(name)}\s+is\b',
                re.IGNORECASE | re.MULTILINE,
            )

    for file_path in files:
        try:
            with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                content = f.read()
                if any(
                    pattern.search(content)
                    for pattern in hdl_file_patterns.values()
                ):
                    found_files.add(os.path.abspath(file_path))
        except Exception:
            pass  # ignora erros de leitura

    return sorted(found_files)


def discover_verilog_dependencies(
    preprocessed_lines: list[str], initial_files: list[str], processor_path: str
) -> list[str]:
    """Find the transitive HDL dependency closure from module instantiations."""
    root = Path(processor_path)
    candidates = [
        str(path.resolve())
        for path in root.rglob('*')
        if path.is_file()
        and path.suffix.casefold() in {'.v', '.sv', '.vh'}
        and '.git' not in path.parts
    ]
    selected = {str(Path(path).resolve()) for path in initial_files}
    frontier = list(preprocessed_lines)
    while frontier:
        discovered = set(search_files(frontier, candidates)) - selected
        if not discovered:
            break
        selected.update(discovered)
        frontier = []
        for path in sorted(discovered):
            try:
                frontier.extend(
                    Path(path).read_text(
                        encoding='utf-8', errors='ignore'
                    ).splitlines()
                )
            except OSError:
                continue
    return sorted(selected)


def process_verilog(
    cpu_name: str,
    top_module: str,
    files: list[str],
    include_dirs: list[str],
    extra_flags: list[str],
    processor_path,
    context: int = 20,
    convert_to_verilog2005: bool = False,
    format_code: bool = False,
    get_files_in_project: bool = False,
):
    processor_path = os.path.abspath(processor_path)
    vhdl_files = []
    other_files = []

    os.makedirs(BUILD_DIR, exist_ok=True)

    for file_rel in files:
        src_file = os.path.join(processor_path, file_rel)
        if not os.path.exists(src_file):
            logger.warning(f'File not found: {src_file}')
            continue
        if file_rel.strip().split('.')[-1].lower() in ['vhdl', 'vhd']:
            vhdl_files.append(str(src_file))
        else:
            other_files.append(str(src_file))

    if vhdl_files:
        logger.debug('Found VHDL files:')
        for vhdl_file in vhdl_files:
            logger.debug(f' - {vhdl_file}')
        logger.info('Converting VHDL files to Verilog...')
        os.makedirs(BUILD_DIR, exist_ok=True)
        verilog_output = os.path.join(BUILD_DIR, f'{cpu_name}.v')
        convert_to_verilog(
            cpu_name,
            vhdl_files,
            top_module,
            verilog_output,
            extra_flags=extra_flags,
        )

        other_files.append(str(verilog_output))

    include_flags = []

    for inc_dir in include_dirs:
        inc_path = os.path.join(processor_path, inc_dir)
        if os.path.exists(inc_path):
            include_flags.append(f'-I{inc_path}')
        else:
            logger.warning(f'Include directory not found: {inc_path}')

    # Local headers commonly live beside the configured sources. Treat the
    # checkout root as an implicit include directory without changing configs.
    root_include_flag = f'-I{processor_path}'
    if root_include_flag not in include_flags:
        include_flags.append(root_include_flag)

    logger.info('Preprocessing Verilog files with Verilator...')

    # Mode-selection flags such as --lint-only suppress -E output and therefore
    # cannot be forwarded to the preprocessing phase. They remain available to
    # the later validation compile.
    preprocess_extra_flags = [
        flag for flag in (extra_flags or []) if flag not in {'--lint-only'}
    ]

    verilator_preprocess_cmd = [
        'verilator',
        '-E',  # pré-processamento
        '--top-module',
        f'{top_module}',
        '-DSIMULATION',
        '-DSYNTHESIS',
        '-DSYNTH',
        '-DEN_EXCEPT',
        '-DEN_RVZICSR',
        '--quiet',
        '-Wall',
        '-Wno-fatal',
        '-Wno-EOFNEWLINE',
        '-Wno-UNOPTFLAT',
        '-Wno-IMPLICIT',
        '-Wno-TIMESCALEMOD',
        '-Wno-UNUSED',
        *other_files,
        *include_flags,
        *(preprocess_extra_flags if not vhdl_files else []),
    ]

    # Executa o comando e captura a saída
    proc = subprocess.run(
        verilator_preprocess_cmd, capture_output=True, text=True
    )

    if proc.returncode != 0:
        raise subprocess.CalledProcessError(
            proc.returncode,
            verilator_preprocess_cmd,
            output=proc.stdout,
            stderr=proc.stderr,
        )

    output = proc.stdout
    if not output.strip():
        raise ValueError(
            'Verilator preprocessing produced no HDL output: '
            + ' '.join(verilator_preprocess_cmd)
        )

    if convert_to_verilog2005:
        logger.info('Converting to Verilog 2005 with verilog2verilog...')
        sv2v_cmd = ['sv2v']
        proc2 = subprocess.run(
            sv2v_cmd, input=output, capture_output=True, text=True
        )
        output = proc2.stdout

    if format_code:
        logger.info('Formatting Verilog code with Verible...')
        verible_cmd = ['verible-verilog-format', '--inplace', '--']
        proc3 = subprocess.run(
            verible_cmd, input=output, capture_output=True, text=True
        )
        output = proc3.stdout

    lines = output.splitlines()

    logging.debug(f'Verilator command: {" ".join(verilator_preprocess_cmd)}')

    logging.info('Filtering top module header...')

    header_lines = []
    inside_module = False
    inside_extended = False
    counter = 0
    top_string = f'module {top_module}'

    for line in lines:
        stripped = line.strip()
        if stripped == '' or stripped.startswith('`line'):
            continue
        if top_string in stripped:
            inside_module = True
        if inside_module:
            header_lines.append(line)
            if ');' in stripped:  # fim do header
                inside_extended = True
        if inside_extended:
            if counter == context:
                break
            counter += 1

    filtered_output = '\n'.join(
        line
        for line in lines
        if line.strip() != '' and not line.startswith('`line')
    )

    output_path = os.path.join(BUILD_DIR, f'{cpu_name}_processed.sv')

    logging.info(f'Saving processed Verilog code to {output_path}...')

    # Salva o resultado em um único arquivo
    with open(output_path, 'w') as f:
        f.write(filtered_output)

    header_str = '\n'.join(header_lines)
    if not header_str.strip():
        raise ValueError(
            f'Preprocessed output does not contain top module {top_module!r}'
        )

    files = []

    if get_files_in_project:
        files = discover_verilog_dependencies(lines, other_files, processor_path)

    return header_str, other_files, include_flags, files


def process_vhdl(
    cpu_name: str,
    top_module: str,
    files: list[str],
    include_dirs: list[str],
    extra_flags: list[str],
    processor_path,
    context: int = 20,
    get_files_in_project: bool = False,
):
    """
    Process VHDL files by extracting the entity header without conversion to Verilog.
    
    Args:
        cpu_name: Processor name
        top_module: Top entity name
        files: List of VHDL file paths
        include_dirs: List of include directories (mostly unused for VHDL)
        processor_path: Root path to processor source
        context: Number of context lines after entity declaration
        get_files_in_project: Whether to search for files in the project
    
    Returns:
        tuple: (header_str, vhdl_files, [], files)
    """
    processor_path = os.path.abspath(processor_path)
    vhdl_files = []
    
    os.makedirs(BUILD_DIR, exist_ok=True)
    
    for file_rel in files:
        src_file = os.path.join(processor_path, file_rel)
        if not os.path.exists(src_file):
            logger.warning(f'File not found: {src_file}')
            continue
        if file_rel.strip().split('.')[-1].lower() in ['vhdl', 'vhd']:
            vhdl_files.append(str(src_file))
    
    if not vhdl_files:
        logger.warning('No VHDL files found')
        return '', [], [], []
    
    logger.debug('Found VHDL files:')
    for vhdl_file in vhdl_files:
        logger.debug(f' - {vhdl_file}')
    
    # Read all VHDL files and extract the full entity declaration.
    header_lines = []
    found_entity = False
    
    for vhdl_file in vhdl_files:
        try:
            with open(vhdl_file, 'r', encoding='utf-8', errors='ignore') as f:
                content = f.read()
                lines = content.splitlines()

                # Look for the entity block directly in the file content so the
                # full generic/port declaration is preserved.
                normalized = re.sub(r'--.*$', '', content, flags=re.MULTILINE)
                entity_pattern = re.compile(
                    rf'\bentity\s+{re.escape(top_module)}\s+is\b',
                    re.IGNORECASE,
                )
                entity_match = entity_pattern.search(normalized)
                if not entity_match:
                    continue

                port_match = re.search(
                    r'\bport\s*\(', normalized[entity_match.end() :], re.IGNORECASE
                )
                if not port_match:
                    logger.warning(
                        f'Entity {top_module} found in {vhdl_file}, but no port block was located'
                    )
                    continue

                port_start = entity_match.end() + port_match.end()
                depth = 1
                port_end = None

                for index in range(port_start, len(normalized)):
                    char = normalized[index]
                    if char == '(':
                        depth += 1
                    elif char == ')':
                        depth -= 1
                        if depth == 0:
                            port_end = index
                            break

                if port_end is None:
                    logger.warning(
                        f'Entity {top_module} found in {vhdl_file}, but the port block was not closed'
                    )
                    continue

                # Preserve context clauses required by symbolic port types
                # (for example, ``use work.constants.all``). The wrapper's
                # component declaration is compiled in a different design
                # unit and therefore needs those clauses repeated.
                context_clauses = re.findall(
                    r'^\s*(?:library|use)\s+[^;]+;',
                    normalized[: entity_match.start()],
                    flags=re.IGNORECASE | re.MULTILINE,
                )
                entity_declaration = normalized[
                    entity_match.start() : port_end + 1
                ].strip()
                header_lines = [
                    '\n'.join(clause.strip() for clause in context_clauses),
                    entity_declaration,
                ]
                found_entity = True
                break
        except Exception as e:
            logger.warning(f'Error reading {vhdl_file}: {e}')
            continue
    
    if not found_entity:
        logger.warning(f'Entity {top_module} not found in VHDL files')
        return '', vhdl_files, [], vhdl_files
    
    header_str = '\n'.join(header_lines)
    
    files_found = []
    if get_files_in_project:
        # For VHDL, just return the processed files
        files_found = vhdl_files
    
    logger.debug(f'Extracted VHDL entity header:\n{header_str}')
    
    return header_str, vhdl_files, [], files_found


def simulate_to_check(
    cpu_name: str,
    files_list: list[str],
    include_flags: list[str],
    output_dir: str = 'outputs',
    second_memory: bool = False,
    is_vhdl: bool = False,
    extra_flags: list[str] | None = None,
    vhdl_work_library: str | None = None,
    vhdl_generics: dict[str, object] | None = None,
    vhdl_source_libraries: list[str | None] | None = None,
    vhdl_standard: str | None = None,
    t02x_bundled_sink_contract: bool = False,
    sv_dual_bundled_sink_contract: bool = False,
):
    result = validate_wrapper_simulation(
        cpu_name=cpu_name,
        files_list=files_list,
        include_flags=include_flags,
        output_dir=output_dir,
        second_memory=second_memory,
        is_vhdl=is_vhdl,
        build_dir=BUILD_DIR,
        extra_flags=extra_flags,
        vhdl_work_library=vhdl_work_library,
        vhdl_generics=vhdl_generics,
        vhdl_source_libraries=vhdl_source_libraries,
        vhdl_standard=vhdl_standard,
        **({'t02x_bundled_sink_contract': True}
           if t02x_bundled_sink_contract else {}),
        **({'sv_dual_bundled_sink_contract': True}
           if sv_dual_bundled_sink_contract else {}),
    )
    if result.get('bundled_sink_receipt') is not None:
        logger.info('T02x bundled sink job receipt: %s',
                    json.dumps(result['bundled_sink_receipt'], sort_keys=True))
    if result['status'] == 'pass':
        return True
    logger.error(
        'Wrapper simulation failed during %s (%s):\n%s',
        result.get('stage', 'unknown'),
        result.get('status', 'failure'),
        result.get('reason', 'Unknown simulation error'),
    )
    raise subprocess.CalledProcessError(
        1,
        result.get('command') or [],
        output=result.get('stdout_tail', ''),
        stderr=result.get('stderr_tail', '') or result.get('reason', ''),
    )

    # Legacy implementation kept below for reference; the structured API above
    # now owns the active simulation flow.
    if is_vhdl:
        logging.info('Compilando e executando simulação com GHDL...')
    else:
        logging.info('Compilando e executando simulação com Verilator...')

    current_dir = os.getcwd()
    if is_vhdl:
        top_module_file = os.path.join(current_dir, output_dir, f'{cpu_name}.vhd')
        rendered_verification_top = os.path.join(BUILD_DIR, 'verification_top.vhd')
        os.makedirs(BUILD_DIR, exist_ok=True)

        rendered_text = _render_vhdl_verification_top(second_memory)
        rendered_text = rendered_text.replace(
            '"/eda/processor_ci_connector/internal/memory.hex"',
            f'"{os.path.join(INTERNAL_DIR, "memory.hex")}"',
        )
        with open(rendered_verification_top, 'w', encoding='utf-8') as file:
            file.write(rendered_text)

        simulation_files = list(files_list)
        simulation_files.append(str(top_module_file))
        simulation_files += [
            os.path.join(INTERNAL_DIR, 'memory.vhd'),
            rendered_verification_top,
            os.path.join(INTERNAL_DIR, 'verification_tb.vhd'),
        ]

        run_ghdl_import(cpu_name, simulation_files, work_lib='work')
        run_ghdl_elaborate(cpu_name, 'verification_tb', work_lib='work')
        run_ghdl_simulate(cpu_name, 'verification_tb', work_lib='work')
        return

    top_module_file = f'{output_dir}/{cpu_name}.sv'
    top_module_file = os.path.join(current_dir, top_module_file)

    files_list.append(str(top_module_file))
    files_list += [
        os.path.join(INTERNAL_DIR, 'verification_top.sv'),
        os.path.join(INTERNAL_DIR, 'memory.sv'),
        os.path.join(INTERNAL_DIR, 'axi4_to_wishbone.sv'),
        os.path.join(INTERNAL_DIR, 'axi4lite_to_wishbone.sv'),
        os.path.join(INTERNAL_DIR, 'ahblite_to_wishbone.sv'),
    ]

    verilator_cmd = [
        'verilator',
        '--cc',
        '--exe',
        '--build',
        '--trace',
        '-Wno-fatal',
        '-DENABLE_SECOND_MEMORY' if second_memory else '',
        '-DSIMULATION',
        '-DSYNTHESIS',
        '-DSYNTH',
        '-DEN_EXCEPT',
        '-DEN_RVZICSR',
        '-Wall',
        '-Wno-UNOPTFLAT',
        '-Wno-IMPLICIT',
        '-Wno-TIMESCALEMOD',
        '-Wno-UNUSED',
        '--top-module',
        'verification_top',
        '--quiet',
        '--Mdir',
        'build',
        os.path.join(INTERNAL_DIR, 'soc_main.cpp'),
        *files_list,
        *include_flags,
        '-CFLAGS',
        '-std=c++17',
    ]

    if second_memory:
        verilator_cmd.append('-DENABLE_SECOND_MEMORY')

    logger.debug(f"[CMD] {' '.join(verilator_cmd)}")
    subprocess.run(verilator_cmd, check=True, cwd=BUILD_DIR)

    expected_output = (0x3C, 0x5)

    sim_executable = os.path.join(BUILD_DIR, 'build', 'Vverification_top')
    if os.path.exists(sim_executable):
        logger.info('Executando simulação...')
        result = subprocess.run(
            [str(sim_executable)], check=True, capture_output=True, text=True
        )
        lines = result.stdout.splitlines()

        logger.debug('Full simulation output:')

        for line in lines:
            logger.debug(f'Simulation output: {line}')

        ok = False
        for line in lines:
            values = line.strip().split(',')
            if len(values) != 3:
                logger.warning(f'Unexpected output line: {line}')
                continue
            addr_str, data_str, cycle_str = values
            addr = int(addr_str, 16)
            data = int(data_str, 16)
            cycle = int(cycle_str)
            if (addr, data) == expected_output:
                ok = True
                logger.info(f'Expected output found: {line}')
            else:
                logger.warning(f'Unexpected output: {line}')

        if ok:
            logger.info(
                'Simulation completed successfully. The CPU is functioning correctly.'
            )
            logger.info(
                f'Address: 0x{expected_output[0]:08X}, Data: 0x{expected_output[1]:08X}'
            )
            return True
        else:
            logger.error(
                'Simulation completed, but the expected output was not found.'
            )
            logger.error(
                f'Expected: Address 0x{expected_output[0]:08X}, Data: 0x{expected_output[1]:08X}'
            )
            logger.error('Check the logs above for more details.')
            return False
    else:
        logger.error('Simulation executable not found.')
        return False
