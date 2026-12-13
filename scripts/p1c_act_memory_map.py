"""Private ACT shared-memory map for pinned CV32E40S RTL receipts.

RAM and the exact-base write-only printer have separate effects. This helper
changes only a disposable validation top, never a production wrapper.
"""

from __future__ import annotations

import hashlib


RAM_BYTES = 524288
PRINTER_ADDRESS = 0x10000000
LEGACY_TOP_SHA256 = '4eac913eb71c95f40e12a9d8bada610b9a523c3d01d9a8242c8d5f8d268097e1'
MAPPED_TOP_SHA256 = '1706fe1b0c2196908cbaea81574b556e177ba15959cb97abba3a4f46fbecb374'


MAPPED_MEMORY = r'''
  logic [31:0] shared_words [0:131071];
  initial $readmemh("processor_ci_connector/internal/memory.hex", shared_words);
  logic [7:0] printer_text [0:1023];
  logic [31:0] printer_count = 0;
  wire core_request = core_cyc && core_stb;
  wire data_request = data_mem_cyc && data_mem_stb;
  wire core_ram = core_addr < 32'd524288;
  wire data_ram = data_mem_addr < 32'd524288;
  wire printer_write = data_request && data_mem_we && data_mem_addr == 32'h10000000;
  assign core_ack = core_request && core_ram;
  assign core_data_in = (core_ack && !core_we) ? shared_words[core_addr[18:2]] : 32'b0;
  assign data_mem_ack = data_request && (data_ram || printer_write);
  assign data_mem_data_in = (data_mem_ack && data_ram && !data_mem_we) ?
      shared_words[data_mem_addr[18:2]] : 32'b0;
  always_ff @(posedge clk) begin
    if (!rst_n) printer_count <= 0;
    else if (printer_write) begin
      printer_text[printer_count[9:0]] <= data_mem_data_out[7:0];
      printer_count <= printer_count + 1'b1;
      $display("PRINTER_BYTE:%0d,%02x", printer_count, data_mem_data_out[7:0]);
    end
    if (rst_n && core_request && !core_ram)
      $fatal(1, "ACT_CORE_ADDRESS_OUTSIDE_RAM:%08x", core_addr);
    if (rst_n && data_request && !(data_ram || printer_write))
      $fatal(1, "ACT_DATA_ADDRESS_OUTSIDE_MAP:%08x", data_mem_addr);
    if (rst_n && core_ack && core_we)
      for (int lane = 0; lane < 4; lane++)
        if (core_sel[lane])
          shared_words[core_addr[18:2]][8*lane +: 8] <= core_data_out[8*lane +: 8];
    if (rst_n && data_mem_ack && data_ram && data_mem_we)
      for (int lane = 0; lane < 4; lane++)
        if (data_mem_sel[lane])
          shared_words[data_mem_addr[18:2]][8*lane +: 8] <= data_mem_data_out[8*lane +: 8];
  end
  always @(posedge final_dump)
    $display("PRINTER_COUNT:%0d", printer_count);
'''


def map_private_top(base_top: str, legacy_memory: str) -> str:
    """Replace exactly one legacy aliasing block with the explicit ACT map."""
    if hashlib.sha256(base_top.encode()).hexdigest() != LEGACY_TOP_SHA256:
        raise ValueError('pinned ACT legacy top changed')
    if base_top.count(legacy_memory) != 1:
        raise ValueError('expected one pinned legacy shared-memory block')
    if 'endmodule' in legacy_memory or 'endmodule' not in base_top:
        raise ValueError('invalid private top boundary')
    mapped = base_top.replace(legacy_memory, MAPPED_MEMORY, 1)
    if hashlib.sha256(mapped.encode()).hexdigest() != MAPPED_TOP_SHA256:
        raise ValueError('pinned ACT mapped top changed')
    return mapped


def classify_data_address(address: int, write: bool) -> str:
    if type(address) is not int or not 0 <= address <= 0xFFFFFFFF or type(write) is not bool:
        raise ValueError('expected 32-bit address and Boolean direction')
    if address < RAM_BYTES:
        return 'ram'
    if address == PRINTER_ADDRESS and write:
        return 'printer'
    return 'invalid'


def replay_data_writes(image: bytes, edges: list[dict], final_words: list[dict]) -> dict:
    """Replay ACKed byte masks without modulo alias; return first mismatch."""
    rows = image.splitlines()
    if len(rows) != RAM_BYTES // 4 or any(len(row) != 8 for row in rows):
        raise ValueError('expected pinned 524288-byte hex image')
    words = [int(row, 16) for row in rows]
    printer = []
    first_invalid = None
    for index, edge in enumerate(edges):
        address = edge['address']
        write = edge['write']
        if type(write) is not int or write not in (0, 1):
            raise ValueError('edge direction must be zero or one')
        kind = classify_data_address(address, bool(write))
        if kind == 'invalid' and first_invalid is None:
            first_invalid = {'index': index, 'edge': edge}
        if kind == 'printer':
            printer.append(edge['wdata'] & 0xFF)
        elif kind == 'ram' and write:
            mask = edge['mask']
            data = edge['wdata']
            if type(mask) is not int or not 0 <= mask <= 15 or type(data) is not int or not 0 <= data <= 0xFFFFFFFF:
                raise ValueError('invalid RAM write mask or data')
            word = address // 4
            for lane in range(4):
                if mask & (1 << lane):
                    field = 0xFF << (8 * lane)
                    words[word] = (words[word] & ~field) | (data & field)
    first_mismatch = None
    for index, record in enumerate(final_words):
        address = record['address']
        if address % 4 or not 0 <= address < RAM_BYTES:
            raise ValueError('invalid final RAM word address')
        expected = words[address // 4]
        if record['value'] != expected:
            first_mismatch = {'index': index, 'address': address,
                              'observed': record['value'], 'expected': expected}
            break
    return {'printer_count': len(printer), 'printer_bytes': printer,
            'first_invalid': first_invalid, 'first_final_mismatch': first_mismatch}
