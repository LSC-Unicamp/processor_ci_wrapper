# Active AHB runtime pins after selected observers

The accepted Wrapper tip `a82597a` contains two changes since the last AHB runtime pin checkpoint. `ce53fb2` adds a selected AHB top admission in `main.py`; `a82597a` adds a `neorv32_record_binding_opt_in`-guarded post-render operation check in `core/make_wrapper.py`. The NEORV32 hook cannot execute for the selected AHB Single route. The AHB admission does execute and can change which diagnostic is first for malformed sources, so both active source pins are refreshed without changing historical receipts or runtime assertions.

The current `main.py` SHA-256 is `dd1ce48511aa1835d55ccf653f97ff21d7f9434f77c4f8499646f471dc122054`; `core/make_wrapper.py` is `9e17ce800f8d5ed2c5f348074b5e1b92c39d8941d24047edc927f2c5b0c1e9a6`. The six other pinned inputs still match. The prior accepted AHB SV/VHDL generated-wrapper and runtime receipts remain unchanged. This is a pin update and source review, not a fresh HDL claim.

Risk: low for pin metadata. The focused valid selected and omitted profile controls passed `4 passed, 6 deselected`; syntax and staged diff checks passed. Running the full pure profile module exposed an existing diagnostic-order failure in both SV and VHDL negative cases: the test expects `HWDATA output width 32`, while new selected-top admission rejects earlier with `AHB Single selected-top admission failed: Selected AHB protocol is unsupported: ahblite-master32 port direction or width differs from the selected profile.` The negative still fails closed; its expected diagnostic needs a separate review. No HDL rerun was made and no test expectation was changed here.

The frozen checklist and ledger were not edited.
