from dataclasses import replace

from core.ghdl_port_evidence import PortEvidence as VhdlPortEvidence
from core.interface_plan import InterfaceSpec, PortSpec
from core.interface_topology import assess_tool_observed_roles
from core.verilator_port_evidence import observe_sv_top


def test_selected_split_topology_keeps_legacy_and_storage_separate(tmp_path):
    source = tmp_path / "selected.sv"
    source.write_text(
        "module selected(input logic clk_i, input logic rst_i, "
        "output logic [31:0] instr_addr_o, output logic [31:0] data_addr_o); "
        "assign instr_addr_o = 32'h0; assign data_addr_o = 32'h4; endmodule\n",
        encoding="utf-8",
    )
    observed = observe_sv_top(
        (source,), "selected", protocol="wishbone-classic",
        roles={"clk_i": "clock", "rst_i": "reset",
               "instr_addr_o": "instruction", "data_addr_o": "data"},
    )
    assert observed.status == "ok", observed.reason
    split = assess_tool_observed_roles(observed, legacy_two_memory=False)
    assert split.status == "observed_split_roles"
    assert split.observation_kind == "verilator_json"
    assert split.legacy_role_disagreement is True
    assert split.physical_storage == "unknown"
    assert dict(split.port_names_by_role)["instruction"] == ("instr_addr_o",)
    assert assess_tool_observed_roles(observed, legacy_two_memory=True).legacy_role_disagreement is False

    # Neither a failed observation nor an unbound interface can claim topology.
    assert assess_tool_observed_roles(replace(observed, status="unsupported")).status == "unsupported"
    assert assess_tool_observed_roles(replace(observed, source_hashes=())).status == "unknown"

    source.write_text(source.read_text(encoding="utf-8") + "// changed after observation\n",
                      encoding="utf-8")
    stale = assess_tool_observed_roles(observed, legacy_two_memory=False)
    assert stale.status == "unknown"
    assert stale.legacy_role_disagreement is None
    assert stale.port_names_by_role == ()


def test_vhdl_observation_shape_preserves_unified_disagreement():
    # The VHDL observer's resolved-port behavior is covered by its own real GHDL test.
    observed = VhdlPortEvidence(
        "ok", "resolved", InterfaceSpec("interface-spec/v1", "wishbone-classic",
            (PortSpec("addr_o", "output", 32, "unified"),)),
        (("ghdl", "file-to-xml", "top.vhd"),), ("top.vhd",),
    )
    result = assess_tool_observed_roles(observed, legacy_two_memory=True)
    assert result.status == "observed_unified_role"
    assert result.legacy_role_disagreement is True
    assert result.physical_storage == "unknown"
    assert result.observation_kind == "ghdl_xml_synth_json"
