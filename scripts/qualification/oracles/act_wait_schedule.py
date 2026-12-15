"""Private per-port delayed ACK scheduler for the pinned ACT RAM map.

Only the disposable validation top is transformed. The accepted zero-delay
top, package images and production wrapper are never edited by this module.
"""

from __future__ import annotations

import hashlib

from scripts.qualification.support.act_memory_map import MAPPED_MEMORY, MAPPED_TOP_SHA256


WAIT_PROFILES = {'fixed1': 1, 'fixed2': 2, 'fixed5': 5,
                 'seeded': -1, 'seeded_alt': -1}
WAIT_SEEDS = {
    'seeded': (0x6D2B79F5, 0x9E3779B9),
    'seeded_alt': (0x31415926, 0x27182818),
}

DELAY_MEMORY = r'''
  logic [31:0] shared_words [0:131071];
  initial $readmemh("processor_ci_connector/internal/memory.hex", shared_words);
  logic [7:0] printer_text [0:1023];
  logic [31:0] printer_count = 0;
  localparam integer ACT_WAIT = @WAIT@;
  logic core_seen = 0, core_served = 0;
  logic data_seen = 0, data_served = 0;
  logic [3:0] core_wait = 0, data_wait = 0;
  logic [31:0] core_addr_hold = 0, data_addr_hold = 0;
  logic [31:0] core_wdata_hold = 0, data_wdata_hold = 0;
  logic core_we_hold = 0, data_we_hold = 0;
  logic [3:0] core_sel_hold = 0, data_sel_hold = 0;
  logic [31:0] core_rng = 32'h6d2b79f5;
  logic [31:0] data_rng = 32'h9e3779b9;
  integer wait_tick = 0;
  function automatic [31:0] act_next_rng(input logic [31:0] value);
    logic [31:0] step;
    step = value ^ (value << 13);
    step = step ^ (step >> 17);
    return step ^ (step << 5);
  endfunction
  wire core_request = core_cyc && core_stb;
  wire data_request = data_mem_cyc && data_mem_stb;
  wire core_ram = core_addr < 32'd524288;
  wire data_ram = data_mem_addr < 32'd524288;
  wire printer_write = data_request && data_mem_we && data_mem_addr == 32'h10000000;
  wire core_same = core_addr == core_addr_hold && core_we == core_we_hold &&
      core_sel == core_sel_hold && (!core_we || core_data_out == core_wdata_hold);
  wire data_same = data_mem_addr == data_addr_hold && data_mem_we == data_we_hold &&
      data_mem_sel == data_sel_hold && (!data_mem_we || data_mem_data_out == data_wdata_hold);
  assign core_ack = core_request && core_seen && !core_served &&
      core_wait == 0 && core_same && core_ram;
  assign core_data_in = (core_ack && !core_we) ? shared_words[core_addr[18:2]] : 32'b0;
  assign data_mem_ack = data_request && data_seen && !data_served &&
      data_wait == 0 && data_same && (data_ram || printer_write);
  assign data_mem_data_in = (data_mem_ack && data_ram && !data_mem_we) ?
      shared_words[data_mem_addr[18:2]] : 32'b0;
  always_ff @(posedge clk) begin
    wait_tick <= wait_tick + 1;
    if (rst_n) begin
      $display("WAIT_SAMPLE:%0d,C,%0d,%0d,%08x,%0d,%01x,%08x",
        wait_tick, core_request, core_ack, core_addr, core_we, core_sel, core_data_out);
      $display("WAIT_SAMPLE:%0d,D,%0d,%0d,%08x,%0d,%01x,%08x",
        wait_tick, data_request, data_mem_ack, data_mem_addr, data_mem_we,
        data_mem_sel, data_mem_data_out);
    end
    if (!rst_n) begin
      printer_count <= 0;
      core_seen <= 0;
      core_served <= 0;
      data_seen <= 0;
      data_served <= 0;
      core_wait <= 0;
      data_wait <= 0;
      core_rng <= 32'h6d2b79f5;
      data_rng <= 32'h9e3779b9;
    end else begin
      if (!core_request) begin
        core_seen <= 0;
        core_served <= 0;
      end else if (!core_seen || core_served) begin
        core_seen <= 1;
        core_served <= 0;
        core_addr_hold <= core_addr;
        core_we_hold <= core_we;
        core_sel_hold <= core_sel;
        core_wdata_hold <= core_data_out;
        core_wait <= ACT_WAIT < 0 ? act_next_rng(core_rng) % 11 : ACT_WAIT;
        core_rng <= act_next_rng(core_rng);
      end else if (!core_served && !core_same) begin
        $fatal(1, "ACT_CORE_REQUEST_CHANGED_BEFORE_ACK:%08x", core_addr);
      end else if (!core_served && core_wait != 0) begin
        core_wait <= core_wait - 1'b1;
      end else if (core_ack) begin
        core_served <= 1;
      end
      if (!data_request) begin
        data_seen <= 0;
        data_served <= 0;
      end else if (!data_seen || data_served) begin
        data_seen <= 1;
        data_served <= 0;
        data_addr_hold <= data_mem_addr;
        data_we_hold <= data_mem_we;
        data_sel_hold <= data_mem_sel;
        data_wdata_hold <= data_mem_data_out;
        data_wait <= ACT_WAIT < 0 ? act_next_rng(data_rng) % 11 : ACT_WAIT;
        data_rng <= act_next_rng(data_rng);
      end else if (!data_served && !data_same) begin
        $fatal(1, "ACT_DATA_REQUEST_CHANGED_BEFORE_ACK:%08x", data_mem_addr);
      end else if (!data_served && data_wait != 0) begin
        data_wait <= data_wait - 1'b1;
      end else if (data_mem_ack) begin
        data_served <= 1;
      end
      if (core_request && !core_ram)
        $fatal(1, "ACT_CORE_ADDRESS_OUTSIDE_RAM:%08x", core_addr);
      if (data_request && !(data_ram || printer_write))
        $fatal(1, "ACT_DATA_ADDRESS_OUTSIDE_MAP:%08x", data_mem_addr);
      if (core_ack && core_we)
        $fatal(1, "ACT_CORE_WRITE_UNSUPPORTED:%08x", core_addr);
      if (data_mem_ack && printer_write) begin
        printer_text[printer_count[9:0]] <= data_mem_data_out[7:0];
        printer_count <= printer_count + 1'b1;
        $display("PRINTER_BYTE:%0d,%02x", printer_count, data_mem_data_out[7:0]);
      end
      if (data_mem_ack && data_ram && data_mem_we)
        for (int lane = 0; lane < 4; lane++)
          if (data_mem_sel[lane])
            shared_words[data_mem_addr[18:2]][8*lane +: 8] <= data_mem_data_out[8*lane +: 8];
    end
  end
  always @(posedge final_dump)
    $display("PRINTER_COUNT:%0d", printer_count);
'''


def delayed_top(mapped_top: str, profile: str) -> str:
    if profile not in WAIT_PROFILES:
        raise ValueError(f'unsupported private ACT wait profile: {profile}')
    if hashlib.sha256(mapped_top.encode()).hexdigest() != MAPPED_TOP_SHA256:
        raise ValueError('pinned ACT mapped top changed')
    if mapped_top.count(MAPPED_MEMORY) != 1:
        raise ValueError('expected one mapped shared RAM block')
    replacement = DELAY_MEMORY.replace('@WAIT@', str(WAIT_PROFILES[profile]))
    if profile == 'seeded_alt':
        replacement = replacement.replace("32'h6d2b79f5", "32'h31415926")
        replacement = replacement.replace("32'h9e3779b9", "32'h27182818")
    return mapped_top.replace(MAPPED_MEMORY, replacement, 1)


def parse_wait_samples(stdout: str) -> list[dict]:
    samples = []
    for line in stdout.splitlines():
        if not line.startswith('WAIT_SAMPLE:'):
            continue
        tick, port, request, ack, address, write, mask, data = line[12:].split(',')
        sample = {'tick': int(tick), 'port': port, 'request': int(request),
                  'ack': int(ack), 'address': int(address, 16), 'write': int(write),
                  'mask': int(mask, 16), 'data': int(data, 16)}
        if port not in ('C', 'D') or any(sample[key] not in (0, 1)
                                        for key in ('request', 'ack', 'write')):
            raise ValueError('invalid ACT wait sample')
        samples.append(sample)
    return samples


def verify_wait_samples(samples: list[dict], profile: str) -> dict:
    """Replay the declared request/ACK schedule from every sampled clock edge."""
    if profile not in WAIT_PROFILES:
        raise ValueError('unknown ACT wait profile')
    core_seed, data_seed = WAIT_SEEDS.get(profile, WAIT_SEEDS['seeded'])
    states = {p: {'seen': False, 'served': False, 'remaining': 0, 'fields': None,
                  'rng': seed, 'grants': 0, 'captures': 0, 'cancellations': 0}
              for p, seed in (('C', core_seed), ('D', data_seed))}

    def next_rng(value: int) -> int:
        value ^= (value << 13) & 0xFFFFFFFF
        value ^= value >> 17
        value ^= (value << 5) & 0xFFFFFFFF
        return value & 0xFFFFFFFF

    first_mismatch = None
    prior_tick = None
    for index, sample in enumerate(samples):
        tick, port = sample['tick'], sample['port']
        expected_port = 'C' if index % 2 == 0 else 'D'
        if port != expected_port or (port == 'C' and prior_tick is not None and tick != prior_tick + 1) or (
                port == 'D' and (not samples or tick != samples[index - 1]['tick'])):
            raise ValueError('missing, unordered or duplicate ACT wait sample')
        if port == 'C':
            prior_tick = tick
        state = states[port]
        request = bool(sample['request'])
        fields = (sample['address'], sample['write'], sample['mask'],
                  sample['data'] if sample['write'] else None)
        same = fields == state['fields']
        valid = (sample['address'] < 524288 if port == 'C' else
                 sample['address'] < 524288 or
                 (sample['address'] == 0x10000000 and sample['write'] == 1))
        expected_ack = int(request and state['seen'] and not state['served'] and
                           state['remaining'] == 0 and same and valid)
        if sample['ack'] != expected_ack and first_mismatch is None:
            first_mismatch = {'index': index, 'tick': tick, 'port': port,
                              'observed_ack': sample['ack'], 'expected_ack': expected_ack}
        if not request:
            if state['seen'] and not state['served']:
                state['cancellations'] += 1
            state['seen'] = state['served'] = False
        elif not state['seen'] or state['served']:
            state['seen'], state['served'], state['fields'] = True, False, fields
            state['rng'] = next_rng(state['rng'])
            state['remaining'] = (state['rng'] % 11 if profile.startswith('seeded')
                                  else WAIT_PROFILES[profile])
            state['captures'] += 1
        elif not state['served'] and not same:
            if first_mismatch is None:
                first_mismatch = {'index': index, 'tick': tick, 'port': port,
                                  'reason': 'request_changed_before_ack'}
        elif not state['served'] and state['remaining']:
            state['remaining'] -= 1
        elif expected_ack:
            state['served'] = True
            state['grants'] += 1
    if len(samples) % 2:
        raise ValueError('missing final ACT wait port sample')
    return {'sample_pairs': len(samples) // 2,
            'ports': {port: {key: state[key] for key in ('captures', 'grants', 'cancellations')}
                      for port, state in states.items()},
            'first_mismatch': first_mismatch}
