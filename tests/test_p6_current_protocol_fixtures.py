"""Run the certified protocol benches against the current adapter sources.

The original test nodes and their historical hashes remain immutable. This
qualification names the current adapter hash explicitly and reuses each
independent bench/oracle without allowing an archived node to be unskipped.
"""

from __future__ import annotations

import hashlib
import importlib
import inspect
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
CASES = (
    ("test_p4a_ahb_stalled_slave", "test_p4a_opt_in_with_independent_stalled_slave",
     "ADAPTER_SHA256", "internal/ahblite_to_wishbone.sv",
     "a4a642e3ab0aa94f13ebdd135855ffa0d98cd96ba46f2096e61f1144b02c2561"),
    ("test_p4a_ahb_vhdl_stalled_single", "test_vhdl_ahb_single_default_withdrawal_and_optin_hold",
     "PIN", "internal/ahblite_to_wishbone.vhd",
     "7b29b14b49fea7906d8c9b6b1e367079c6f8462b17df480bd909931d215080ba"),
    ("test_p4a_axi4lite_sv_arrival_order", "test_sv_axi4lite_optin_simultaneous_arrival_serialization",
     "ADAPTER_SHA256", "internal/axi4lite_to_wishbone.sv",
     "f239f2b687ba6e43b3d58a0581521e62a6bef857c34bd8d9ba0ebd6fcc837cca"),
    ("test_p4a_axi4lite_vhdl_arrival_order", "test_vhdl_axi4lite_optin_simultaneous_arrival_serialization",
     "ADAPTER_SHA256", "internal/axi4lite_to_wishbone.vhd",
     "ca5e2a21208703d514f8ac23d8475e7b977d6aa03dd6ea9fe4605c9a1db3a3e9"),
    ("test_p4a_simple_axi4_sv_accepted_handshake", "test_simple_sv_axi4_accepted_handshake_once",
     "EXPECTED_SHA", "internal/axi4_to_wishbone.sv",
     "c882acb3ef8e5d0188de4fc14c2272b6c3b3d315f0447317f014988e0c5d1fdc"),
    ("test_p4a_simple_axi4_vhdl_accepted_handshake", "test_simple_vhdl_axi4_accepted_handshake_once",
     "PIN", "internal/axi4_to_wishbone.vhd",
     "138585911aab4a9e51264c3b1d563243e984f48ce4b87d37a0ff3e06a7e8c551"),
)


@pytest.mark.parametrize("module_name,function_name,pin_name,source,expected", CASES,
                         ids=("ahb_sv", "ahb_vhdl", "axi4lite_sv", "axi4lite_vhdl",
                              "simple_axi4_sv", "simple_axi4_vhdl"))
def test_current_protocol_fixture(module_name, function_name, pin_name, source, expected,
                                  monkeypatch, tmp_path):
    module = importlib.import_module(module_name)
    assert module.ADAPTER == ROOT / source
    assert hashlib.sha256(module.ADAPTER.read_bytes()).hexdigest() == expected
    # The archived function pins its original source. Override that module-local
    # constant only within this current-route invocation; do not alter receipts.
    monkeypatch.setattr(module, pin_name, expected)
    function = getattr(module, function_name)
    kwargs = {"tmp_path": tmp_path} if "tmp_path" in inspect.signature(function).parameters else {}
    function(**kwargs)
