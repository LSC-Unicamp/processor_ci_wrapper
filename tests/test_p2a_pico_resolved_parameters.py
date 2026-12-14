"""Pure controls for the pinned PicoRV32 selected parameter comparison."""

from dataclasses import replace

import pytest

from core.checked_sv_instance import (
    _PICO_LOCAL_PARAMETER_VALUES, _PICO_PARAMETER_NAMES,
    _require_pinned_pico_resolved_parameters,
)
from core.verilator_port_evidence import PortEvidence, ResolvedParameter


def test_pinned_pico_requires_exact_resolved_names_and_values():
    selected = tuple((name, index) for index, name in enumerate(_PICO_PARAMETER_NAMES))
    records = tuple(ResolvedParameter(name, 'logic', f"32'h{value:x}", value)
                    for name, value in (*selected, *_PICO_LOCAL_PARAMETER_VALUES))
    evidence = PortEvidence('ok', 'pure selected control', resolved_parameters=records)
    _require_pinned_pico_resolved_parameters(evidence, selected)

    unsupported = (
        replace(evidence, resolved_parameters=None),
        replace(evidence, resolved_parameters=records[:-1]),
        replace(evidence, resolved_parameters=records +
                (ResolvedParameter('EXTRA', 'logic', "1'h0", 0),)),
        replace(evidence, resolved_parameters=records[:-1] +
                (replace(records[-1], value=99),)),
        replace(evidence, resolved_parameters=records[:-1] +
                (replace(records[-1], name=records[0].name),)),
        replace(evidence, resolved_parameters=records[:-1] +
                (replace(records[-1], value=True),)),
        replace(evidence, resolved_parameters=records[:-1] + ('unsupported',)),
    )
    for candidate in unsupported:
        with pytest.raises(ValueError, match='resolved parameter'):
            _require_pinned_pico_resolved_parameters(candidate, selected)
