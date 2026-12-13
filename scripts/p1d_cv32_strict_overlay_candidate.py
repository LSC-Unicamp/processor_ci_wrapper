"""Byte-pinned disposable CV32E40S strict overlay with one duplicate macro removed."""

from __future__ import annotations

import hashlib
from collections.abc import Sequence


ORIGINAL_SHA256 = 'e2e78b35e7a46cfce55f3d2a5c7d106a60ef4efe4f32a7c6e6f181fb8714b3b2'
CANDIDATE_SHA256 = 'bf17c1df5aea4ab7cb869e4a52a334470f3871ccebd4812a50017e6f3c9ecb12'
DEFINE_LINE = b'`define ENABLE_SECOND_MEMORY\n'


def strict_overlay_candidate(original: bytes, compile_argv: Sequence[str]) -> bytes:
    """Keep the selected topology defined by the exact strict command-line flag."""
    if hashlib.sha256(original).hexdigest() != ORIGINAL_SHA256:
        raise ValueError('selected C overlay bytes changed')
    if type(compile_argv) not in (tuple, list) or compile_argv.count('-DENABLE_SECOND_MEMORY') != 1:
        raise ValueError('strict command must define second memory exactly once')
    if original.count(DEFINE_LINE) != 1:
        raise ValueError('expected exactly one duplicate source definition')
    candidate = original.replace(DEFINE_LINE, b'', 1)
    if hashlib.sha256(candidate).hexdigest() != CANDIDATE_SHA256:
        raise ValueError('strict candidate bytes changed')
    return candidate
