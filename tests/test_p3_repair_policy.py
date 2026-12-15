"""Bounded MCP edits cannot weaken HDL assertion or compile controls."""

import pytest

from core.workflow.initial import WorkflowInputError
from core.workflow.repair_policy import guard_repair_surface


def test_connection_repair_preserves_existing_directives():
    original = "`include \"defs.vh\"\nmodule top; .wbm_ack_i (1'b0)\nendmodule\n"
    changed = original.replace(".wbm_ack_i (1'b0)", ".wbm_ack_i (core_ack)")
    guard_repair_surface(original, changed)


def test_template_comment_repair_preserves_render_controls():
    original = "{% if second_memory %}\n`define ENABLE_SECOND_MEMORY\n{% endif %}\n"
    guard_repair_surface(original, "// review\n" + original)


@pytest.mark.parametrize("original,changed", (
    ("assert (ready);\n", "// assert (ready);\n"),
    ("module top; endmodule\n", "module top; initial $assertoff; endmodule\n"),
    ("module top; endmodule\n", "`define DISABLE_ASSERTIONS\nmodule top; endmodule\n"),
    ("`define CHECKS 1\nmodule top; endmodule\n",
     "`define CHECKS 0\nmodule top; endmodule\n"),
    ("assert ready report \"bad\";\n", "null;\n"),
    ("initial if (bad) $fatal(1);\n", "initial if (bad) $display(\"bad\");\n"),
    ("module top; endmodule\n", "module top; /* verilator lint_off WIDTH */ endmodule\n"),
    ("module top; /* verilator lint_on WIDTH */ endmodule\n", "module top; endmodule\n"),
    ("`timescale 1ns/1ps\nmodule top; endmodule\n",
     "`timescale 1ps/1ps\nmodule top; endmodule\n"),
    ("module top; endmodule\n", "module top; /* verilator public_flat */ endmodule\n"),
    ("`pragma protect begin\nmodule top; endmodule\n",
     "`pragma protect end\nmodule top; endmodule\n"),
    ("{% if second_memory %}\n`define ENABLE_SECOND_MEMORY\n{% endif %}\n",
     "{% if false %}\n`define ENABLE_SECOND_MEMORY\n{% endif %}\n"),
    ("{% if second_memory %}\n`define ENABLE_SECOND_MEMORY\n{% endif %}\n",
     "`define ENABLE_SECOND_MEMORY\n{% if second_memory %}\n{% endif %}\n"),
    ("`define ENABLE_SECOND_MEMORY\nmodule top; endmodule\n",
     "/*\n`define ENABLE_SECOND_MEMORY\n*/\nmodule top; endmodule\n"),
))
def test_assertion_or_compiler_control_edits_reject(original, changed):
    with pytest.raises(WorkflowInputError, match="assertion-bearing|compiler and template|tool pragmas|block-comment"):
        guard_repair_surface(original, changed)
