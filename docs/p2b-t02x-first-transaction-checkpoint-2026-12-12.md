# T02x first bus transactions — 2026-12-12

Foundation `98b0be4`. One private-root real GHDL job reused the accepted generated T02x read-only instruction opt-in and its seven original source pins from [the prior raw job](p2b-t02x-readonly-job-raw-2026-12-12.json). The original config SHA-256 is `b173d5524e956838690ca75a16f5186d634a98f98bfb09b896db4f1b97478c1d`; the disposable selected config SHA-256 is `49cd0cb780fff63b135c445558b35701ed543f5ef7b026a2fd17e4febc6a9601`. The authored patch SHA-256 is `f10e179c5fcb6610027e3abe352b3a58a85b8ef8e9061c2d1bdee5286242c4ad`. The selected wrapper regenerated at 7,091 bytes with exact SHA-256 `66c7486db2f724b11fdbab73d97f360122a9850c809b58876ebd832b20a3b906`; the instruction image `internal/memory.hex` SHA-256 is `5adad510333a71b8b538f440db4f082579a40e8b06e678910994e4571344d5ec`.

The seven original source SHA-256 pins were checked before source preparation:

| Selected file under `cores/T02x` | SHA-256 |
| --- | --- |
| `klessydra-t0-2th/PKG_RiscV_Klessydra_thread_parameters.vhd` | `dc23359f8416d8767b54756a63fb011909449ec9c8bce3447cfa6c63f6a5a4c4` |
| `klessydra-t0-2th/PKG_RiscV_Klessydra.vhd` | `8950c817c056c90f3b92ff0fe71c2c3b9e1994e626e101c3b01ed9c008978021` |
| `klessydra-t0-2th/STR-Klessydra_top.vhd` | `db9d10b8f1a12f98bc56684f76ae0f7c7c1ff6ac5d4e7c40ba9697ea28f11263` |
| `klessydra-t0-2th/RTL-Processing_Pipeline.vhd` | `16ed7730874a1e7d7da9ec445fd83e382e7ff39eb146053f5b0b14456271b133` |
| `klessydra-t0-2th/RTL-Program_Counter_unit.vhd` | `d4920b230b2b94cd4bbed6ee0bd49b3fda119258abfde5ef63340aef7f8c1d4b` |
| `klessydra-t0-2th/RTL-CSR_Unit.vhd` | `11ad5e737b9c33d1ee3ab7881bdf04e646d3597d094d592ac4269fc078be52c5` |
| `klessydra-t0-2th/RTL-Debug_Unit.vhd` | `1b8bab4f4176164b9327939af378d443cc0b9800d01605d0e50c7e98c8c40987` |

The current Wrapper source pins were `main.py` `2160643b2e105e878f3c70162b3e9f3933e9d4c5c21ef819708909e9c1b32b77`, `core/make_wrapper.py` `7740a203d23383675c6f0a95dc23d8459394c4d141696890b3833dded1812d6c`, `core/hdl_process.py` `84fd2e807df53d4d98a3992c38ff59cc44edc2ecdcbeb563e7079dd3b59349cd`, `internal/memory.vhd` `a476936d633c9620468a414ad440c6e051dfb06aa87578e05e0bc150d60e783d`, `internal/verification_top.vhd` `08b9ce18ae6b655025c697bc263d382780922b09eedf0f19726d4e0f2fec52dc`, and `internal/verification_tb.vhd` `953414c1de566c3873326f3dceb982aa7e717907d4f8be9343bfdff89140d4b5`. GHDL was 6.0.0. Before launch, MemAvailable was 24,316,364 KiB and `/tmp` free was 15,631,776 KiB.

## Exact job and independent oracle

The three GHDL commands each returned zero. `-i` used `ghdl -i --std=08 --work=work --workdir=/tmp/p2b-t02x-directed-xu1mund3/build -P/tmp/p2b-t02x-directed-xu1mund3/build` followed in order by the seven source paths under `/var/tmp/wrapper-source-gsdcnyul/source/` listed above, `/tmp/p2b-t02x-directed-xu1mund3/.wrapper-candidate-kveldw4m/T02x.vhd`, `/home/gabcro/orca/workspaces/processor_ci_wrapper/wrapper-t02x-directed-evidence/internal/memory.vhd`, `/tmp/p2b-t02x-directed-xu1mund3/build/verification_top.vhd`, and `/tmp/p2b-t02x-directed-xu1mund3/build/verification_tb.vhd`. Elaboration argv was `ghdl -m --std=08 --work=work --workdir=/tmp/p2b-t02x-directed-xu1mund3/build -P/tmp/p2b-t02x-directed-xu1mund3/build verification_tb`. Runtime argv was `ghdl -r --std=08 --work=work --workdir=/tmp/p2b-t02x-directed-xu1mund3/build -P/tmp/p2b-t02x-directed-xu1mund3/build verification_tb --vcd=/tmp/p2b-t02x-directed-xu1mund3/build/build/top.vcd`. The private files were cleaned after the test.

The test independently selected unique `verification_tb.dut` VCD declarations at the GHDL `1 fs` timescale and sampled their values **immediately before** the rising edge, rather than treating a signature report as a transaction. Its finite first-failure oracle compared:

| Accepted edge | Required request and response | Result |
| --- | --- | --- |
| 25 ns, instruction | `core_cyc=core_stb=core_ack=1`, `core_we=0`, `core_addr=0`, `core_data_in=0x00500593` | Match |
| 155 ns, data write | `data_mem_cyc=data_mem_stb=data_mem_we=data_mem_ack=1`, `data_mem_addr=0x3C`, `data_mem_data_out=5`; no earlier data completion at sampled rising edges | Match |

`first_failure` was null. The stock validator separately returned `pass/signature`, `smoke_only=true`, with `directed_validation=unknown` and zero validator-counted transactions; its signature monitor stopped at cycle 16. The two checked bus-side acceptances are **narrow directed evidence**, not proof that the CPU consumed a later registered response, nor ISA, full protocol, or general binding validation. The enclosing process peak RSS was 46,892 KiB, wall time 0.51 s, and private-root scratch reached 57,340 bytes. One focused executable test passed; a pure replay of the saved prior VCD checked the oracle after a source-only timescale guard addition, and syntax/diff checks passed. P2-B remains Open.
