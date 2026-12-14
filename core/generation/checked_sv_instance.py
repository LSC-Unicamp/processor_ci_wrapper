"""Opt-in, direct-only SystemVerilog instance rendering from typed port evidence."""

from dataclasses import dataclass, replace
import hashlib
from pathlib import Path
import re
from typing import Mapping, Sequence

from core.interface_plan import (
    ConnectionPlan, EndpointPolicy, InterfaceSpec, OptionalInputTieOff,
    UnusedOptionalOutput, validate_direct_plan,
)
from core.make_wrapper import (
    _extract_verilog_module_header,
    _split_top_level_commas,
    generate_instance,
)
from core.verilator_port_evidence import PortEvidence, ResolvedParameter, observe_sv_top


@dataclass(frozen=True)
class CheckedSVInstance:
    instance: str
    assignments: str
    declarations: str
    evidence: PortEvidence


_PORT_DECLARATION = re.compile(
    r"(input|output)\s+(?:(?:wire|logic|reg|bit)\s+)?"
    r"(?:\[\s*(\d+)\s*:\s*(\d+)\s*\]\s*)?"
    r"([A-Za-z_]\w*)\s*\Z"
)
_INSTANCE_PORT = re.compile(r"^(\s*)\.([A-Za-z_]\w*)\s*\([^\n]*\)(,?)$", re.MULTILINE)
_SHA256_HEX = re.compile(r"[0-9a-fA-F]{64}")
_BOUNDED_PARAMETER = re.compile(r"parameter\s+(?:int|integer)\s+([A-Za-z_]\w*)\s*=\s*\d+\Z")
_PARAMETER_WIDTH_PORT = re.compile(
    r"(input|output)\s+(?:(?:wire|logic|reg|bit)\s+)?"
    r"\[\s*([A-Za-z_]\w*)\s*-\s*1\s*:\s*0\s*\]\s*([A-Za-z_]\w*)\s*\Z"
)
_PICO_WB_SHA256 = "0836050971b3c6cdd28ac3b1e5719a67fb645161912bef1e472e63995ceb0622"
_PICO_PARAMETER_NAMES = (
    "ENABLE_COUNTERS", "ENABLE_COUNTERS64", "ENABLE_REGS_16_31",
    "ENABLE_REGS_DUALPORT", "TWO_STAGE_SHIFT", "BARREL_SHIFTER",
    "TWO_CYCLE_COMPARE", "TWO_CYCLE_ALU", "COMPRESSED_ISA",
    "CATCH_MISALIGN", "CATCH_ILLINSN", "ENABLE_PCPI", "ENABLE_MUL",
    "ENABLE_FAST_MUL", "ENABLE_DIV", "ENABLE_IRQ", "ENABLE_IRQ_QREGS",
    "ENABLE_IRQ_TIMER", "ENABLE_TRACE", "REGS_INIT_ZERO", "MASKED_IRQ",
    "LATCHED_IRQ", "PROGADDR_RESET", "PROGADDR_IRQ", "STACKADDR",
)
# These three localparams are inside the exact pinned picorv32_wb source.
# Verilator exposes them with the selected top's parameter records, although
# they are not authored -G overrides.
_PICO_LOCAL_PARAMETER_VALUES = (("IDLE", 0), ("WBSTART", 1), ("WBEND", 2))
_PICO_PARAMETER_DECLARATION = re.compile(
    r"parameter\s*\[\s*(\d+)\s*:\s*(\d+)\s*\]\s*([A-Za-z_]\w*)\s*=\s*"
    r"(?:\d+|\d+'h\s*[0-9A-Fa-f_]+)\Z"
)
_PICO_PORTS = (
    ("trap", "output", 1),
    ("wb_rst_i", "input", 1), ("wb_clk_i", "input", 1),
    ("wbm_adr_o", "output", 32), ("wbm_dat_o", "output", 32),
    ("wbm_dat_i", "input", 32), ("wbm_we_o", "output", 1),
    ("wbm_sel_o", "output", 4), ("wbm_stb_o", "output", 1),
    ("wbm_ack_i", "input", 1), ("wbm_cyc_o", "output", 1),
    ("pcpi_valid", "output", 1), ("pcpi_insn", "output", 32),
    ("pcpi_rs1", "output", 32), ("pcpi_rs2", "output", 32),
    ("pcpi_wr", "input", 1), ("pcpi_rd", "input", 32),
    ("pcpi_wait", "input", 1), ("pcpi_ready", "input", 1),
    ("irq", "input", 32), ("eoi", "output", 32),
    ("trace_valid", "output", 1), ("trace_data", "output", 36),
    ("mem_instr", "output", 1),
)


def _selected_pinned_picorv32_header(
    code: str, source_pin: str | None, overrides: Mapping[str, int] | None,
    endpoint_policy: EndpointPolicy | None,
) -> tuple[tuple[str, int], ...]:
    """Admit only the exact pinned nonformal PicoRV32 Wishbone declaration."""
    if source_pin != _PICO_WB_SHA256 or hashlib.sha256(code.encode("utf-8")).hexdigest() != _PICO_WB_SHA256:
        raise ValueError("Pinned picorv32_wb source SHA-256 is required.")
    if endpoint_policy is None:
        raise ValueError("Pinned picorv32_wb requires an explicit endpoint policy.")
    matches = list(re.finditer(r"\bmodule\s+picorv32_wb\s*#\s*\(", code))
    if len(matches) != 1:
        raise ValueError("Expected exactly one pinned picorv32_wb module declaration.")
    header = _extract_verilog_module_header(code[matches[0].start():])
    if header is None or header[0] != "picorv32_wb":
        raise ValueError("Pinned picorv32_wb header is unavailable.")
    if not isinstance(overrides, Mapping):
        raise ValueError("Pinned picorv32_wb requires all explicit parameter values.")
    chunks = re.split(r",\s*(?=parameter\b)", header[1].strip())
    declared: list[tuple[str, int]] = []
    for chunk in chunks:
        match = _PICO_PARAMETER_DECLARATION.fullmatch(chunk.strip())
        if match is None:
            raise ValueError(f"Unsupported pinned picorv32_wb parameter: {chunk[:80]!r}.")
        width = abs(int(match[1]) - int(match[2])) + 1
        declared.append((match[3], width))
    if tuple(name for name, _ in declared) != _PICO_PARAMETER_NAMES or set(overrides) != set(_PICO_PARAMETER_NAMES):
        raise ValueError("Pinned picorv32_wb requires exactly 25 explicit parameter values.")
    selected: list[tuple[str, int]] = []
    for name, width in declared:
        value = overrides[name]
        if type(value) is not int or value < 0 or value.bit_length() > width:
            raise ValueError(f"Pinned picorv32_wb parameter {name!r} does not fit {width} bits.")
        selected.append((name, value))
    return tuple(selected)


def _require_pinned_pico_resolved_parameters(
    evidence: PortEvidence, selected: tuple[tuple[str, int], ...],
) -> None:
    """Match every pinned Pico override to the selected tool-resolved top."""
    records = evidence.resolved_parameters
    if (not isinstance(records, tuple) or
            len(records) != len(_PICO_PARAMETER_NAMES) + len(_PICO_LOCAL_PARAMETER_VALUES)
            or any(not isinstance(record, ResolvedParameter) or
                   not isinstance(record.name, str) or type(record.value) is not int
                   for record in records)):
        raise ValueError("Pinned picorv32_wb needs 25 selected and three source-local resolved parameter records.")
    actual = {record.name: record.value for record in records}
    expected = dict((*selected, *_PICO_LOCAL_PARAMETER_VALUES))
    if len(actual) != len(records) or actual != expected:
        raise ValueError("Pinned picorv32_wb resolved parameters differ from authored overrides.")


def _selected_bounded_parameters(params_block: str,
                                 overrides: Mapping[str, int] | None,
                                 source_pin: str | None) -> tuple[tuple[str, int], ...]:
    """Admit only fully selected positive integer parameters, never defaults."""
    if not params_block.strip():
        if overrides:
            raise ValueError("Parameter overrides require a parameterized checked top.")
        return ()
    if source_pin is None:
        raise ValueError("Parameterized checked rendering requires a source SHA-256 pin.")
    if not isinstance(overrides, Mapping):
        raise ValueError("Parameterized checked rendering requires explicit parameter values.")
    names: list[str] = []
    for chunk in _split_top_level_commas(params_block):
        match = _BOUNDED_PARAMETER.fullmatch(chunk.strip())
        if match is None or match[1] in names:
            raise ValueError(f"Unsupported bounded parameter declaration: {chunk.strip()!r}.")
        names.append(match[1])
    if not names or set(overrides) != set(names):
        raise ValueError("Every bounded parameter needs one explicit selected value.")
    selected = []
    for name in names:
        value = overrides[name]
        if type(value) is not int or not 1 <= value <= 4096:
            raise ValueError(f"Bounded parameter {name!r} needs a positive integer at most 4096.")
        selected.append((name, value))
    return tuple(selected)


def render_checked_sv_instance(
    source: Path,
    top: str,
    *,
    roles: Mapping[str, str],
    wrapper_spec: InterfaceSpec,
    plan: ConnectionPlan,
    parameter_overrides: Mapping[str, int] | None = None,
    expected_source_sha256: str | None = None,
    support_sources: Sequence[Path] = (),
    expected_support_sha256: Sequence[str] | None = None,
    endpoint_policy: EndpointPolicy | None = None,
) -> CheckedSVInstance:
    """Render a fully explicit, fixed-width direct instance candidate.

    When ``expected_source_sha256`` is supplied, it must be 64 hexadecimal
    digits and must match the SHA-256 of the top source bytes read at entry;
    malformed or stale pins are rejected before any Verilator observation.
    Ordered support sources are used only for Verilator observation. When
    ``expected_support_sha256`` is supplied, it must align one-for-one with
    ``support_sources``; each entry must be 64 hexadecimal digits matching the
    support source bytes snapshotted at entry, and wrong cardinality,
    malformed entries or stale pins are rejected before observation.
    """
    source = Path(source)
    initial_bytes = source.read_bytes()
    if expected_source_sha256 is not None:
        if not isinstance(expected_source_sha256, str) or not _SHA256_HEX.fullmatch(expected_source_sha256):
            raise ValueError(
                f"Malformed expected_source_sha256 {expected_source_sha256!r}: "
                "expected 64 hexadecimal digits."
            )
        expected = expected_source_sha256.lower()
        actual = hashlib.sha256(initial_bytes).hexdigest()
        if expected != actual:
            raise ValueError(
                f"Source SHA-256 pin mismatch for {source}: "
                f"expected {expected}, actual {actual}."
            )
    pinned_pico_parameters = None
    if top == "picorv32_wb":
        if support_sources:
            raise ValueError("Pinned picorv32_wb requires its single selected source.")
        pinned_pico_parameters = _selected_pinned_picorv32_header(
            initial_bytes.decode("utf-8"), expected_source_sha256,
            parameter_overrides, endpoint_policy,
        )
    sources = (source, *(Path(path) for path in support_sources))
    resolved = tuple(path.resolve() for path in sources)
    if len(set(resolved)) != len(resolved):
        raise ValueError("Duplicate SystemVerilog source path.")
    snapshots = (initial_bytes, *(path.read_bytes() for path in sources[1:]))
    if expected_support_sha256 is not None:
        pins = tuple(expected_support_sha256)
        if len(pins) != len(snapshots) - 1:
            raise ValueError(
                f"expected_support_sha256 has {len(pins)} entries for "
                f"{len(snapshots) - 1} support sources; the pins must align "
                "one-for-one with support_sources."
            )
        for index, (pin, contents) in enumerate(zip(pins, snapshots[1:])):
            if not isinstance(pin, str) or not _SHA256_HEX.fullmatch(pin):
                raise ValueError(
                    f"Malformed expected_support_sha256 entry {index} {pin!r}: "
                    "expected 64 hexadecimal digits."
                )
            expected = pin.lower()
            actual = hashlib.sha256(contents).hexdigest()
            if expected != actual:
                raise ValueError(
                    f"Support SHA-256 pin mismatch for {sources[index + 1]} at "
                    f"support index {index}: expected {expected}, actual {actual}."
                )
    digests = tuple(hashlib.sha256(contents).digest() for contents in snapshots)
    evidence = observe_sv_top(
        sources, top, protocol="wishbone-classic", roles=roles,
        parameter_overrides=parameter_overrides,
        require_resolved_parameters=pinned_pico_parameters is not None,
    )
    for path, digest in zip(sources, digests):
        if hashlib.sha256(path.read_bytes()).digest() != digest:
            raise ValueError(f"Source changed during port evidence extraction: {path}.")
    if evidence.status != "ok" or evidence.interface is None:
        raise ValueError(f"Port evidence {evidence.status}: {evidence.reason}")
    if pinned_pico_parameters is not None:
        _require_pinned_pico_resolved_parameters(evidence, pinned_pico_parameters)

    code = initial_bytes.decode("utf-8")
    if pinned_pico_parameters is None:
        header = _extract_verilog_module_header(code)
        if header is None:
            raise ValueError(f"Missing parseable module header for requested top {top!r}.")
        module_name, params_block, ports_block = header
        if module_name != top:
            raise ValueError(
                f"First parsed module {module_name!r} is not requested top {top!r}."
            )
        selected_parameters = _selected_bounded_parameters(
            params_block, parameter_overrides, expected_source_sha256,
        )
    else:
        selected_parameters = pinned_pico_parameters
    selected_widths = dict(selected_parameters)

    observed = {port.name: port for port in evidence.interface.ports}
    parsed: dict[str, tuple[str, int]] = {}
    if pinned_pico_parameters is not None:
        parsed.update((name, (direction, width)) for name, direction, width in _PICO_PORTS)
    else:
        for chunk in _split_top_level_commas(ports_block):
            match = _PORT_DECLARATION.fullmatch(chunk.strip())
            parameter_match = (_PARAMETER_WIDTH_PORT.fullmatch(chunk.strip())
                               if match is None and selected_parameters else None)
            if match is None and parameter_match is None:
                raise ValueError(f"Unsupported fixed-width port declaration: {chunk.strip()!r}.")
            if match is not None:
                direction, msb, lsb, name = match.groups()
                width = abs(int(msb) - int(lsb)) + 1 if msb is not None else 1
            else:
                direction, parameter_name, name = parameter_match.groups()
                if parameter_name not in selected_widths:
                    raise ValueError(f"Port {name!r} uses unselected parameter {parameter_name!r}.")
                width = selected_widths[parameter_name]
            if name in parsed:
                raise ValueError(f"Duplicate parsed port {name!r}.")
            parsed[name] = (direction, width)
    if set(parsed) != set(observed) or any(
        parsed[name] != (port.direction, port.width) for name, port in observed.items()
    ):
        raise ValueError("Unsupported header: parsed ports differ from Verilator port evidence.")

    validated_interface = evidence.interface
    policy_by_port = {}
    if endpoint_policy is not None:
        if not isinstance(endpoint_policy, EndpointPolicy) or endpoint_policy.schema_version != "endpoint-policy/v1":
            raise ValueError("Expected endpoint-policy/v1 for checked rendering.")
        if (not isinstance(endpoint_policy.input_tie_offs, tuple) or
                not isinstance(endpoint_policy.unused_outputs, tuple)):
            raise ValueError("Endpoint policy entries must be tuples.")
        direct_ports = {binding.core_port for binding in plan.bindings
                        if isinstance(binding.core_port, str)}
        actions = [(entry, "input") for entry in endpoint_policy.input_tie_offs]
        actions.extend((entry, "output") for entry in endpoint_policy.unused_outputs)
        for action, direction in actions:
            expected_type = OptionalInputTieOff if direction == "input" else UnusedOptionalOutput
            if not isinstance(action, expected_type):
                raise ValueError(f"Expected {expected_type.__name__} endpoint action.")
            name = action.core_port
            port = observed.get(name) if isinstance(name, str) else None
            if (port is None or port.direction != direction or port.width != action.width or
                    port.role != "other" or type(action.width) is not int):
                raise ValueError(f"Endpoint policy does not match observed optional {direction} port {name!r}.")
            if name in policy_by_port or name in direct_ports:
                raise ValueError(f"Duplicate core port in endpoint policy or direct plan: {name!r}.")
            policy_by_port[name] = action
        validated_interface = replace(
            evidence.interface,
            ports=tuple(replace(port, required=False) if port.name in policy_by_port
                        else port for port in evidence.interface.ports),
        )
    issues = validate_direct_plan(validated_interface, wrapper_spec, plan,
                                  endpoint_policy=endpoint_policy)
    if issues:
        first = issues[0]
        raise ValueError(f"{first.code} at {first.path}: {first.message}")
    by_port = {binding.core_port: binding.wrapper_signal for binding in plan.bindings}
    if set(by_port) | set(policy_by_port) != set(observed):
        missing = sorted(set(observed) - set(by_port) - set(policy_by_port))
        raise ValueError(f"Unbound core ports are unsupported: {missing!r}.")

    if endpoint_policy is not None or selected_parameters:
        lines = []
        for name in parsed:
            if name in by_port:
                expression = by_port[name]
            else:
                action = policy_by_port[name]
                expression = (f"{action.width}'d{action.value}"
                              if isinstance(action, OptionalInputTieOff) else "")
            lines.append(f"    .{name} ({expression})")
        parameter_map = ""
        if selected_parameters:
            parameter_map = " #(\n" + ",\n".join(
                f"    .{name}({value})" for name, value in selected_parameters
            ) + "\n)"
        instance = f"{top}{parameter_map} u_instancia (\n" + ",\n".join(lines) + "\n);"
        return CheckedSVInstance(instance, "", "", evidence)

    mapping = {binding.wrapper_signal: binding.core_port for binding in plan.bindings}
    instance, assignments, declarations = generate_instance(
        code, mapping, strict_mapping=True,
    )
    if assignments or declarations:
        raise ValueError("Unsupported implicit assignments or declarations from instance generator.")

    rendered_ports: list[str] = []

    def bind(match: re.Match[str]) -> str:
        indent, name, comma = match.groups()
        rendered_ports.append(name)
        if name not in by_port:
            raise ValueError(f"Generator emitted undeclared port {name!r}.")
        return f"{indent}.{name} ({by_port[name]}){comma}"

    instance = _INSTANCE_PORT.sub(bind, instance)
    if len(rendered_ports) != len(observed) or set(rendered_ports) != set(observed):
        raise ValueError("Generator port list differs from Verilator port evidence.")
    return CheckedSVInstance(instance, assignments, declarations, evidence)
