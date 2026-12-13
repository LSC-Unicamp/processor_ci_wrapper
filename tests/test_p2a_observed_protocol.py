"""Finite protocol recognition from a real selected-top port observation."""

from dataclasses import replace

from core.interface_plan import PortSpec
from core.observed_protocol import detect_observed_protocol
from core.verilator_port_evidence import observe_sv_top


def test_one_real_unclassified_sv_top_and_fail_closed_boundaries(tmp_path):
    source = tmp_path / "core.sv"
    source.write_text("""`timescale 1ns / 1ps
module core(input logic clk_i, input logic rst_i,
 output logic cyc_o, output logic stb_o, output logic we_o,
 output logic [3:0] sel_o, output logic [31:0] addr_o,
 output logic [31:0] wdata_o, input logic ack_i,
 input logic [31:0] rdata_i);
 assign cyc_o = ~rst_i & ~ack_i; assign stb_o = cyc_o;
 assign we_o = 1'b0; assign sel_o = 4'hf;
 assign addr_o = rdata_i; assign wdata_o = 32'h0;
endmodule
""", encoding="utf-8")
    observed = observe_sv_top((source,), "core", protocol="unclassified")
    assert observed.status == "ok", observed.reason
    assert observed.interface.protocol == "unclassified"
    assert all(port.role == "other" for port in observed.interface.ports)
    result = detect_observed_protocol(observed)
    assert (result.status, result.protocol, result.profile) == (
        "identified", "wishbone-classic", "wishbone-classic-master32")

    ports = observed.interface.ports
    partial = replace(observed, interface=replace(observed.interface,
        ports=tuple(port for port in ports if port.name != "ack_i")))
    assert detect_observed_protocol(partial).status == "unknown"
    mixed = replace(observed, interface=replace(observed.interface,
        ports=ports + (PortSpec("AWVALID", "output", 1, "other"),)))
    assert detect_observed_protocol(mixed).status == "ambiguous"
    wrong_width = replace(observed, interface=replace(observed.interface,
        ports=tuple(replace(port, width=8) if port.name == "sel_o" else port
                    for port in ports)))
    assert detect_observed_protocol(wrong_width).status == "unsupported"
    custom = replace(observed, interface=replace(observed.interface,
        ports=(PortSpec("custom_req", "output", 1, "other"),)))
    assert detect_observed_protocol(custom).status == "unknown"
    assert detect_observed_protocol(replace(observed, status="error")).status == "error"
    assert detect_observed_protocol(replace(observed, source_hashes=())).status == "unknown"

    source.write_text(source.read_text(encoding="utf-8") + "// drift\n", encoding="utf-8")
    assert detect_observed_protocol(observed).status == "unknown"


def test_other_selected_profile_shapes_are_pure_classification_controls(tmp_path):
    # These shape controls do not claim an AXI/AHB HDL-tool observation.
    source = tmp_path / "pin.sv"
    source.write_text("module pin; endmodule\n", encoding="utf-8")
    from hashlib import sha256
    from core.interface_plan import InterfaceSpec
    from core.verilator_port_evidence import PortEvidence

    def evidence(rows):
        return PortEvidence("ok", "pure shape", InterfaceSpec(
            "interface-spec/v1", "unclassified",
            tuple(PortSpec(name, direction, width, "other") for name, direction, width in rows)),
            ("verilator", str(source)),
            ((str(source), sha256(source.read_bytes()).hexdigest()),))

    axi = (
        ("AWADDR", "output", 32), ("AWPROT", "output", 3),
        ("AWVALID", "output", 1), ("AWREADY", "input", 1),
        ("WDATA", "output", 32), ("WSTRB", "output", 4),
        ("WVALID", "output", 1), ("WREADY", "input", 1),
        ("BRESP", "input", 2), ("BVALID", "input", 1),
        ("BREADY", "output", 1), ("ARADDR", "output", 32),
        ("ARPROT", "output", 3), ("ARVALID", "output", 1),
        ("ARREADY", "input", 1), ("RDATA", "input", 32),
        ("RRESP", "input", 2), ("RVALID", "input", 1),
        ("RREADY", "output", 1),
    )
    assert detect_observed_protocol(evidence(axi)).profile == "axi4lite-master32"
    assert detect_observed_protocol(evidence(axi + (("AWLEN", "output", 8),))).status == "unsupported"
    ahb = (
        ("HADDR", "output", 32), ("HTRANS", "output", 2),
        ("HWRITE", "output", 1), ("HSIZE", "output", 3),
        ("HWDATA", "output", 32), ("HRDATA", "input", 32),
        ("HREADY", "input", 1), ("HRESP", "input", 2),
    )
    assert detect_observed_protocol(evidence(ahb)).profile == "ahblite-master32"
