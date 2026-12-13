"""Private ACT terminal-store retirement drain for the pinned fixed2 control."""

import hashlib


TOP_SHA256 = {
    'fixed1': 'd3758f528b8923a3d7171f21f1059589c9adfab0df7da093921e64f92093f17e',
    'fixed2': 'cd0a3fc8644bdeda1ffd0f044bbe381b97cc8bd0119767cb314237841291bde0',
    'fixed5': 'dd6d2128e7a2ce6f8f3ca04b15ee3df23b80fbd535f0367eaa9c01336b6d9be6',
    'seeded': '03d9e9fd7c56fa83895e08488547092498d3223a9ee2e0ef4ea07365d28912c0',
    'seeded_alt': '88c96f9e6e7c4c01f2a798c9d7b9f39564ab54a065cd39886887089ff137b675',
}
CPP_SHA256 = '05121b6fa05a1f4d67f8e885019db4885db96c06675a01f77689d830a3c3c830'
TOHOST = 107424


def sha(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def terminal_top(top: str, profile: str = 'fixed2') -> str:
    if profile not in TOP_SHA256 or sha(top) != TOP_SHA256[profile]:
        raise ValueError('pinned fixed2 observed top changed')
    old_port = 'output logic [31:0] wb_instr_mon, output logic [31:0] tohost_word_mon'
    if top.count(old_port) != 1 or top.count('\nendmodule') != 1:
        raise ValueError('pinned RVFI top boundary changed')
    top = top.replace(old_port, old_port + ', output logic tohost_retired_mon', 1)
    monitor = f'''
  always_comb begin
    tohost_retired_mon = 1'b0;
    for (int slot = 0; slot < cv32e40s_rvfi_pkg::NMEM; slot++)
      if (rvfi_valid_mon && rvfi_mem_wmask_local[slot*4 +: 4] != 0 &&
          rvfi_mem_addr_local[slot*32 +: 32] == 32'd{TOHOST} &&
          rvfi_mem_wdata_local[slot*32 +: 32] == 32'd1)
        tohost_retired_mon = 1'b1;
  end
'''
    return top.replace('\nendmodule', monitor + '\nendmodule', 1)


def terminal_cpp(cpp: str) -> str:
    if sha(cpp) != CPP_SHA256:
        raise ValueError('pinned fixed2 monitor C++ changed')
    request = f'if (top.clk && top.rst_n && top.cyc && top.stb && top.we && top.addr == {TOHOST} && tohost_cycle < 0)'
    accepted = f'if (top.clk && top.rst_n && top.cyc && top.stb && top.we && top.data_ack_mon && top.addr == {TOHOST} && tohost_cycle < 0)'
    if cpp.count(request) != 1:
        raise ValueError('tohost request marker changed')
    cpp = cpp.replace(request, accepted, 1)
    old_end = '''    if (tohost_cycle >= 0 && cycle >= tohost_cycle + 8) {
      top.final_dump = 1; top.eval();
      return 0;
    }'''
    new_end = '''    if (tohost_cycle >= 0 && top.tohost_retired_mon && tohost_retired_cycle < 0)
      tohost_retired_cycle = cycle;
    if (tohost_retired_cycle >= 0 && cycle > tohost_retired_cycle) {
      std::printf("TOHOST_RVFI_DRAIN:%d\\n", cycle);
      top.final_dump = 1; top.eval();
      return 0;
    }
    if (tohost_cycle >= 0 && cycle >= tohost_cycle + 64) {
      std::printf("TOHOST_RVFI_DRAIN_TIMEOUT:%d\\n", cycle);
      top.final_dump = 1; top.eval();
      return 0;
    }'''
    if cpp.count(old_end) != 1:
        raise ValueError('tohost drain marker changed')
    loop = '  for (int cycle = 0;'
    if cpp.count(loop) != 1:
        raise ValueError('pinned monitor loop changed')
    cpp = cpp.replace(loop, '  int tohost_retired_cycle = -1;\n' + loop, 1)
    return cpp.replace(old_end, new_end, 1)
