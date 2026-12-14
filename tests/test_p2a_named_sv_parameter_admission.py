"""Pure admission controls for named SV top parameter evidence."""

from dataclasses import replace
import hashlib

import pytest

from core.ahb_selected_observation import admit_ahb_single_observation
from core.axi4lite_selected_observation import (
    _EXPECTED as AXI4LITE_SINGLE, admit_axi4lite_single_observation,
)
from core.axi4lite_dual_selected_observation import (
    _EXPECTED as AXI4LITE_DUAL, admit_axi4lite_dual_observation,
)
from core.interface_plan import InterfaceSpec, PortSpec
from core.make_wrapper import AHB_SINGLE_PORTS
from core.simple_axi4_selected_observation import (
    _EXPECTED as SIMPLE_SINGLE, admit_selected_simple_axi4,
)
from core.simple_axi4_dual_selected_observation import (
    _EXPECTED as SIMPLE_DUAL, admit_selected_simple_axi4_dual,
)
from core.verilator_port_evidence import PortEvidence


@pytest.mark.parametrize('ports,admit', [
    (AHB_SINGLE_PORTS, admit_ahb_single_observation),
    (AXI4LITE_SINGLE, admit_axi4lite_single_observation),
    (AXI4LITE_DUAL, admit_axi4lite_dual_observation),
    (SIMPLE_SINGLE, admit_selected_simple_axi4),
    (SIMPLE_DUAL, admit_selected_simple_axi4_dual),
])
def test_named_sv_admission_requires_explicit_parameter_record(tmp_path, ports, admit):
    source = tmp_path / 'core.sv'
    source.write_text('module fixture_core; endmodule\n')
    path = str(source)
    observed = PortEvidence(
        'ok', 'pure selected top evidence',
        InterfaceSpec('interface-spec/v1', 'unclassified',
                      tuple(PortSpec(name, direction, width, 'other')
                            for name, (direction, width) in ports.items())),
        ('verilator', '--json-only', '--top-module', 'fixture_core', path),
        ((path, hashlib.sha256(source.read_bytes()).hexdigest()),),
        (),
    )
    admitted = admit(observed, legacy_two_memory=False)
    assert admitted.status == 'admitted', admitted.reason
    missing = admit(replace(observed, resolved_parameters=None),
                    legacy_two_memory=False)
    assert missing.status == 'unsupported'
    assert 'resolved parameter evidence' in missing.reason
