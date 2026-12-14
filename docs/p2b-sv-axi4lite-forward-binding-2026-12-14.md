# Selected SV AXI4-Lite forward binding

The selected public SV AXI4-Lite core and dual routes already checked the adapter-to-Processor feedback inputs. They did not check the eleven Processor-to-adapter forward outputs. A selected Processor with a 16-bit `AWADDR` or `DATA_AWADDR`, or with an extra alias to the same forward net, could pass this mapping stage and emit a mismatched or ambiguous adapter association.

The selected SV branch now applies the existing 32-bit AXI4-Lite forward port contract to each selected role before rendering. It requires an exact authored identity map, one output declaration, a resolved flat width, and one mapping per forward net. The contract matches the `AXI4Lite_to_Wishbone` input inventory at the generated wrapper's 32-bit address/data settings. The simple AXI4 branch keeps its existing checks and diagnostics. Omitted and legacy routes do not enter the new guard and retain their prior output bytes.

Risk: medium, confined to selected mapping admission. The focused pure feedback module passed 9 tests, the selected public dual module passed 11, and the directly implicated core feedback/default-byte controls passed 7 with two HDL tests deselected. The final focused core/DATA wrong-width and alias regression passed after adding the DATA role mutation. Python syntax and staged diff checks passed; no HDL compile or simulation ran.

This rejects known width and alias ambiguity for the selected SV AXI4-Lite core/dual forward nets. It does not qualify adapter timing, reset, errors, fairness, full AXI4, other Processor ports or general P2-B closure. The frozen checklist and ledger were not edited.
