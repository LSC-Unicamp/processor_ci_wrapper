"""Replay the pinned CV32E40S RVFI/control evidence without simulation."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PINS = {
    "historical_smoke": ("docs/p0-cv32e40s-historical-pair-2026-12-10.json", "aab72bb4fc3f64a2f6a21324889cd3b118b36592676f35c9420118092a64263f"),
    "fence_smoke": ("docs/p0-cv32e40s-fence-candidate-2026-12-10.json", "cc0d6a60150070e420a6b5b212ded94b424fd7e78984d78ca955bbb27f063279"),
    "response_edges": ("docs/p0-cv32e40s-response-trace-2026-12-10.json", "b72d85e9164b9ed88a8c1d5cace46282798c3a846c7cc4bce3ee246483a6f919"),
    "rvfi": ("docs/p0a-cv32e40s-passive-rvfi-checkpoint.json.gz", "a9c6293d295d42b6b70ce12a821fab447def15fda4308c8e0ceef8da21a276bf"),
    "reference_post_write": ("docs/p0a-cv32e40s-passive-rvfi-post-write-checkpoint.json.gz", "cc5425318020c0722a441db63816a61a96280c10fdea815e4209625bf4fd6cf5"),
    "fence_control": ("docs/p0a-cv32e40s-fence-control-checkpoint.json.gz", "cbdeb24b49ca8819452d48ce9e1e6782c983ce8823e3697da0ea55a79966f2a2"),
    "response_control": ("docs/p0a-cv32e40s-response-control-checkpoint.json.gz", "9fc258c907c136f9e2b7aceb5ce752f760e73cd3ebea24b4f9e9498f2d55caef"),
}


def _read_pinned(name: str) -> dict:
    relative, expected = PINS[name]
    blob = (ROOT / relative).read_bytes()
    actual = hashlib.sha256(blob).hexdigest()
    if actual != expected:
        raise ValueError(f"{name}: saved evidence SHA-256 changed: {actual}")
    if relative.endswith(".gz"):
        blob = gzip.decompress(blob)
    record = json.loads(blob)
    if not isinstance(record, dict):
        raise ValueError(f"{name}: evidence is not a JSON object")
    return record


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def _first_missing(subject: dict, reference: dict) -> dict:
    observed = subject["retired"]
    expected = reference["retired"]
    _require(len(observed) < len(expected) and observed == expected[:len(observed)],
             "RVFI subject is not a strict reference prefix")
    _require(subject["retired_mem_writes"] == [
        item for item in reference["retired_mem_writes"]
        if item["order"] <= len(observed)
    ], "RVFI memory-write prefix differs")
    return expected[len(observed)]


def classify() -> dict:
    records = {name: _read_pinned(name) for name in PINS}
    rvfi = records["rvfi"]
    post = records["reference_post_write"]
    fence = records["fence_control"]
    response = records["response_control"]
    edge = records["response_edges"]
    _require(all(item.get("status") == "captured" for item in (rvfi, post, fence, response)),
             "RVFI/control capture status changed")
    _require(rvfi["pins"] == post["pins"] == fence["pins"] == response["pins"],
             "matched core/config/image/tool pins differ")
    _require(records["historical_smoke"]["signature"]["status"] == "pass" and
             records["fence_smoke"]["smoke"]["status"] == "pass",
             "historical signature smoke is not recorded as passing")

    a, b = rvfi["variants"]["A"], rvfi["variants"]["B"]
    c, d, e = post["variants"]["C"], fence["D"], response["E"]
    _require(all(item["status"] == "signature_missing" and
                 any(line.startswith("RESULT:TIMEOUT ") for line in item["prior_parser"]["result_lines"])
                 and item["prior_parser"]["final_state"] is None and
                 item["terminal_bound_snapshot"]["tohost_word"] == "00000000"
                 for item in (a, b, e)),
             "A/B/E bounded noncompletion status changed")
    _require(c["status"] == d["status"] == "pass" and
             c["prior_parser"]["final_state"]["tohost_value"] == "0x00000001" and
             d["prior_parser"]["final_state"]["tohost_value"] == "0x00000001" and
             c["terminal_bound_snapshot"]["tohost_word"] ==
             d["terminal_bound_snapshot"]["tohost_word"] == "00000001",
             "C/D completed positive reference changed")
    _require(e["retired"] == b["retired"] and
             e["retired_mem_writes"] == b["retired_mem_writes"] and
             e["prior_parser"]["accepted_bus_events"] == b["prior_parser"]["accepted_bus_events"] and
             e["prior_parser"]["register_effects"] == b["prior_parser"]["register_effects"] and
             e["terminal_bound_snapshot"] == b["terminal_bound_snapshot"],
             "one-line response control E differs from B")
    _require(d["retired"] == c["retired"] and
             d["retired_mem_writes"] == c["retired_mem_writes"] and
             d["prior_parser"]["accepted_bus_events"] == c["prior_parser"]["accepted_bus_events"] and
             d["prior_parser"]["register_effects"] == c["prior_parser"]["register_effects"] and
             d["prior_parser"]["final_state"] == c["prior_parser"]["final_state"] and
             d["terminal_bound_snapshot"] == c["terminal_bound_snapshot"],
             "one-line fence control D differs from C")
    first_a = _first_missing(a, e)
    first_b = _first_missing(b, d)
    _require((first_a["order"], first_a["pc"], first_a["insn"], first_a["mem_write"]) ==
             (29, "00041104", "24832823", 1), "A first blocked operation changed")
    _require((first_b["order"], first_b["pc"], first_b["insn"], first_b["mem_write"]) ==
             (2546, "000034fc", "0000100f", 0), "B first blocked operation changed")
    _require(a["prior_parser"]["accepted_bus_events"] ==
             e["prior_parser"]["accepted_bus_events"][:1],
             "A's first accepted bus event differs from response control")
    _require(b["prior_parser"]["accepted_bus_events"] ==
             d["prior_parser"]["accepted_bus_events"][:765],
             "B's accepted bus prefix differs from fence control")
    edge_rows = [row for row in edge["ordered_edge_trace"]
                 if row.startswith(("EDGE:80,POST", "EDGE:82,PRE", "EDGE:82,POST"))]
    _require(len(edge_rows) == 3 and
             "req=1,gnt=1,ack=1,rvalid=0,we=1,addr=00008360" in edge_rows[0] and
             "req=1,gnt=1,ack=1,rvalid=0,we=1,addr=00008360" in edge_rows[1] and
             "rvalid=0" in edge_rows[2], "historical store response edge changed")
    _require(response["wrapper"]["E_sha256"] == response["wrapper"]["B_sha256"] and
             response["wrapper"]["changed_line_1based"] == 199 and
             response["wrapper"]["before"].strip() ==
             "data_rvalid_q <= data_mem_cyc && !data_mem_we && _data_mem_ack;" and
             response["wrapper"]["after"].strip() ==
             "data_rvalid_q <= data_mem_cyc && _data_mem_ack;" and
             fence["wrapper"]["changed_line_1based"] == 264 and
             fence["wrapper"]["before"] == "    .fencei_flush_ack_i  (0)," and
             fence["wrapper"]["after"] == "    .fencei_flush_ack_i  (1'b1),",
             "one-line wrapper controls changed")

    return {
        "schema": "wrapper-p0a-cv32e40s-failure-classification/v1",
        "evidence": {name: {"path": path, "sha256": digest}
                     for name, (path, digest) in PINS.items()},
        "matched_pins": rvfi["pins"],
        "positive_reference": {
            "variants": ["C", "D"], "retirements": len(c["retired"]),
            "tohost_word": c["terminal_bound_snapshot"]["tohost_word"],
            "completed": True,
            "one_line_D_matches_C_retirement_bus_and_final": True,
        },
        "failures": {
            "A": {
                "signature_smoke": "pass", "execution": "bounded_noncompletion",
                "first_absent_reference_retirement": first_a,
                "retired_prefix_length": len(a["retired"]),
                "accepted_bus_prefix_length": len(a["prior_parser"]["accepted_bus_events"]),
                "first_accepted_bus_event": a["prior_parser"]["accepted_bus_events"][0],
                "response_edges": edge_rows,
                "control": "E changes only the write-response gate, is byte-identical to B, and retires the blocked store",
                "classification": "wrapper_write_response_gate_stall_in_pinned_profile",
                "completed_wrong_final_state": False,
            },
            "B": {
                "signature_smoke": "pass", "execution": "bounded_noncompletion",
                "first_absent_reference_retirement": first_b,
                "retired_prefix_length": len(b["retired"]),
                "accepted_bus_prefix_length": len(b["prior_parser"]["accepted_bus_events"]),
                "last_accepted_bus_event": b["prior_parser"]["accepted_bus_events"][-1],
                "fence_ack_source_before": fence["wrapper"]["before"],
                "fence_ack_source_after": fence["wrapper"]["after"],
                "control": "D changes only the fence ACK tie-off and matches completed C retirement, bus and final state",
                "classification": "wrapper_fence_ack_tieoff_stall_in_pinned_profile",
                "live_fence_ack_edge_observed": False,
                "completed_wrong_final_state": False,
            },
        },
        "limits": [
            "A and B timed out; zero tohost is a terminal-bound snapshot, not a completed wrong final state.",
            "The first difference is in the captured retirement stream; unlogged CSR state may have diverged earlier.",
            "B's fence ACK is proven from source and the one-line control, not a sampled live ACK edge.",
            "Both defects use one pinned core and ACT image; representative profile breadth remains separate.",
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="Write deterministic JSON to this path")
    args = parser.parse_args()
    payload = json.dumps(classify(), indent=2, sort_keys=True) + "\n"
    if args.output is None:
        print(payload, end="")
    else:
        args.output.write_text(payload, encoding="utf-8")


if __name__ == "__main__":
    main()
