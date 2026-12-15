"""Pure post-render clock/reset admission for named VHDL AXI profiles."""

from __future__ import annotations

import re
from pathlib import Path

from core.typed_operation_plan import (
    Net, Operation, OperationError, OperationPlan, Target, admit_typed_operations,
)


_SCALARS = frozenset({'clk_i', 'rst_ni'})


def admit_selected_vhdl_axi_scalars(instance: str) -> None:
    """Require the two rendered Processor scalar associations to be typed.

    The selected source/topology and all bus associations are admitted by
    separate guards. This checks only the actual emitted VHDL port map.
    """
    if not isinstance(instance, str) or not instance:
        raise OperationError('named VHDL AXI Processor instance is missing')
    before, marker, remainder = instance.partition('  port map (\n')
    map_text, ending, after = remainder.partition('\n  );')
    if not before or not marker or not ending or after.strip():
        raise OperationError('named VHDL AXI Processor port-map boundary differs')

    actual: dict[str, str] = {}
    for line in map_text.splitlines():
        named = re.match(r'\s*([A-Za-z_]\w*)\s*=>', line)
        if named is None or named[1].casefold() not in _SCALARS:
            continue
        association = re.fullmatch(
            r'\s*([A-Za-z_]\w*)\s*=>\s*(.*?)\s*,?\s*', line)
        if association is None:
            raise OperationError('named VHDL AXI scalar association differs')
        name, expression = association.groups()
        folded = name.casefold()
        if folded in actual:
            raise OperationError(f'named VHDL AXI duplicate scalar port: {name}')
        actual[folded] = expression

    plan = OperationPlan(
        'typed-operation-plan/v1',
        (Target('clk_i', 'core_port', 'in', 1, 'processor_clock'),
         Target('rst_ni', 'core_port', 'in', 1, 'processor_reset')),
        (Net('clk_core', 1), Net('rst_core', 1)),
        (Operation('clk_i', 'identity', 'clk_core'),
         Operation('rst_ni', 'invert1', 'rst_core')),
    )
    admit_typed_operations(plan, actual)


_ADAPTERS = {
    'axi4lite': (
        ('u_AXI4Lite_to_Wishbone', 'AXI4Lite_to_Wishbone'),
        ('u_data_AXI4Lite_to_Wishbone', 'AXI4Lite_to_Wishbone')),
    'simple_axi4': (
        ('u_axi4_to_wishbone_simple', 'axi4_to_wishbone_simple'),
        ('u_data_axi4_to_wishbone_simple', 'axi4_to_wishbone_simple')),
}


def _exact_expression(text: str, target: str, expected: str) -> None:
    matches = re.findall(
        rf'(?im)^[ \t]*{re.escape(target)}[ \t]*=>[ \t]*(.*?)[ \t]*,?[ \t]*$',
        text)
    if len(matches) != 1 or re.sub(r'\s+', ' ', matches[0].strip()).casefold() != expected.casefold():
        raise OperationError(f'named VHDL AXI adapter scalar binding differs: {target}')


def admit_named_vhdl_axi_adapter_scalars(path: Path, *, family: str,
                                          dual: bool) -> None:
    """Check clock/reset associations in each emitted selected adapter.

    AXI4-Lite Dual uses one-bit intermediate nets for the data adapter; their
    concurrent drivers are checked as part of the same receipt.
    """
    if family not in _ADAPTERS or type(dual) is not bool:
        raise OperationError('named VHDL AXI adapter profile differs')
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        raise OperationError('named VHDL AXI wrapper must be a regular file')
    wrapper = path.read_text()
    all_adapters = {name.casefold(): entity for roles in _ADAPTERS.values()
                    for name, entity in roles}
    found: dict[str, str] = {}
    for match in re.finditer(
            r'(?im)^[ \t]*(u_[A-Za-z_]\w*)[ \t]*:[ \t]*entity[ \t]+work\.([A-Za-z_]\w*)[ \t]*$',
            wrapper):
        name, entity = match.groups()
        key = name.casefold()
        if key not in all_adapters:
            continue
        if key in found or entity.casefold() != all_adapters[key].casefold():
            raise OperationError(f'named VHDL AXI adapter instance differs: {name}')
        body = wrapper[match.end():]
        boundary = re.search(r'(?m)^[ \t]*\);[ \t]*$', body)
        if boundary is None:
            raise OperationError(f'named VHDL AXI adapter map is incomplete: {name}')
        found[key] = body[:boundary.start()]
    core, data = _ADAPTERS[family]
    expected = {core[0].casefold()}
    if dual:
        expected.add(data[0].casefold())
    if set(found) != expected:
        raise OperationError('named VHDL AXI adapter instance set differs')

    clock_port, reset_port = (('ACLK', 'ARESETN') if family == 'axi4lite'
                              else ('clk', 'rst_n'))
    _exact_expression(found[core[0].casefold()], clock_port, 'clk_core')
    _exact_expression(found[core[0].casefold()], reset_port, 'not rst_core')
    if dual:
        data_clock = 'DATA_ACLK' if family == 'axi4lite' else 'clk_core'
        data_reset = 'DATA_ARESETN' if family == 'axi4lite' else 'not rst_core'
        _exact_expression(found[data[0].casefold()], clock_port, data_clock)
        _exact_expression(found[data[0].casefold()], reset_port, data_reset)
        if family == 'axi4lite':
            for net, expression in (('DATA_ACLK', 'clk_core'),
                                    ('DATA_ARESETN', 'not rst_core')):
                matches = re.findall(
                    rf'(?im)^[ \t]*{net}[ \t]*<=[ \t]*(.*?)[ \t]*;[ \t]*$',
                    wrapper)
                if (len(matches) != 1 or
                        re.sub(r'\s+', ' ', matches[0].strip()).casefold() != expression):
                    raise OperationError(
                        f'named VHDL AXI adapter scalar driver differs: {net}')
