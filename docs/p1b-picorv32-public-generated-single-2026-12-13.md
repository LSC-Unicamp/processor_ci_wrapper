# Public generated PicoRV32 Single masked-memory checkpoint

This selected profile uses the real pinned PicoRV32 source through public
`main.build_wrapper`, with an authored source-native `picorv32_wb` Wishbone
Single config in `tests/fixtures/p1b_picorv32_generated_single.json`.
The canonical flat config is unchanged. This is distinct from the earlier
test-only native bridge. P1-B remains Open for other topology, delay, width,
mask, and strict cases.

## Source-bound correction and generation

The source header places `// Wishbone interfaces` after an output and before
`input wb_rst_i`. The SV instance parser previously inherited `output` and
rendered `.wb_rst_i()`, leaving the generated core in an invalid reset state.
`core/make_wrapper.py` now removes comments from the port declaration block
before splitting directions. A focused regression checks the reset input;
the existing eight make-wrapper tests pass. The selected public render has
`.wb_rst_i(rst_core)`, `.wb_clk_i(clk_core)`, all eight source-native Wishbone
associations, and no DATA role. Its SHA-256 is
`0425077c586313fa2a5e7060c3bf417074e673142169153dbeb6f4ce3b1b25ca`.

The config differs from the pinned flat Pico config only by selecting the
source-provided `picorv32_wb` top and clock, explicit Wishbone Single
connections, and `simulation_use_preprocessed=true`. The latter selects the
actual preprocessed Pico unit instead of an unrelated discovered presynthesis
testbench. The selected config SHA-256 is
`b4e7c0822694a6e535ce46e2e7756512bd76ba6b584fb2b9e5d327d25d994469`;
the preprocessed unit SHA-256 is
`d9f46959e2c8fe00960876092d92a45a771d74656eb1dcf3c6b9af4f12abf6eb`.
The real core SHA is `0836050971b3c6cdd28ac3b1e5719a67fb645161912bef1e472e63995ceb0622`,
revision `87c89acc18994c8cf9a2311e871818e87d304568`. The test pins the
canonical config, selected config, generator, template, validator, responder,
harness and Verilator bytes. Public validation explicitly selects
`validation_backing="single_shared"`, supplies one image, and compiles
without `ENABLE_SECOND_MEMORY`; no second private Memory instance is selected.

## One run, first assertion, and saved replay

The one selected image contains nine RV32I instructions, word `5` at
`0x100`, and word `0xAABBCC00` at `0x104` (image SHA-256
`3151d29731ebef8e61e850f6fc3c12b2f968c5189cd1528d09256fc1a0a3d8f7`).
The program loads 5, stores it as a byte at `0x104`, reads the full word and
low byte, stores signature 5, then stores and reads back the complete
`0xAABBCC05` word at `0xfc`. The upper three bytes provide an independent
masked-write preservation check.

One Verilator compile and one short run returned zero in 5.46/0.004 s;
scratch was 1,820,932 bytes. The generic validator reported signature
**smoke only**. The independent edge monitor passed 50/50 CORE completions and
accepted events, with stable requests and no unsolicited ACKs. The initial
focused pytest assertion failed on the test's expected read select `0xf`.
Source inspection of `picorv32_wb` shows `wbm_sel_o <= mem_wstrb`; reads set
`mem_wstrb=0`. The core also replicates the byte store data as `0x05050505`
and uses select `0x1`, so the initial expected raw write data `5` was wrong.
The `Memory` responder ignores read select and applies the one selected byte
on write. This is a test oracle correction; no production RTL change or
second HDL run was made.

The corrected pure replay of the saved raw stdout at
`/tmp/p1b-pico-public-single-run-1213` matches seven exact data events:
read `(0x100,5,sel=0)`, masked write `(0x104,0x05050505,sel=1)`,
full-word and byte loads returning bus word `0xAABBCC05` at `0x104`,
signature write `(0x3c,5,sel=0xf)`, final write
`(0xfc,0xAABBCC05,sel=0xf)`, and final readback
`(0xfc,0xAABBCC05,sel=0)`. The first three instruction reads return the
pinned image words at addresses 0, 4 and 8. Raw `call-1/2` outputs, exact argv,
hashes, initial `checkpoint.json` and derived `saved-replay.json` are retained
there. The final pytest version was not HDL-rerun under the one-run budget.

This supports one selected real generated 32-bit Single physical backing and
masked operation. It does not qualify the canonical default Pico generator
selection, other masks/lanes, delayed or seeded responses, or broader P1-B.
