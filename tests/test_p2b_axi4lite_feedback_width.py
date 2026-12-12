"""Pure width checks for the selected SV AXI-Lite core feedback path."""

import re

import pytest

from core.make_wrapper import generate_instance


CORE = """module fixture_core (
    input logic AWREADY,
    input logic WREADY,
    input logic [1:0] BRESP,
    input logic BVALID,
    input logic ARREADY,
    input logic [31:0] RDATA,
    input logic [1:0] RRESP,
    input logic RVALID
); endmodule
"""
FEEDBACK = ("AWREADY", "WREADY", "BRESP", "BVALID", "ARREADY",
            "RDATA", "RRESP", "RVALID")
MAP = {name: name for name in FEEDBACK}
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
