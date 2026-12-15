"""Typed, direct-only interface connection preflight.

This module validates a proposed mapping without inferring connections or
rendering HDL. Callers must resolve every required connection explicitly.
"""

from dataclasses import dataclass
import re


_IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\Z")
_DIRECTIONS = frozenset({"input", "output"})
_ROLES = frozenset({"instruction", "data", "unified", "clock", "reset", "other"})


@dataclass(frozen=True)
class PortSpec:
    name: str
    direction: str
    width: int
    role: str
    required: bool = True


@dataclass(frozen=True)
class InterfaceSpec:
    schema_version: str
    protocol: str
    ports: tuple[PortSpec, ...]


@dataclass(frozen=True)
class DirectBinding:
    wrapper_signal: str
    core_port: str
    operation: str = "identity"


@dataclass(frozen=True)
class ConnectionPlan:
    schema_version: str
    bindings: tuple[DirectBinding, ...]


@dataclass(frozen=True)
class OptionalInputTieOff:
    core_port: str
    width: int
    value: int


@dataclass(frozen=True)
class UnusedOptionalOutput:
    core_port: str
    width: int


@dataclass(frozen=True)
class EndpointPolicy:
    schema_version: str
    input_tie_offs: tuple[OptionalInputTieOff, ...] = ()
    unused_outputs: tuple[UnusedOptionalOutput, ...] = ()


@dataclass(frozen=True)
class PlanIssue:
    code: str
    path: str
    message: str


def validate_direct_plan(
    core: InterfaceSpec, wrapper: InterfaceSpec, plan: ConnectionPlan,
    *, endpoint_policy: EndpointPolicy | None = None,
) -> tuple[PlanIssue, ...]:
    """Return ordered issues for a classic Wishbone identity mapping."""
    issues: list[PlanIssue] = []

    def add(code: str, path: str, message: str) -> None:
        issues.append(PlanIssue(code, path, message))

    def inspect_spec(label: str, spec: InterfaceSpec) -> dict[str, PortSpec]:
        if spec.schema_version != "interface-spec/v1":
            add("unsupported_version", f"{label}.schema_version",
                "Expected interface-spec/v1.")
        if spec.protocol != "wishbone-classic":
            add("unsupported_protocol", f"{label}.protocol",
                "Only wishbone-classic direct bindings are supported.")

        ports: dict[str, PortSpec] = {}
        timing_roles: dict[str, int] = {"clock": 0, "reset": 0}
        for index, port in enumerate(spec.ports):
            path = f"{label}.ports[{index}]"
            if not isinstance(port.name, str) or not _IDENTIFIER.fullmatch(port.name):
                add("invalid_name", f"{path}.name", "Port name must be a nonempty HDL identifier.")
            elif port.name in ports:
                add("duplicate_name", f"{path}.name", f"Port {port.name!r} is already declared.")
            else:
                ports[port.name] = port

            if port.direction not in _DIRECTIONS:
                add("invalid_direction", f"{path}.direction", "Direction must be input or output.")
            if type(port.width) is not int or port.width <= 0:
                add("invalid_width", f"{path}.width", "Width must be a positive integer.")
            if port.role not in _ROLES:
                add("invalid_role", f"{path}.role", "Role must be an explicit supported role.")
            if type(port.required) is not bool:
                add("invalid_required", f"{path}.required", "Required must be boolean.")
            if port.role in timing_roles:
                timing_roles[port.role] += 1
                if port.direction != "input" or port.width != 1:
                    add("invalid_timing_port", path,
                        f"A {port.role} role must be a one-bit input.")
                if timing_roles[port.role] > 1:
                    add("ambiguous_timing_role", f"{path}.role",
                        f"More than one {port.role} role is unsupported.")
        return ports

    core_ports = inspect_spec("core", core)
    wrapper_ports = inspect_spec("wrapper", wrapper)
    if plan.schema_version != "connection-plan/v1":
        add("unsupported_version", "plan.schema_version", "Expected connection-plan/v1.")

    seen_core: set[str] = set()
    seen_wrapper: set[str] = set()
    referenced_core: set[str] = set()
    referenced_wrapper: set[str] = set()
    for index, binding in enumerate(plan.bindings):
        path = f"bindings[{index}]"
        wrapper_name_valid = (isinstance(binding.wrapper_signal, str)
                              and _IDENTIFIER.fullmatch(binding.wrapper_signal) is not None)
        core_name_valid = (isinstance(binding.core_port, str)
                           and _IDENTIFIER.fullmatch(binding.core_port) is not None)
        if not wrapper_name_valid:
            add("invalid_wrapper_signal", f"{path}.wrapper_signal",
                "Wrapper signal must be a nonempty HDL identifier.")
        if not core_name_valid:
            add("invalid_core_port", f"{path}.core_port",
                "Core port must be a nonempty HDL identifier.")
        wrapper_port = wrapper_ports.get(binding.wrapper_signal) if wrapper_name_valid else None
        core_port = core_ports.get(binding.core_port) if core_name_valid else None

        if wrapper_name_valid and wrapper_port is None:
            add("unknown_wrapper_signal", f"{path}.wrapper_signal",
                f"Wrapper signal {binding.wrapper_signal!r} is not declared.")
        elif wrapper_port is not None:
            referenced_wrapper.add(binding.wrapper_signal)
        if core_name_valid and core_port is None:
            add("unknown_core_port", f"{path}.core_port",
                f"Core port {binding.core_port!r} is not declared.")
        elif core_port is not None:
            referenced_core.add(binding.core_port)

        if binding.operation != "identity":
            add("unsupported_operation", f"{path}.operation",
                "Only identity direct bindings are supported.")

        if core_port is not None:
            if binding.core_port in seen_core:
                add("duplicate_core_port", f"{path}.core_port",
                    f"Core port {binding.core_port!r} has more than one binding.")
            else:
                seen_core.add(binding.core_port)
        if wrapper_port is not None:
            if binding.wrapper_signal in seen_wrapper:
                add("duplicate_wrapper_signal", f"{path}.wrapper_signal",
                    f"Wrapper signal {binding.wrapper_signal!r} has more than one binding.")
            else:
                seen_wrapper.add(binding.wrapper_signal)

        if core_port is None or wrapper_port is None:
            continue
        if core_port.direction != wrapper_port.direction:
            add("direction_mismatch", path,
                f"{binding.core_port!r} and {binding.wrapper_signal!r} have different directions.")
        if core_port.width != wrapper_port.width:
            add("width_mismatch", path,
                f"{binding.core_port!r} and {binding.wrapper_signal!r} have different widths.")
        if core_port.role != wrapper_port.role:
            add("role_mismatch", path,
                f"{binding.core_port!r} and {binding.wrapper_signal!r} have different roles.")

    handled_by_policy: set[str] = set()
    if endpoint_policy is not None:
        if not isinstance(endpoint_policy, EndpointPolicy):
            add("invalid_endpoint_policy", "endpoint_policy", "Expected EndpointPolicy.")
        elif endpoint_policy.schema_version != "endpoint-policy/v1":
            add("unsupported_version", "endpoint_policy.schema_version",
                "Expected endpoint-policy/v1.")
        elif not isinstance(endpoint_policy.input_tie_offs, tuple) or not isinstance(
                endpoint_policy.unused_outputs, tuple):
            add("invalid_endpoint_policy", "endpoint_policy",
                "Endpoint entries must be tuples.")
        else:
            actions = [
                (f"endpoint_policy.input_tie_offs[{index}]", action, "input")
                for index, action in enumerate(endpoint_policy.input_tie_offs)
            ]
            actions.extend(
                (f"endpoint_policy.unused_outputs[{index}]", action, "output")
                for index, action in enumerate(endpoint_policy.unused_outputs)
            )
            for path, action, direction in actions:
                expected_type = OptionalInputTieOff if direction == "input" else UnusedOptionalOutput
                if not isinstance(action, expected_type):
                    add("invalid_endpoint_action", path, f"Expected {expected_type.__name__}.")
                    continue
                name = action.core_port
                if not isinstance(name, str) or not _IDENTIFIER.fullmatch(name):
                    add("invalid_core_port", f"{path}.core_port",
                        "Core port must be a nonempty HDL identifier.")
                    continue
                if name in handled_by_policy or name in seen_core:
                    add("duplicate_core_port", f"{path}.core_port",
                        f"Core port {name!r} is already handled.")
                    continue
                port = core_ports.get(name)
                if port is None:
                    add("unknown_core_port", f"{path}.core_port",
                        f"Core port {name!r} is not declared.")
                    continue
                if (port.direction != direction or port.role != "other" or
                        port.required is not False or type(action.width) is not int or
                        action.width != port.width):
                    add("invalid_endpoint_port", path,
                        f"Optional {direction} {name!r} must match its observed width and other role.")
                    continue
                if direction == "input" and (
                        type(action.value) is not int or action.value < 0 or
                        action.value.bit_length() > action.width):
                    add("invalid_tie_off", f"{path}.value",
                        f"Input {name!r} needs a nonnegative integer fitting {action.width} bits.")
                    continue
                handled_by_policy.add(name)

    for index, port in enumerate(core.ports):
        if port.required and port.direction == "input" and port.name not in referenced_core:
            add("unbound_required_core_input", f"core.ports[{index}].name",
                f"Required core input {port.name!r} has no binding.")
    for index, port in enumerate(wrapper.ports):
        if port.required and port.direction == "output" and port.name not in referenced_wrapper:
            add("unbound_required_wrapper_output", f"wrapper.ports[{index}].name",
                f"Required wrapper output {port.name!r} has no binding.")
    if endpoint_policy is not None:
        for index, port in enumerate(core.ports):
            if port.name not in referenced_core and port.name not in handled_by_policy:
                add("unhandled_core_port", f"core.ports[{index}].name",
                    f"Core port {port.name!r} has no binding or explicit endpoint policy.")

    return tuple(issues)
