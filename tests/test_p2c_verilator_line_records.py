"""Pure checks of the two pinned Verilator -E line-record observations.

No HDL tool is run by this module. The records are copied verbatim from the
same two invocations described in docs/p2c-verilator-line-records-2026-12-12.md.
"""

import hashlib
import re
import unittest


ROOT = "/tmp/p2c-line-records-816cqdub"
TOP = f"{ROOT}/chip.sv"
FIRST = f"{ROOT}/first dir/width.vh"
NESTED = f"{ROOT}/first dir/nested.vh"
SECOND = f"{ROOT}/second/width.vh"

# Exact stdout lines, including line numbers, quoted absolute paths, and flags.
FIRST_ORDER_RECORDS = (
    f'`line 1 "{TOP}" 1',
    f'`line 1 "{TOP}" 0',
    f'`line 1 "{FIRST}" 1',
    f'`line 1 "{FIRST}" 0',
    f'`line 1 "{NESTED}" 1',
    f'`line 3 "{NESTED}" 0',
    f'`line 1 "{FIRST}" 2',
    f'`line 2 "{FIRST}" 0',
    f'`line 4 "{FIRST}" 0',
    f'`line 1 "{TOP}" 2',
    f'`line 2 "{TOP}" 0',
    f'`line 5 "{TOP}" 0',
    f'`line 7 "{TOP}" 0',
)
SECOND_ORDER_RECORDS = (
    f'`line 1 "{TOP}" 1',
    f'`line 1 "{TOP}" 0',
    f'`line 1 "{SECOND}" 1',
    f'`line 3 "{SECOND}" 0',
    f'`line 1 "{TOP}" 2',
    f'`line 2 "{TOP}" 0',
    f'`line 5 "{TOP}" 0',
    f'`line 7 "{TOP}" 0',
)

SOURCE_BYTES = {
    TOP: (b'`include "width.vh"\n`ifdef NEVER_DEFINED\n`include "ghost.vh"\n'
          b'`endif\nmodule chip; localparam int W = `WIDTH; endmodule\n'),
    FIRST: b'`include "nested.vh"\n`define WIDTH `NESTED\n',
    NESTED: b'`define NESTED 3\n',
    SECOND: b'`define WIDTH 2\n',
    f"{ROOT}/second/nested.vh": b'`define NESTED 9\n',
    f"{ROOT}/first dir/ghost.vh": b'`define WIDTH 99\n',
}
SOURCE_SHA256 = {
    TOP: "e882fda7f1bd6cefedd709f7215ec55b974eabe68e76d0409a7e000c65cb630e",
    FIRST: "ac74b218fb8c1c206bdc9936c18cb2b949744197376f1d3fb4e26d9130b9c0fb",
    NESTED: "88bd262ed57b946bcacf3cfdb54d542c810bec4e7630bc8b6ed30e5ccdfcd733",
    SECOND: "7b87a76686d795fdb3acf17c5e9ecf634be696f89e8c0e24392027d02cd635d5",
    f"{ROOT}/second/nested.vh": "687fa409d96fe8d947ddd672671f093eba16a5bd2b465767682d82f8737800c5",
    f"{ROOT}/first dir/ghost.vh": "d031648ee4045a5f6ce82ff5535eb5df4abb834cd05fb7190fbd7fa5cf1e98e7",
}

LINE = re.compile(r'^`line ([1-9][0-9]*) "([^"\n]+)" ([012])$')


def selected_headers(records, known_paths, expected_headers):
    """Accept only a well-formed, resolved stack for this finite fixture."""
    stack = []
    headers = set()
    for record in records:
        match = LINE.fullmatch(record)
        if match is None:
            raise ValueError("malformed line record")
        path, flag = match.group(2), match.group(3)
        if path not in known_paths:
            raise ValueError("unresolved or ambiguous path")
        if flag == "1":
            if not stack and path != TOP:
                raise ValueError("unexpected root")
            if stack:
                headers.add(path)
            stack.append(path)
        elif flag == "2":
            if len(stack) < 2 or stack[-2] != path:
                raise ValueError("invalid return")
            stack.pop()
        elif not stack or stack[-1] != path:
            raise ValueError("invalid current file")
    if stack != [TOP]:
        raise ValueError("incomplete line stack")
    if headers != expected_headers:
        raise ValueError("missing or unexpected selected header")
    return headers


class VerilatorLineRecordTest(unittest.TestCase):
    def test_pinned_bytes_and_selected_full_paths(self):
        for path, data in SOURCE_BYTES.items():
            self.assertEqual(hashlib.sha256(data).hexdigest(), SOURCE_SHA256[path])
        self.assertEqual(selected_headers(FIRST_ORDER_RECORDS, SOURCE_BYTES, {FIRST, NESTED}), {FIRST, NESTED})
        self.assertEqual(selected_headers(SECOND_ORDER_RECORDS, SOURCE_BYTES, {SECOND}), {SECOND})

    def test_missing_record_rejected(self):
        records = tuple(
            r for r in FIRST_ORDER_RECORDS
            if NESTED not in r and r != f'`line 1 "{FIRST}" 2'
        )
        with self.assertRaises(ValueError):
            selected_headers(records, SOURCE_BYTES, {FIRST, NESTED})
        with self.assertRaises(ValueError):
            selected_headers(FIRST_ORDER_RECORDS[:-1] + (f'`line 1 "{FIRST}" 2',), SOURCE_BYTES, {FIRST, NESTED})

    def test_ambiguous_or_unknown_path_rejected(self):
        for replacement in ('width.vh', 'first dir/width.vh', f'{ROOT}/other/width.vh'):
            records = tuple(r.replace(FIRST, replacement) for r in FIRST_ORDER_RECORDS)
            with self.subTest(replacement=replacement), self.assertRaises(ValueError):
                selected_headers(records, SOURCE_BYTES, {FIRST, NESTED})

    def test_malformed_record_rejected(self):
        with self.assertRaises(ValueError):
            selected_headers(FIRST_ORDER_RECORDS + ('`line 1 "unterminated 0',), SOURCE_BYTES, {FIRST, NESTED})


if __name__ == "__main__":
    unittest.main()
