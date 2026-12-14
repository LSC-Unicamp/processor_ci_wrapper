"""Pure replay of the exact first AHB VHDL grouped-port XML diagnostic."""

import gzip
import hashlib
from pathlib import Path
import xml.etree.ElementTree as ET

import pytest

from core.ghdl_port_evidence import _selected_port_subtype


SAVED = Path(__file__).parent / 'fixtures/p2a_ahb_grouped_vhdl_ghdl.xml.gz'
RAW_SHA = 'a623e4d52d45a9e0b48eb4b1f2ab956c79e22d73143b0dd11191d8bdb5597548'


def test_grouped_vhdl_subtype_ref_matches_original_ieee_type():
    raw = gzip.decompress(SAVED.read_bytes())
    assert hashlib.sha256(raw).hexdigest() == RAW_SHA
    root = ET.fromstring(raw)
    entity = next(node for node in root.iter()
                  if node.get('kind') == 'entity_declaration' and
                  node.get('identifier') == 'fixture_core')
    ports = entity.findall('./port_chain/el')
    prior = {}
    selected = {port.get('identifier'): _selected_port_subtype(port, prior)
                for port in ports}
    assert selected['rst_ni'] is selected['clk_i']
    assert selected['rst_ni'].get('identifier') == 'std_logic'
    assert selected['hburst'] is selected['hsize']
    assert selected['hburst'].find('subtype_type_mark').get('identifier') == 'std_logic_vector'
    grouped = next(port for port in ports if port.get('identifier') == 'rst_ni')
    reference = grouped.find('subtype_indication')
    old = reference.get('ref')
    reference.set('ref', 'missing')
    with pytest.raises(ValueError, match='missing or forward'):
        _selected_port_subtype(grouped, prior)
    reference.set('ref', old)
