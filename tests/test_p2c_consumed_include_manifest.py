"""Bounded, pure checks of the Verilator 5.054 -E --MMD probe artifacts.

These fixtures describe observed output, not a production manifest reader.
"""

from __future__ import annotations

import hashlib
import re
import tempfile
import unittest
from pathlib import Path


SOURCE = b'`include "width.vh"\nmodule chip; localparam int W = `WIDTH; endmodule\n'
FIRST = b'`define WIDTH 1\n'
SECOND = b'`define WIDTH 2\n'
NESTED_FIRST = b'`include "nested.vh"\n`define WIDTH `NESTED\n'
NESTED = b'`define NESTED 3\n'
OBSERVED_HASHES = {
    'chip.sv': '9a449133c0a05fac25f87f3b2e510c353191705f1fd34e03685afc131d15dfde',
    'first/width.vh': '11ebed8eacd33b86231551b007a45056c07beba099b823ff5b72f8702dfd5415',
    'second/width.vh': '7b87a76686d795fdb3acf17c5e9ecf634be696f89e8c0e24392027d02cd635d5',
    'first dir/width.vh': 'ac74b218fb8c1c206bdc9936c18cb2b949744197376f1d3fb4e26d9130b9c0fb',
    'first dir/nested.vh': '88bd262ed57b946bcacf3cfdb54d542c810bec4e7630bc8b6ed30e5ccdfcd733',
}


def consumed_headers(depfile: bytes | None, source: Path, known: set[Path]) -> set[Path]:
    """Accept only the observed whitespace-free .d grammar and known paths."""
    if depfile is None:
        raise ValueError('missing dependency file')
    try:
        line = depfile.decode('utf-8')
    except UnicodeDecodeError as exc:
        raise ValueError('non-UTF-8 dependency file') from exc
    match = re.fullmatch(r'(\S+)  : (\S+(?: \S+)*) \n', line)
    if not match:
        raise ValueError('unrecognized dependency syntax')
    target, rhs = match.groups()
    if '\\' in line or not target.endswith('/Vchip__ver.d'):
        raise ValueError('escaping or target outside observed grammar')
    tokens = rhs.split(' ')
    if tokens.count('/usr/bin/verilator_bin') != 2:
        raise ValueError('unexpected tool dependencies')
    paths = [Path(token) for token in tokens if token != '/usr/bin/verilator_bin']
    if any(not path.is_absolute() or path not in known for path in paths):
        raise ValueError('unknown or ambiguous dependency path')
    if paths.count(source) != 1 or len(paths) != len(set(paths)):
        raise ValueError('source missing or duplicate dependency')
    return set(paths) - {source}


def require_exact_pins(consumed: set[Path], pins: set[Path]) -> None:
    if not consumed <= pins:
        raise ValueError('consumed header is not pinned by exact path')


class ConsumedIncludeManifestProbeTests(unittest.TestCase):
    def test_observed_simple_manifest_selects_one_duplicate_name(self) -> None:
        with tempfile.TemporaryDirectory() as dirname:
            root = Path(dirname)
            source = root / 'chip.sv'
            first = root / 'first/width.vh'
            second = root / 'second/width.vh'
            for path, contents, key in ((source, SOURCE, 'chip.sv'),
                                        (first, FIRST, 'first/width.vh'),
                                        (second, SECOND, 'second/width.vh')):
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(contents)
                self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(),
                                 OBSERVED_HASHES[key])
            observed = (f'{root}/obj/Vchip__ver.d  : /usr/bin/verilator_bin '
                        f'{source} {first} /usr/bin/verilator_bin \n').encode()
            consumed = consumed_headers(observed, source, {source, first, second})
            self.assertEqual(consumed, {first})
            require_exact_pins(consumed, {first})
            with self.assertRaisesRegex(ValueError, 'exact path'):
                require_exact_pins(consumed, {second})
            with self.assertRaisesRegex(ValueError, 'exact path'):
                require_exact_pins(consumed, {Path('width.vh')})

    def test_missing_ambiguous_and_escaping_manifest_fail_closed(self) -> None:
        with tempfile.TemporaryDirectory() as dirname:
            root = Path(dirname)
            source = root / 'chip.sv'
            first = root / 'first dir/width.vh'
            nested = root / 'first dir/nested.vh'
            second = root / 'second/width.vh'
            for path, contents, key in ((source, SOURCE, 'chip.sv'),
                                        (first, NESTED_FIRST, 'first dir/width.vh'),
                                        (nested, NESTED, 'first dir/nested.vh'),
                                        (second, SECOND, 'second/width.vh')):
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(contents)
                self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(),
                                 OBSERVED_HASHES[key])
            known = {source, first, nested, second}
            with self.assertRaisesRegex(ValueError, 'missing dependency file'):
                consumed_headers(None, source, known)
            # This is the second probe's literal .d shape: spaces are unescaped.
            observed = (f'{root}/obj/Vchip__ver.d  : /usr/bin/verilator_bin '
                        f'{source} {nested} {first} /usr/bin/verilator_bin \n').encode()
            with self.assertRaisesRegex(ValueError, 'ambiguous dependency path'):
                consumed_headers(observed, source, known)
            escaped = observed.replace(b'first dir', b'first\\ dir')
            with self.assertRaisesRegex(ValueError, 'escaping'):
                consumed_headers(escaped, source, known)


if __name__ == '__main__':
    unittest.main()
