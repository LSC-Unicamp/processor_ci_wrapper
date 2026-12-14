# Private VexRiscv AXI generator observation

This is a bounded observation of an **unselected** local generator at Wrapper
`bb126fd1b74fa7d4d50651e0521ea0e0d6df62e8`. It does not change the public
route or admit a named Dual profile. The ordered 68-port record and exact
profile comparison are in
[`p2a-vex-axi-dual-generator-observation-2026-12-14.json`](p2a-vex-axi-dual-generator-observation-2026-12-14.json).

The private copy came from clean VexRiscv checkout
`2130484fe93c04edc0f17a4991108fdef9db89b3`. The generator entry is
`vexriscv.demo.VexRiscvAxi4WithIntegratedJtag`; its Scala source SHA-256 is
`1fc755f3bbb65d810f2c43186e3a22bf105012b9e8737a2741a8ef5f0bfdacc4`.
The generator's `build.sbt`, `project/build.properties`, empty
`project/plugins.sbt`, repository file, and Vex artifact lock have SHA-256
`b1b4955643853026cedbc39e31d5e79a46d2c5de406a56635a84b633ec997680`,
`b0ed4c2595135af38cd862ddc2e7293714be64ba3ea084990c7136f3d70b14c7`,
`e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855`,
`d8137f1a0e7c48e732b97e42b767d6b8726fa5d327004941b3a7def4f1c04299`,
and `cdc44ec05ee764e92c6f56ad4c37c5a4b64a2b027139b49a027f66fb4836f824`,
respectively. The existing selected `VexRiscv.json` instead invokes the
Wishbone generator; its SHA-256 is
`0b93b78d9e513a3dc690a4b1ab4616cf1e240725966b4d42f13a3f72b9c05ce6`.

The one private generation used SBT 1.6.0 with the pinned repository file and
`runMain vexriscv.demo.VexRiscvAxi4WithIntegratedJtag`. An initial invocation
under the system Java 27 failed during SBT parser initialization, before
project load or RTL generation, with `bad constant pool index: 0`. It took
4.29 s and reached 660,756 KiB process RSS. The targeted retry with installed
JDK 17 passed in 26.18 s at 1,631,660 KiB process RSS. Its generated
`VexRiscvAxi4.v` is 391,254 bytes, SHA-256
`f734d26f3313e1620f4a8bdc71bb1e8232b0cef084656f1b1a5aab1afa601be5`.
The private scratch root occupied 62,896 KiB after observation. The two SBT
logs have SHA-256 `c3c1ea5b40ab5717c90ff17145f2e4e3c7b888e699f0f6955577e1900fccf5a8`
and `679fb27081d67ecd788a97b420c5ca34e35a611c8213cfee75e1b37446a9c9cd`.

The effective generation command, run from the private checkout root, was:

```text
JAVA_HOME=/usr/lib/jvm/java-17-openjdk sbt -Dsbt.repository.config=/home/gabcro/Code/Processor_CI/RV-Bench/config/generators/sbt-maven.repositories -Dsbt.override.build.repos=true 'runMain vexriscv.demo.VexRiscvAxi4WithIntegratedJtag'
```

One `/usr/bin/verilator --json-only` observation of the generated top passed
in 0.12 s at 25,696 KiB process RSS. The tool SHA-256 is
`d74a5f9cbe9665135fcdcfe2415894e26951d98eb5f01621c38955e6845003d9`.
The JSON and metadata SHA-256 values are
`2c159ccb5a7b3c84c5d4b0058c260eea6c26888afffd904db6e98f6b7be8e936`
and `ba661efb16084bb308bc85d9241614b610aa978ac2e72542f76eabfaa1afd192`.
The emitted top has **68 unique ports**: 18 `iBusAxi_`, 39 `dBusAxi_`, four
`jtag_`, and seven other control/clock/reset ports. The iBus and dBus groups
are distinct in the generated source, consistent with the two Scala plugin
origins, but no accepted instruction or data transaction was exercised.
The JSON-only command selected `--top-module VexRiscvAxi4 -Wno-fatal` and
the generated private `VexRiscvAxi4.v`; raw outputs and both generation logs
remain under `/tmp/wrapper-vex-axi-dual-a7RyV3`.

The named AXI4-Lite Dual signature requires exactly 40 ports; the named
simple AXI4 Dual signature requires exactly 44. Neither shares a canonical
port name with this generated 68-port top. In addition, the generated top
exposes 8-bit AR/AW burst lengths, LAST fields and one-bit IDs; the simple
profile is a pinned one-beat, four-bit-ID subset. Port count is the first
structural mismatch in the raw record comparison, followed by the complete
name-set disagreement. Renaming signals alone would not establish compatible bus
behavior.

This variant is therefore **unsupported** by both existing named Dual
profiles. A separate finite full-AXI bridge/profile would need exact pin and
channel semantics plus independent accepted instruction/data request and
response evidence. No simulator, public generator route, production code,
frozen checklist or ledger was changed.
