"""Conservative edit boundary for private MCP HDL repairs."""

from __future__ import annotations

import re

from core.workflow.initial import WorkflowInputError


_ASSERTION_SURFACE = re.compile(
    r"(?i)\b(?:assert\w*|assume|cover|property|restrict|ndebug|report|severity)\b"
    r"|(?:no|disable)[_-]?assert\w*"
    r"|\$(?:assert(?:off|on|kill)|fatal|error|warning|stop|finish)\b"
    r"|\b(?:lint_(?:off|on)|translate_(?:off|on)|synthesis[_-]?off)\b"
)
_TOOL_PRAGMA = re.compile(r"(?i)\b(?:verilator|synopsys|synthesis|pragma)\b")
_CONTROL_OR_TEMPLATE = re.compile(
    r"(?m)^[ \t]*`[a-zA-Z_]\w*[^\n]*"
    r"|{[%#][\s\S]*?[%#]}|{{[\s\S]*?}}"
)


def guard_repair_surface(original: str, changed: str) -> None:
    """Refuse assertion-bearing HDL and edits to compile-control directives.

    The bounded workflow repairs connections or adapter state logic. A file
    with assertions needs a separately reviewed repair path that can prove
    assertion preservation. Existing preprocessor/pragma lines may remain,
    but their exact ordered text cannot change through this API.
    """
    if _ASSERTION_SURFACE.search(original) or _ASSERTION_SURFACE.search(changed):
        raise WorkflowInputError("assertion-bearing HDL is outside bounded MCP repair")
    if any(marker in text for text in (original, changed) for marker in ("/*", "*/")):
        raise WorkflowInputError("block-comment-bearing HDL is outside bounded MCP repair")
    if _TOOL_PRAGMA.search(original) or _TOOL_PRAGMA.search(changed):
        raise WorkflowInputError("tool pragmas are outside bounded MCP repair")
    if _CONTROL_OR_TEMPLATE.findall(original) != _CONTROL_OR_TEMPLATE.findall(changed):
        raise WorkflowInputError("compiler and template controls cannot change in MCP repair")
