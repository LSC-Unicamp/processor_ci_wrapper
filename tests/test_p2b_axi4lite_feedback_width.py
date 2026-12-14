"""Pure width checks for the selected SV AXI-Lite core feedback path."""

import re

import pytest

from core.make_wrapper import generate_instance
from test_p4a_axi4lite_generated_sv_core_smoke import CORE
from test_p4a_axi4lite_generated_sv_dual_smoke import CORE as DUAL_CORE, CHANNELS


FEEDBACK = ("AWREADY", "WREADY", "BRESP", "BVALID", "ARREADY",
            "RDATA", "RRESP", "RVALID")
FORWARD = ("AWADDR", "AWPROT", "AWVALID", "WDATA", "WSTRB", "WVALID",
           "BREADY", "ARADDR", "ARPROT", "ARVALID", "RREADY")
MAP = {name: name for name in (*FEEDBACK, *FORWARD)}
OPTIONS = {"use_adapter": True, "instance_name": "Processor"}


def test_exact_feedback_widths_bind_all_eight_inputs():
    instance, _, _ = generate_instance(
        CORE, MAP.copy(), axi4lite_core_feedback=True, **OPTIONS)
    for name in FEEDBACK:
        assert re.search(rf"\.{name}\s+\({name}\)", instance)


@pytest.mark.parametrize("before,after,signal,expected", [
    ("logic AWREADY", "logic [1:0] AWREADY", "AWREADY", 1),
    ("logic [1:0] BRESP", "logic [2:0] BRESP", "BRESP", 2),
    ("logic [31:0] RDATA", "logic [15:0] RDATA", "RDATA", 32),
    ("logic AWREADY", "logic [READY_WIDTH-1:0] AWREADY", "AWREADY", 1),
    ("logic [1:0] BRESP", "logic [RESP_WIDTH-1:0] BRESP", "BRESP", 2),
    ("logic AWREADY", "logic AWREADY [0:0]", "AWREADY", 1),
    ("logic [31:0] RDATA", "logic RDATA [31:0]", "RDATA", 32),
])
def test_wrong_or_unresolved_feedback_width_fails_only_selected_path(
        before, after, signal, expected):
    changed = CORE.replace(before, after, 1)
    assert changed != CORE
    with pytest.raises(ValueError, match=rf"{signal} width {expected}"):
        generate_instance(changed, MAP.copy(), axi4lite_core_feedback=True,
                          **OPTIONS)
    # Legacy generation has no feedback contract and retains its old route.
    generate_instance(changed, MAP.copy(), **OPTIONS)


def test_selected_forward_width_and_alias_are_checked_for_core_and_dual():
    selections = ((CORE, MAP, False),
                  (DUAL_CORE, {name: name for name in (
                      *CHANNELS, *("DATA_" + name for name in CHANNELS))}, True))
    for source, mapping, dual in selections:
        narrowed = source.replace("output logic [31:0] AWADDR",
                                  "output logic [15:0] AWADDR", 1)
        assert narrowed != source
        with pytest.raises(ValueError, match=r"AXI-Lite forward requires AWADDR width 32"):
            generate_instance(narrowed, mapping.copy(), second_memory=dual,
                              axi4lite_core_feedback=True, **OPTIONS)
        generate_instance(narrowed, mapping.copy(), second_memory=dual, **OPTIONS)
        with pytest.raises(ValueError, match=r"AXI-Lite forward has ambiguous mapping for AWADDR"):
            generate_instance(source, {**mapping, "extra": "AWADDR"},
                              second_memory=dual, axi4lite_core_feedback=True,
                              **OPTIONS)
        if dual:
            narrowed_data = source.replace("output logic [31:0] DATA_AWADDR",
                                           "output logic [15:0] DATA_AWADDR", 1)
            assert narrowed_data != source
            with pytest.raises(ValueError, match=r"AXI-Lite forward requires DATA_AWADDR width 32"):
                generate_instance(narrowed_data, mapping.copy(), second_memory=True,
                                  axi4lite_core_feedback=True, **OPTIONS)
