"""Finite protocol recognition from a real selected-top port observation."""

from dataclasses import replace
from hashlib import sha256

from core.ghdl_port_evidence import observe_vhdl_top
from core.interface_plan import PortSpec
from core.observed_protocol import admit_typed_wishbone_single, detect_observed_protocol
from core.verilator_port_evidence import observe_sv_top


def test_real_axi4lite_sv_observation_is_complete_and_source_pinned(tmp_path):
    source = tmp_path / "axi_master.sv"
    source.write_text("""`timescale 1ns / 1ps
module axi_master (
 output logic [31:0] AWADDR, output logic [2:0] AWPROT,
 output logic AWVALID, input logic AWREADY,
 output logic [31:0] WDATA, output logic [3:0] WSTRB,
 output logic WVALID, input logic WREADY,
 input logic [1:0] BRESP, input logic BVALID, output logic BREADY,
 output logic [31:0] ARADDR, output logic [2:0] ARPROT,
 output logic ARVALID, input logic ARREADY,
 input logic [31:0] RDATA, input logic [1:0] RRESP,
 input logic RVALID, output logic RREADY
);
 assign AWADDR = RDATA; assign AWPROT = 3'b0;
 assign AWVALID = AWREADY; assign WDATA = RDATA;
 assign WSTRB = 4'hf; assign WVALID = WREADY;
 assign BREADY = BVALID & ~BRESP[0];
 assign ARADDR = 32'h0; assign ARPROT = 3'b0;
 assign ARVALID = ARREADY; assign RREADY = RVALID & ~RRESP[0];
endmodule
""", encoding="utf-8")
    observed = observe_sv_top((source,), "axi_master", protocol="unclassified")
    assert observed.status == "ok", observed.reason
    assert observed.source_hashes == ((str(source.resolve()), sha256(source.read_bytes()).hexdigest()),)
    result = detect_observed_protocol(observed)
    assert (result.status, result.protocol, result.profile) == (
        "identified", "axi4-lite", "axi4lite-master32")

    incomplete = replace(observed, interface=replace(observed.interface,
        ports=tuple(port for port in observed.interface.ports if port.name != "ARREADY")))
    assert detect_observed_protocol(incomplete).status == "unknown"
    mismatched = replace(observed, interface=replace(observed.interface,
        ports=tuple(replace(port, width=8) if port.name == "WSTRB" else port
                    for port in observed.interface.ports)))
    assert detect_observed_protocol(mismatched).status == "unsupported"
    source.write_text(source.read_text(encoding="utf-8") + "// changed\n", encoding="utf-8")
    assert detect_observed_protocol(observed).status == "unknown"


def test_real_ahblite_vhdl_observation_is_complete_and_source_pinned(tmp_path):
    source = tmp_path / "ahb_top.vhd"
    source.write_text("""library ieee; use ieee.std_logic_1164.all;
entity ahb_top is port (
 HADDR: out std_logic_vector(31 downto 0);
 HTRANS: out std_logic_vector(1 downto 0);
 HWRITE: out std_logic; HSIZE: out std_logic_vector(2 downto 0);
 HWDATA: out std_logic_vector(31 downto 0);
 HRDATA: in std_logic_vector(31 downto 0);
 HREADY: in std_logic; HRESP: in std_logic_vector(1 downto 0)
); end ahb_top;
architecture rtl of ahb_top is begin
 HADDR <= HRDATA; HTRANS <= HRESP; HWRITE <= HREADY;
 HSIZE <= (others => '0'); HWDATA <= HRDATA;
end rtl;
""", encoding="utf-8")
    observed = observe_vhdl_top((source,), "ahb_top", protocol="unclassified")
    assert observed.status == "ok", observed.reason
    assert observed.source_hashes == ((str(source.resolve()), sha256(source.read_bytes()).hexdigest()),)
    result = detect_observed_protocol(observed)
    assert (result.status, result.protocol, result.profile) == (
        "identified", "ahb-lite", "ahblite-master32")

    incomplete = replace(observed, interface=replace(observed.interface,
        ports=tuple(port for port in observed.interface.ports if port.name != "hready")))
    assert detect_observed_protocol(incomplete).status == "unknown"
    mismatched = replace(observed, interface=replace(observed.interface,
        ports=tuple(replace(port, direction="input") if port.name == "hwrite" else port
                    for port in observed.interface.ports)))
    assert detect_observed_protocol(mismatched).status == "unsupported"
    source.write_text(source.read_text(encoding="utf-8") + "-- changed\n", encoding="utf-8")
    assert detect_observed_protocol(observed).status == "unknown"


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

    wb = (
        ("cyc_o", "output", 1), ("stb_o", "output", 1),
        ("we_o", "output", 1), ("sel_o", "output", 4),
        ("addr_o", "output", 32), ("wdata_o", "output", 32),
        ("ack_i", "input", 1), ("rdata_i", "input", 32),
    )
    timed_wb = wb + (("clk_i", "input", 1), ("rst_i", "input", 1))
    roles = {name: "unified" for name, _, _ in wb}
    roles.update({"clk_i": "clock", "rst_i": "reset"})
    admitted = admit_typed_wishbone_single(evidence(timed_wb), roles, legacy_two_memory=False)
    assert admitted.status == "admitted"
    assert admitted.protocol == "wishbone-classic"
    assert admitted.topology.status == "observed_unified_role"
    assert admitted.physical_storage == "unknown"
    assert admit_typed_wishbone_single(evidence(timed_wb), roles,
                                       legacy_two_memory=True).status == "conflict"
    assert admit_typed_wishbone_single(
        evidence(wb), {name: "unified" for name, _, _ in wb},
        legacy_two_memory=False).status == "unsupported"
    assert admit_typed_wishbone_single(
        evidence(timed_wb[:-1]), {name: role for name, role in roles.items() if name != "rst_i"},
        legacy_two_memory=False).status == "unsupported"
    assert admit_typed_wishbone_single(evidence(axi), roles,
                                       legacy_two_memory=False).status == "unsupported"
