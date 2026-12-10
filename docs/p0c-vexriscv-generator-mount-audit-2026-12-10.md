# P0-C VexRiscv pinned generator preparation-mount audit — 2026-12-10

Read-only evidence audit at Wrapper HEAD `a52bdfa68bfbfc7902b643e0fee6c167ad225a9b` (clean). It prepares the frozen P0-C source-preservation criterion (original requirements `processorci_wrapper_roadmap.md:132` "Ensure failure does not modify canonical configs, source RTL or known-good wrapper outputs" and `:453` "Wrapper generation doesn't change canonical config/source files") for the one pinned config whose `pre_script` is an external generator: `RV-Bench/config/cores/vexriscv_minimal.json`. It implements no gate, changes no policy, and touches no code, config, test, RV-Bench, Inspector or upstream file. Per the preparation-isolation decision (`/home/gabcro/Code/Processor_CI/coordination/wrapper-p0c-preparation-isolation-decision-2026-12-10.md`) and the [source-preparation immutability audit](p0-source-preparation-immutability-audit-2026-12-10.md), this report enumerates what the pinned generator needs from the OS-isolated preparation environment, what is locally available, and the fail-closed diagnostic when it is not. Nothing was executed here except read-only inspection: no sbt, no generator, no bubblewrap script, no simulator.

## 1. Pinned inputs and hashes (observed)

RV-Bench root `/home/gabcro/Code/Processor_CI/RV-Bench`, Git revision `bc479527debe00bee704f16a86b2ae739114adad`; tree clean except an unrelated dirty `tools/inspector` submodule pointer. All paths below are clean at that revision unless noted.

| Item | Path (relative) | SHA-256 / revision |
| --- | --- | --- |
| Config | `config/cores/vexriscv_minimal.json` | `ad41022cb554b0855e67dcd3a0bef48afba563229eb0e247d352bdae35d49a77` (matches the [baseline record](legacy-wrapper-effective-input-baseline.json)) |
| Generator build | `cores/VexRiscv/build.sbt` | `b1b4955643853026cedbc39e31d5e79a46d2c5de406a56635a84b633ec997680` |
| sbt version pin | `cores/VexRiscv/project/build.properties` | `b0ed4c2595135af38cd862ddc2e7293714be64ba3ea084990c7136f3d70b14c7` (`sbt.version=1.6.0`) |
| sbt plugins | `cores/VexRiscv/project/plugins.sbt` | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` (empty file) |
| Repository config | `config/generators/sbt-maven.repositories` | `d8137f1a0e7c48e732b97e42b767d6b8726fa5d327004941b3a7def4f1c04299` (single `maven-central` entry, `https://repo.maven.apache.org/maven2/`) |
| Generator toolchain pin | `config/generators/sbt.json` | `7e5b5343cf3218e76091248720c66f68ae630b61bc2311c702ed198e25d6069c`; `vexriscv_minimal` entry: sbt 1.6.0, `sbt-maven.repositories`, artifact lock `config/generators/artifacts/vexriscv.json` |
| Artifact lock | `config/generators/artifacts/vexriscv.json` | `cdc44ec05ee764e92c6f56ad4c37c5a4b64a2b027139b49a027f66fb4836f824`; 274 SHA-256-pinned Maven Central artifacts incl. `spinalhdl-{core,lib,idsl-plugin,idsl-payload,sim}_2.12:1.13.0` and `scala-{library,compiler,reflect}:2.12.18` |
| Known-good wrapper | `overlay/VexRiscv/wrappers/VexRiscv.sv` | `1cce102e1351953278c6c8d1e631e098e4901ba53e58f3f97c7279480956f7f9` (exists; must remain unwritable/unmodified under P0-C) |

VexRiscv source checkout `cores/VexRiscv`: Git revision `2130484fe93c04edc0f17a4991108fdef9db89b3` (`git describe` `1.0.1-1121-g2130484f`, merge of PR #468), clean at all paths below. The 16 authored `source_files` (SHA-256):

| Relative path | SHA-256 |
| --- | --- |
| `src/main/scala/vexriscv/VexRiscv.scala` | `46f33ef67ab301f273373077340242af97270b27ee5b29f06fa7a762f9c4fd2b` |
| `src/main/scala/vexriscv/Pipeline.scala` | `adc211106f0288cf8815120d935f786eeeefe596e1da3ceba57241c45567eaeb` |
| `src/main/scala/vexriscv/Services.scala` | `9bc2a71c77958461285990be2187367134db5a2ea33ea8fab39a0585b4c96321` |
| `src/main/scala/vexriscv/Stage.scala` | `0d8210ce9fbcdb3e8f320a9864b1f527701dc99e9306ae4d908bfe4cf2b9ec3d` |
| `src/main/scala/vexriscv/demo/GenSmallest.scala` | `ac2f25ab577bbfc9af74d2ab4d95da292b0cb18f76a8b6dd593d3a31f397dfdb` |
| `src/main/scala/vexriscv/plugin/IBusSimplePlugin.scala` | `d8dfb93b68e3a54b00cbc95590add1297a8b8b6ed4f41cd50649199600a46d1a` |
| `src/main/scala/vexriscv/plugin/DBusSimplePlugin.scala` | `97123cb29cbd7b76524f210e8eaa7b19cafe9f53bd7178b934ebe4ae647245d8` |
| `src/main/scala/vexriscv/plugin/CsrPlugin.scala` | `9f9b31bf0eada3e530ef619fd07a87042eea65ee841707ebee3ef91f5897b7b8` |
| `src/main/scala/vexriscv/plugin/DecoderSimplePlugin.scala` | `09dd76fb7d3b94dcfa76801ccdb9a342f9a833438f977f39579185cdf44e9a0a` |
| `src/main/scala/vexriscv/plugin/RegFilePlugin.scala` | `01eb23f2af97c2c3491ae5897ddf6c1725ff841dd0b8f81c65a5091981f64ccb` |
| `src/main/scala/vexriscv/plugin/IntAluPlugin.scala` | `5562f0b3923b53861d4d29ca15a8e1b29950652f435c322921da67da89e29223` |
| `src/main/scala/vexriscv/plugin/SrcPlugin.scala` | `726492033173bb3e731da7fa6374ae510db2b13c4916e84a224d467586dd0c17` |
| `src/main/scala/vexriscv/plugin/ShiftPlugins.scala` | `6601ea67c8926ed0cb0ec6c83a6a7b8d056475c9e19cf484bc1458f640aba057` |
| `src/main/scala/vexriscv/plugin/HazardSimplePlugin.scala` | `04b8481534413c280100c3f192ef3b6bc532dc8bc98b2b134fec557ca2a598b0` |
| `src/main/scala/vexriscv/plugin/BranchPlugin.scala` | `6f5a7918f9be409aa0a4085325eb5f97b85b62ef4907ea241f082836b3cf1e86` |
| `src/main/scala/vexriscv/plugin/YamlPlugin.scala` | `9cfafe0111c92a6c8f7bf722e604357c2aeeee9061e765889b0beccc51383183` |

Generated-artifact state (observed, provenance not established):

- `cores/VexRiscv/VexRiscv.v` **exists** in the working tree but is untracked and ignored (`.gitignore:34` `/*.v`): 313,709 bytes, mtime 2026-12-03 17:08 -0300, SHA-256 `465818cbe2ff15dce9fc73f1508b9513eb5eefdaa8700ed75757ca7001167b8f`.
- The [baseline](legacy-wrapper-effective-input-baseline.md) recorded this config as `missing_source_files: ["VexRiscv.v"]`, `capture_result_status: "unavailable_source_or_wrapper"` at the same source revision; the file appeared afterwards. There is no `target/`, `project/target/` or `project/project/` state and no `cpu0.yaml` alongside it, so this checkout cannot show how it was produced. It must not be treated as generator evidence.
- `cpu0.yaml` is absent from the checkout although `GenSmallest.scala` configures `new YamlPlugin("cpu0.yaml")`.

## 2. The authored `pre_script` (verbatim) and expansion (observed)

From `vexriscv_minimal.json`:

```
sbt -Dsbt.repository.config="${RVBENCH_SBT_REPOSITORIES:-$RVBENCH_ROOT/config/generators/sbt-maven.repositories}" -Dsbt.override.build.repos=true "runMain vexriscv.demo.GenSmallest"
```

- Relative paths involved: the repository config is `$RVBENCH_ROOT/config/generators/sbt-maven.repositories` (RV-Bench-root-relative); `runMain vexriscv.demo.GenSmallest` names a Scala main class, not a path; the selected output `VexRiscv.v` is repository-root-relative (`files`/`sim_files` entry, `prefer_sim_files: true`).
- `RVBENCH_ROOT` and `RVBENCH_SBT_REPOSITORIES` are **unset in the audited shell** (observed). The Wrapper copies `os.environ` into the isolated run (`core/preparation_isolation.py:71-72`) and contains no reference to either variable anywhere in this repository (observed via scoped search). If invoked with them unset, the `-Dsbt.repository.config` value expands to the literal `/config/generators/sbt-maven.repositories`, which does not exist; with `-Dsbt.override.build.repos=true` the resolution repositories are then taken only from that broken/absent config (inferred from sbt semantics; not executed here).
- `build_tool: sbt`, `scala_version: "2.12.x"`, notes recommend Java 17 (authored config fields).

## 3. Generator input/output locations and execution cwd

- Execution cwd: `run_isolated_script` runs the command with `--chdir <source_root>` (`core/preparation_isolation.py:70`), where `source_root` is the disposable copy of the VexRiscv checkout created under `/var/tmp/wrapper-source-*` by `build_wrapper` (`main.py:289-294`). sbt's base directory is that cwd; `build.sbt` sets `fork := true`, so the forked `runMain` JVM also runs there (inferred from sbt semantics).
- Inputs: `build.sbt`, `project/build.properties`, empty `project/plugins.sbt`, the 16 Scala files above, and the repository config via `$RVBENCH_ROOT` (outside the source root; read-only host view).
- Outputs written by the generator (inferred from `GenSmallest.scala`/SpinalHDL semantics, consistent with the config note "Generates `VexRiscv.v` at the repo root"): `VexRiscv.v` at the source-root/cwd (overwrites the copied ignored artifact inside the disposable root only), `cpu0.yaml` from `YamlPlugin` at cwd, and sbt build state under `target/`, `project/target/`, `project/project/` (all git-ignored by the checkout's `.gitignore`).
- The Wrapper then resolves `files: ["VexRiscv.v"]` against the same disposable source root (`main.py:359-361`; relative entries are joined with `processor_path` at `main.py:474`), so generation and consumption are already confined to the disposable root by construction.

## 4. What the existing bubblewrap path permits and blocks (observed from `core/preparation_isolation.py:55-86`)

The current command is `bwrap --ro-bind / / --dev /dev --proc /proc --tmpfs /tmp --unshare-all --die-with-parent --bind <source_root> <source_root> [--bind <candidate_output> <candidate_output>] --chdir <source_root> -- /bin/bash -c <script>`, after a same-mount probe of `/bin/bash -c true`.

Permitted:

- Read access to the entire host root read-only — including `/usr/bin/sbt`, `/usr/share/sbt/bin/sbt-launch.jar`, `/usr/lib/jvm/*`, `/bin/bash`, and the host user caches `~/.sbt`, `~/.ivy2`, `~/.cache/coursier` (visible but read-only).
- Writes only inside the disposable source root and the candidate-output staging directory; `/tmp` is a private tmpfs (`HOME=/tmp`, `TMPDIR=/tmp`, `XDG_CACHE_HOME=/tmp/.cache` are forced).
- A full environment copy from the caller except those three overrides.

Blocked (by construction):

- Any write to canonical config, canonical source checkout, or the known-good wrapper (they are under the read-only `/` bind); any absolute host write outside the two writable binds fails at the kernel level.
- Network access: `--unshare-all` unshares every supported namespace by default, network included (`bwrap --help`: `--share-net` exists only to "retain the network namespace" as an explicit exception; the Wrapper does not pass it). The generator therefore cannot download anything inside the sandbox.
- `bwrap` absence or probe failure raises `Unsupported preparation: …` before the script runs (`core/preparation_isolation.py:57-59,73-81`) — the fail-closed entry point already exists.

## 5. Minimal mounts and writable disposable paths this generator needs under the accepted policy (inferred)

Facts from Sections 1-4 plus sbt/SpinalHDL semantics imply the following; none is granted here, and none may be an arbitrary external host-writable mount:

- Read-only tool/runtime mounts (already covered by `--ro-bind / /` on this host): `/usr/bin/sbt` + `/usr/share/sbt/bin/sbt-launch.jar`; a JDK — default is OpenJDK 27.0.1.1 while the config note recommends Java 17 and `/usr/lib/jvm/java-17-openjdk` (17.0.21.1) is installed; `/bin/bash`.
- Read-only runtime-data mount candidates: the cached sbt 1.6.0 launcher distribution at `~/.sbt/boot/scala-2.12.15/org.scala-sbt/sbt/1.6.0/` and any pre-seeded dependency cache. Note the forced `HOME=/tmp` means the script does **not** look at the host caches as-is; making them usable requires either an explicit read-only seed plus writable working copies, or sbt/coursier location overrides — a policy/implementation choice this audit does not make.
- Writable disposable paths (all under existing or new tmpfs/disposable roots, never canonical locations): sbt home state (launcher writes `sbt.boot.lock`/`update.log` into its boot directory — a read-only boot dir is insufficient, inferred), a writable coursier/ivy cache location if dependencies must be materialized, `target/` trees and generated `VexRiscv.v`/`cpu0.yaml` inside the source root (already writable), the candidate-output staging dir (already bound), `/tmp` scratch (already present).
- The neutral core-config/v1 1.1.0 contract is untouched by any of the above; the `pre_script` string and config schema stay exactly as authored.

## 6. Local availability of tools and caches (observed)

| Component | State |
| --- | --- |
| bubblewrap | `/usr/bin/bwrap`, version 0.13.1 installed. Whether unprivileged user namespaces actually work here was **not verified** (running bwrap is out of scope); the in-code probe is the fail-closed check. |
| sbt launcher | `/usr/bin/sbt` → `/usr/share/sbt/bin/sbt` (launcher script declares `builtin_sbt_version=2.1.1`); `/usr/share/sbt/bin/sbt-launch.jar` present. |
| sbt 1.6.0 distribution | Cached locally at `~/.sbt/boot/scala-2.12.15/org.scala-sbt/sbt/1.6.0/` (launcher jars present). |
| Java | Default OpenJDK 27.0.1.1 (`/usr/lib/jvm/default` → `java-27-openjdk`); also 11, 17 (17.0.21.1), 21 installed. Compatibility of sbt 1.6.0/Scala 2.12.18 with JDK 27 is unverified and not claimed. |
| Coursier cache | `~/.cache/coursier/v1/https/repo1.maven.org/...` contains only mill build-tool metadata; **0 jars**. No `spinalhdl` artifacts at all. Cache is keyed per repository host; the pinned repositories file uses `repo.maven.apache.org` while the cache host directory is `repo1.maven.org` (observed layout difference). |
| Ivy2 cache | `~/.ivy2/cache` holds only old Scala (≤ 2.12.4) and old sbt artifacts plus `com.github.spinalhdl` `_2.11` (legacy) — nothing matching the build. |
| Required dependency closure | `scala-{library,compiler,reflect}:2.12.18`, `spinalhdl-{core,lib,idsl-plugin,idsl-payload,sim}_2.12:1.13.0`, `scalatest:3.2.17`, `snakeyaml:1.8` and transitives (274 locked artifacts): **not available locally in any cache**. Offline generation from this host is therefore impossible today; fetching is out of scope and was not done. |
| `RVBENCH_ROOT` / `RVBENCH_SBT_REPOSITORIES` | Unset in the audited shell; no Wrapper code sets them. |

## 7. Fail-closed diagnostic and next focused test

Fail-closed diagnostic (what must happen, per the decision doc, before any sbt execution): for `vexriscv_minimal`, the required preparation mounts — a usable, pinned dependency cache satisfying `config/generators/artifacts/vexriscv.json` plus a writable sbt-home/coursier working location and a working bwrap backend — are not all locally available (Section 6). The Wrapper must therefore report `Unsupported preparation: …` (the existing error family in `core/preparation_isolation.py:57-86`, extended to cover missing required mounts/cache) **before** running the script, rather than letting sbt fail mid-generation with a network/cache error. A secondary precondition: the caller must export `RVBENCH_ROOT` (or `RVBENCH_SBT_REPOSITORIES`) pointing at the RV-Bench root; otherwise the authored repository-config path is invalid and preparation is unsupported regardless of caches.

Next focused test (proposal only, not run here): one public-`build_wrapper` regression using a fixture config with this exact `pre_script` shape (or the real pinned config against a copy) asserting, in order: (1) with the pinned dependency cache absent/unmounted, the call raises the unsupported-preparation diagnostic and no `sbt` process is spawned; (2) canonical config, selected source and known-good wrapper SHA-256s are unchanged after the failed attempt; (3) no candidate is promoted to the output path. A complementary probe test can assert the bwrap backend behavior (probe pass with `/bin/bash -c true`, and that a write outside the disposable binds fails) without executing the generator. Both stay inside the existing test style and add no new gate.

## 8. Limits — what this audit does not establish

This is a read-only mount/source audit. It does **not** prove: that the generator succeeds under any isolation profile; that its output is deterministic or byte-identical across runs; that source trees are immutable *under execution* (the read-only `/` bind and disposable-root binds are code-level facts here, not an executed demonstration); that the pre-existing ignored `VexRiscv.v` was produced by this command (provenance unknown); or P0-C closure, same-pin repeatability, or any parity claim. All runtime-behavior statements in Sections 3, 5 and 7 are inferred from code and tool semantics, not observed executions. No hash in this report was verified by re-running the generator, and no file outside this document was modified.
