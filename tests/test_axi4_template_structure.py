"""Check that the two legacy SV AXI4 snippets form one legal scope."""

import re
import unittest
from collections import Counter

from core.bus_defines import axi4_adapter, axi4_data_adapter


_DECLARATION = re.compile(r"\blogic(?:\s+\[[^\]]+\])?\s+([A-Z][A-Z0-9_]*)\s*;")
_CONNECTION = re.compile(r"\.AXI_[A-Z0-9_]+\s*\(\s*([A-Z][A-Z0-9_]*)\s*\)")
_INSTANCE = re.compile(r"\)\s+(u_[A-Za-z0-9_]+)\s*\(")


class Axi4TemplateStructureTest(unittest.TestCase):
    def test_core_and_data_snippets_have_complete_distinct_locals(self) -> None:
        templates = (axi4_adapter, axi4_data_adapter)
        all_declarations = Counter()
        instance_names = []
        for template in templates:
            declarations = Counter(_DECLARATION.findall(template))
            connections = _CONNECTION.findall(template)
            instances = _INSTANCE.findall(template)
            self.assertEqual(len(instances), 1)
            self.assertTrue(connections)
            self.assertEqual(set(connections), set(declarations))
            self.assertTrue(all(count == 1 for count in declarations.values()))
            all_declarations.update(declarations)
            instance_names.extend(instances)
        self.assertTrue(all(count == 1 for count in all_declarations.values()))
        self.assertEqual(len(instance_names), len(set(instance_names)))


if __name__ == "__main__":
    unittest.main()
