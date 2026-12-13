"""Exact, default-off NEORV32 CPU record binding profile.

The values here are accepted only when a caller authors every value and the
separate bridge policy. They are never filled into the historical config.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path


MARKER = "neorv32_record_binding_opt_in"
POLICY = "captured_single_request_zero_error_v1"
BASE_CONFIG_SHA256 = "2ac2a9dc6fdc989a7ae974261e5a7aafd097fd5e3055afdf5b2318454a43d9c6"
CPU_SHA256 = "2a87a5b55fad502828ba0d20e27629890c9814681223922d9ff1f04b1f3f8ee0"
HEADER_SHA256 = "c5415221e0cd2281ae923fb55f9e1f5e3eab7b5138c413cba330cb0cccd6b64d"
PACKAGE_SHA256 = "16440c28c8d9f2757416d5d6ac78b60b752241a551c90a64cb9fa8629b310b8c"

# Exact ordered source inventory from the pinned NEORV32 checkout. The path is
# relative to the configured source root, not to a repository-wide catalog.
SOURCES = tuple(tuple(line.split()) for line in """
rtl/core/neorv32_package.vhd 16440c28c8d9f2757416d5d6ac78b60b752241a551c90a64cb9fa8629b310b8c
rtl/core/neorv32_prim.vhd fa0ef9e858b9d5a425a697f9f828ba094b1633076d704a3e484e407495b5cd10
rtl/core/neorv32_cpu_decompressor.vhd cd644853bda68a589f1ae22400bc7385800fb0252be15fa5117bc5d2eb4dfdca
rtl/core/neorv32_cpu_frontend.vhd 3756b69899f0f0c78a8dbbcc9b7d207b83f5cbdf7991874af043423e09ae6af1
rtl/core/neorv32_cpu_control.vhd 69c17fe9df38ca7a3734634ee751cca9845dab769cc0d214eb5addfc21e88b03
rtl/core/neorv32_cpu_hwtrig.vhd 8c06b9caadfe0049d884fdfb425c8523dfd67e2babd19de534bdd22e337f7ada
rtl/core/neorv32_cpu_counters.vhd 007be17435f40e1e881e4e0e6400c1e08fb825e37eb10e9e6c2358a0c8b760e8
rtl/core/neorv32_cpu_regfile.vhd 8436d9fad7e823b5d9f187fb18fd65dbfd5361fb9d426c019b179053764fdce0
rtl/core/neorv32_cpu_alu_shifter.vhd b803e98c6a30276d8c970ed95cecaf635152cc635159d540a4d47323395a8b2b
rtl/core/neorv32_cpu_alu_muldiv.vhd b87d6d2c3a6fb2c42d90e24dcd8596d582936fcda2b10a60a08c5cca2c70fc43
rtl/core/neorv32_cpu_alu_bitmanip.vhd 5378d28b3ab915e66ab9f79cb326e559c04b2687bfd6747cbb4d241b96a04e7f
rtl/core/neorv32_cpu_alu_fpu.vhd 52d7043ece993e6d9154d617ef96e54636046fffcfcb18f6d4c0499bc6a6f940
rtl/core/neorv32_cpu_alu_cfu.vhd 5a9bcfdf942defd8736a2069f0ca652d15bce490a248938bd930b2d3fc13ed48
rtl/core/neorv32_cpu_alu_cond.vhd 29a58618a672a557c6eb5e6778400b19cc443cab5d78f7c4cba006c3ccc044b7
rtl/core/neorv32_cpu_alu_crypto.vhd 7e3e8d1044b1e33d5d5589183fa1b77075f8a722365e5e8627b6691be828b6e8
rtl/core/neorv32_cpu_alu.vhd 827b59cec1abb6ec86e4bebc8b144b4e32cca5a55af58d01e641f538e7e50c09
rtl/core/neorv32_cpu_lsu.vhd 1c793d3dfe170c4a9ad87e1d1abbce4b0aca8ba398eac73d2fc281aeb7014959
rtl/core/neorv32_cpu_pmp.vhd 4ae08a16d576040953d581547dc4f880eab08c98ad5d8db10e4676da4ad42e8c
rtl/core/neorv32_cpu_trace.vhd d0fe98f6fc36eb96efca12983707b997590c904a8c3eb20e14cb3c28e02f6567
rtl/core/neorv32_cpu.vhd 2a87a5b55fad502828ba0d20e27629890c9814681223922d9ff1f04b1f3f8ee0
""".splitlines() if line.strip())

_GENERIC_VALUES = """
HART_ID 0
VENDOR_ID (others => '0')
BOOT_ADDR (others => '0')
DEBUG_PARK_ADDR (others => '0')
DEBUG_EXC_ADDR (others => '0')
RISCV_ISA_C true
RISCV_ISA_E false
RISCV_ISA_M true
RISCV_ISA_U true
RISCV_ISA_Zaamo true
RISCV_ISA_Zalrsc true
RISCV_ISA_Zba true
RISCV_ISA_Zbb true
RISCV_ISA_Zbkb false
RISCV_ISA_Zbkc false
RISCV_ISA_Zbkx false
RISCV_ISA_Zbs true
RISCV_ISA_Zcb false
RISCV_ISA_Zfinx false
RISCV_ISA_Zibi false
RISCV_ISA_Zicntr true
RISCV_ISA_Zicond true
RISCV_ISA_Zihpm true
RISCV_ISA_Zimop false
RISCV_ISA_Zknd false
RISCV_ISA_Zkne false
RISCV_ISA_Zknh false
RISCV_ISA_Zksed false
RISCV_ISA_Zksh false
RISCV_ISA_Zmmul false
RISCV_ISA_Sdext false
RISCV_ISA_Sdtrig false
RISCV_ISA_Smcntrpmf false
RISCV_ISA_Smpmp false
RISCV_ISA_Xcfu false
CPU_TRACE_EN false
CPU_CONSTT_BR_EN false
CPU_FAST_MUL_EN true
CPU_FAST_SHIFT_EN true
CPU_RF_ARCH_SEL 0
PMP_NUM_REGIONS 0
PMP_MIN_GRANULARITY 4
PMP_TOR_MODE_EN false
PMP_NAP_MODE_EN false
HPM_NUM_CNTS 0
HPM_CNT_WIDTH 32
NUM_HW_TRIGGERS 0
"""


def _typed_generic_values() -> dict[str, object]:
    values: dict[str, object] = {}
    for line in _GENERIC_VALUES.splitlines():
        if not line.strip():
            continue
        name, literal = line.split(maxsplit=1)
        if literal in ("true", "false"):
            value: object = literal == "true"
        elif literal.isdecimal():
            value = int(literal)
        else:
            value = literal
        values[name] = value
    return values


GENERIC_VALUES = _typed_generic_values()
CONNECTIONS = {
    "clk_i": "clk_core", "rstn_i": "not rst_core",
    "trace_o": "open", "sleep_o": "open",
    "msi_i": "'0'", "mei_i": "'0'", "mti_i": "'0'",
    "firq_i": "(others => '0')", "dbi_i": "'0'",
    "ibus_req_o": "ibus_req", "ibus_rsp_i": "ibus_rsp",
    "dbus_req_o": "dbus_req", "dbus_rsp_i": "dbus_rsp",
}


def _sha256(path: Path) -> str:
    if not path.is_file() or path.is_symlink():
        raise ValueError(f"NEORV32 pinned source missing or nonregular: {path}")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def preflight(config: dict, processor: str, source_root: Path,
              *, is_vhdl: bool, generated_route: bool) -> bool:
    """Require an entirely authored, exact true-only profile; fill nothing."""
    if MARKER in config:
        raise ValueError(f"{MARKER} must be inside the selected interface")
    interface = config.get("interface")
    other = config.get("interface_sv")
    if isinstance(other, dict) and MARKER in other:
        raise ValueError(f"{MARKER} in unselected interface_sv is ambiguous")
    if not isinstance(interface, dict) or MARKER not in interface:
        if "neorv32_bridge_policy" in config:
            raise ValueError("NEORV32 bridge policy requires explicit true selection")
        return False
    value = interface[MARKER]
    if type(value) is not bool:
        raise ValueError(f"{MARKER} must be a JSON Boolean")
    if not value:
        if "neorv32_bridge_policy" in config:
            raise ValueError("NEORV32 bridge policy requires explicit true selection")
        return False
    if not is_vhdl or not generated_route or processor != "neorv32":
        raise ValueError("NEORV32 record binding requires generated VHDL neorv32")
    base = dict(config)
    base_interface = dict(interface)
    del base_interface[MARKER]
    base["interface"] = base_interface
    for key in ("generic_map", "connections", "neorv32_bridge_policy"):
        base.pop(key, None)
    digest = hashlib.sha256(json.dumps(
        base, sort_keys=True, separators=(",", ":")
    ).encode()).hexdigest()
    if digest != BASE_CONFIG_SHA256:
        raise ValueError("NEORV32 record binding requires the pinned base config shape")
    if config.get("neorv32_bridge_policy") != POLICY:
        raise ValueError("NEORV32 record binding requires explicit bridge policy")
    selected = config.get("generic_map")
    if (not isinstance(selected, dict) or selected.keys() != GENERIC_VALUES.keys() or
            any(type(selected[name]) is not type(value) or selected[name] != value
                for name, value in GENERIC_VALUES.items())):
        raise ValueError("NEORV32 record binding requires all 47 exact typed generic actuals")
    if config.get("connections") != CONNECTIONS:
        raise ValueError("NEORV32 record binding requires 13 exact one-to-one port roles")
    if tuple(config.get("files", ())) != tuple(path for path, _ in SOURCES):
        raise ValueError("NEORV32 record binding requires pinned ordered source inventory")
    for relative, digest in SOURCES:
        if _sha256(source_root / relative) != digest:
            raise ValueError(f"NEORV32 record binding source pin changed: {relative}")
    # Import only after this module has loaded: saved-record admission imports
    # SOURCES from here. Neither helper calls preflight while replaying evidence.
    from core.neorv32_saved_record_admission import admit_saved_neorv32_records
    from core.observed_protocol import detect_admitted_neorv32_protocol

    roles = {name: CONNECTIONS[name] for name in (
        "ibus_req_o", "ibus_rsp_i", "dbus_req_o", "dbus_rsp_i",
    )}
    admission = admit_saved_neorv32_records(
        source_root, roles,
        selected_memory_interface=interface.get("memory_interface"),
        legacy_two_memory=config.get("two_memory"),
    )
    if admission.status != "admitted":
        raise ValueError(f"NEORV32 native record admission failed: {admission.reason}")
    detection = detect_admitted_neorv32_protocol(admission, source_root)
    if (detection.status, detection.protocol, detection.profile) != (
            "identified", "native/custom", "neorv32-native-record-dual"):
        raise ValueError(f"NEORV32 native record protocol is unsupported: {detection.reason}")
    return True


def validate_renderer_selection(code: str, mapping: dict, generic_overrides: dict,
                                second_memory: bool, use_adapter: bool,
                                source_library: str | None) -> None:
    if (hashlib.sha256(code.encode()).hexdigest() not in (CPU_SHA256, HEADER_SHA256) or
            source_library != "neorv32" or not second_memory or use_adapter):
        raise ValueError("NEORV32 record renderer requires pinned CPU and Custom Dual")
    if mapping != CONNECTIONS:
        raise ValueError("NEORV32 record renderer requires exact distinct port roles")
    if (not isinstance(generic_overrides, dict) or
            generic_overrides.keys() != GENERIC_VALUES.keys() or
            any(type(generic_overrides[name]) is not type(value) or
                generic_overrides[name] != value
                for name, value in GENERIC_VALUES.items())):
        raise ValueError("NEORV32 record renderer requires exact 47 typed generic actuals")


def render_record_bridge() -> tuple[str, str]:
    """Emit two isolated single-outstanding request/response channels.

    The explicit policy captures a one-cycle CPU request pulse, holds the
    scalar request until external ACK, then returns one registered CPU ACK.
    Error is fixed low because the legacy external port has no error input.
    Metadata is deliberately ignored; atomic, burst, lock and fence traffic
    is rejected instead of being silently converted to ordinary accesses.
    """
    declarations = [
        "  signal ibus_req, dbus_req : bus_req_t;",
        "  signal ibus_rsp, dbus_rsp : bus_rsp_t;",
    ]
    assignments = []
    for role, prefix in (("ibus", "core"), ("dbus", "data_mem")):
        declarations.extend((
            f"  signal {role}_pending : std_logic := '0';",
            f"  signal {role}_addr_q, {role}_data_q : std_logic_vector(31 downto 0) := (others => '0');",
            f"  signal {role}_sel_q : std_logic_vector(3 downto 0) := (others => '0');",
            f"  signal {role}_we_q : std_logic := '0';",
            f"  signal {role}_rsp_ack : std_ulogic := '0';",
            f"  signal {role}_rsp_data : std_ulogic_vector(31 downto 0) := (others => '0');",
        ))
        assignments.append(f"""
  -- Explicit {role} policy: one outstanding scalar request, zero error.
  {prefix}_cyc <= {role}_pending;
  {prefix}_stb <= {role}_pending;
  {prefix}_addr <= {role}_addr_q;
  {prefix}_data_out <= {role}_data_q;
  {prefix}_sel <= {role}_sel_q;
  {prefix}_we <= {role}_we_q;
  {role}_rsp <= (ack => {role}_rsp_ack, err => '0', data => {role}_rsp_data);

  p_{role}_bridge : process (clk_core)
  begin
    if rising_edge(clk_core) then
      if rst_core = '1' then
        {role}_pending <= '0';
        {role}_rsp_ack <= '0';
        {role}_rsp_data <= (others => '0');
        {role}_addr_q <= (others => '0');
        {role}_data_q <= (others => '0');
        {role}_sel_q <= (others => '0');
        {role}_we_q <= '0';
      else
        {role}_rsp_ack <= '0';
        assert {role}_req.fence = '0'
          report "NEORV32 {role} fence event is unsupported" severity failure;
        if {role}_pending = '0' then
          if {role}_req.stb = '1' then
            if {role}_req.amo = '1' or {role}_req.burst = '1' or
               {role}_req.lock = '1' then
              assert false report "NEORV32 {role} atomic/burst/lock request is unsupported"
                severity failure;
            else
              {role}_addr_q <= std_logic_vector({role}_req.addr);
              {role}_data_q <= std_logic_vector({role}_req.data);
              {role}_sel_q <= std_logic_vector({role}_req.ben);
              {role}_we_q <= {role}_req.rw;
              {role}_pending <= '1';
            end if;
          end if;
        else
          assert {role}_req.stb = '0'
            report "NEORV32 {role} overlapping request is unsupported" severity failure;
          if {prefix}_ack = '1' then
            {role}_rsp_data <= std_ulogic_vector({prefix}_data_in);
            {role}_rsp_ack <= '1';
            {role}_pending <= '0';
          end if;
        end if;
      end if;
    end if;
  end process;
""")
    return "\n".join(declarations), "\n".join(assignments)
