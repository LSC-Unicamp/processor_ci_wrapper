"""Versioned, pure signal-operation admission for selected bindings.

This validates declared endpoints and compares canonical VHDL expressions. It
does not infer a binding, render HDL, or admit a stateful protocol adapter.
"""
from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Mapping


_IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\Z")
_KINDS = frozenset({"identity", "constant", "invert1", "open_optional_output", "u32_sub_const"})


class OperationError(ValueError):
    """A selected operation is malformed, ambiguous, or differs from HDL."""


@dataclass(frozen=True)
class Target:
    name: str
    surface: str  # core_port or assignment
    direction: str  # in/out at a core port; out for a driven assignment
    width: int
    role: str
    required: bool = True


@dataclass(frozen=True)
class Net:
    name: str
    width: int


@dataclass(frozen=True)
class Operation:
    target: str
    kind: str
    net: str | None = None
    value: int | None = None


@dataclass(frozen=True)
class OperationPlan:
    schema_version: str
    targets: tuple[Target, ...]
    nets: tuple[Net, ...]
    operations: tuple[Operation, ...]


def _name(value: object, label: str) -> str:
    if not isinstance(value, str) or _IDENTIFIER.fullmatch(value) is None:
        raise OperationError(f"{label} must be an HDL identifier")
    return value.casefold()


def _expression(value: object) -> str:
    if not isinstance(value, str) or not value.strip():
        raise OperationError("actual expression must be nonempty text")
    return re.sub(r"\s+", " ", value.strip()).casefold()


def admit_typed_operations(plan: OperationPlan, actual: Mapping[str, str]) -> tuple[tuple[str, str], ...]:
    """Return ordered canonical expressions after complete fail-closed review.

    Nets are width declarations for exact selected HDL signals. A stateful
    record bridge, bus adapter, delay, or arbitrary HDL expression is never a
    legal operation here.
    """
    if (not isinstance(plan, OperationPlan) or
            plan.schema_version != "typed-operation-plan/v1" or
            not isinstance(plan.targets, tuple) or not plan.targets or
            not isinstance(plan.nets, tuple) or
            not isinstance(plan.operations, tuple) or
            not isinstance(actual, Mapping)):
        raise OperationError("expected complete typed-operation-plan/v1")
    targets: dict[str, Target] = {}
    for index, target in enumerate(plan.targets):
        if not isinstance(target, Target):
            raise OperationError(f"target[{index}] is malformed")
        name = _name(target.name, f"target[{index}].name")
        if name in targets:
            raise OperationError(f"duplicate target {target.name}")
        if (not isinstance(target.surface, str) or
                target.surface not in {"core_port", "assignment"} or
                not isinstance(target.direction, str) or
                target.direction not in {"in", "out"} or
                (target.surface == "assignment" and target.direction != "out") or
                type(target.width) is not int or target.width < 1 or
                not isinstance(target.role, str) or not target.role or
                type(target.required) is not bool):
            raise OperationError(f"invalid target type or direction: {target.name}")
        targets[name] = target
    nets: dict[str, Net] = {}
    for index, net in enumerate(plan.nets):
        if not isinstance(net, Net):
            raise OperationError(f"net[{index}] is malformed")
        name = _name(net.name, f"net[{index}].name")
        if name in nets or type(net.width) is not int or net.width < 1:
            raise OperationError(f"duplicate or invalid net width: {net.name}")
        nets[name] = net
    expected: dict[str, str] = {}
    for index, operation in enumerate(plan.operations):
        if not isinstance(operation, Operation):
            raise OperationError(f"operation[{index}] is malformed")
        name = _name(operation.target, f"operation[{index}].target")
        target = targets.get(name)
        if target is None or name in expected:
            raise OperationError(f"unknown or duplicate operation target: {operation.target}")
        if not isinstance(operation.kind, str) or operation.kind not in _KINDS:
            raise OperationError(f"unsupported pure operation: {operation.kind}")
        if operation.kind in {"identity", "invert1", "u32_sub_const"}:
            net_name = _name(operation.net, f"operation[{index}].net")
            net = nets.get(net_name)
            if net is None or net.width != target.width:
                raise OperationError(f"net width or name differs: {operation.target}")
            if operation.kind == "identity":
                if operation.value is not None:
                    raise OperationError(f"identity has unexpected value: {operation.target}")
                expression = net.name
            elif operation.kind == "invert1":
                if target.width != 1 or operation.value is not None:
                    raise OperationError(f"invert1 requires one bit: {operation.target}")
                expression = f"not {net.name}"
            else:
                if (target.surface != "assignment" or target.width != 32 or
                        type(operation.value) is not int or
                        not 0 <= operation.value <= 0xffffffff):
                    raise OperationError(f"u32_sub_const requires a 32-bit assignment: {operation.target}")
                expression = (f"std_logic_vector(unsigned({net.name}) - "
                              f"16#{operation.value:x}#)")
        elif operation.kind == "constant":
            if (operation.net is not None or
                    not ((target.surface == "core_port" and target.direction == "in") or
                         (target.surface == "assignment" and target.direction == "out")) or
                    type(operation.value) is not int or
                    operation.value not in (0, (1 << target.width) - 1)):
                raise OperationError(f"constant requires an exact fitting endpoint: {operation.target}")
            bit = "1" if operation.value else "0"
            expression = f"'{bit}'" if target.width == 1 else f"(others => '{bit}')"
        else:
            if (operation.net is not None or operation.value is not None or
                    target.surface != "core_port" or target.direction != "out" or
                    target.required):
                raise OperationError(f"open requires an optional core output: {operation.target}")
            expression = "open"
        expected[name] = expression
    if set(expected) != set(targets):
        raise OperationError(f"unhandled targets: {sorted(set(targets) - set(expected))}")
    observed: dict[str, str] = {}
    for name, expression in actual.items():
        key = _name(name, "actual target")
        if key in observed:
            raise OperationError(f"duplicate actual target: {name}")
        observed[key] = _expression(expression)
    if set(observed) != set(targets):
        raise OperationError("actual target set differs from typed plan")
    for name in targets:
        if observed[name] != _expression(expected[name]):
            raise OperationError(f"operation expression differs: {targets[name].name}")
    return tuple((targets[name].name, expected[name]) for name in targets)
