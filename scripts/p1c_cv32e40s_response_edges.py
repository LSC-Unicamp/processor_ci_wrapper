"""Passive accepted/response edge capture for the pinned C and two private cases."""
from __future__ import annotations

import argparse
import sys

import p1c_cv32e40s_read_lane_diagnostic as diagnostic


def monitor_top(top: str) -> str:
    if top.count('endmodule') != 1 or top.count('input logic final_dump') != 1:
        raise RuntimeError('private top shape changed')
    observer = r'''
  integer instr_accept_count = 0, instr_response_count = 0;
  integer data_accept_count = 0, data_response_count = 0;
  always @(posedge clk) if (rst_n) begin
    if (core_cyc && core_stb && core_ack) begin
      instr_accept_count <= instr_accept_count + 1;
      $display("EDGE_ACCEPT:I,%08x,%0d,%01x,%08x", core_addr, core_we, core_sel, core_data_out);
    end
    if (data_mem_cyc && data_mem_stb && data_mem_ack) begin
      data_accept_count <= data_accept_count + 1;
      $display("EDGE_ACCEPT:D,%08x,%0d,%01x,%08x", data_mem_addr, data_mem_we,
               data_mem_sel, data_mem_data_out);
    end
  end
  always @(negedge clk) if (rst_n) begin
    if (ptop.instr_rvalid_q) begin
      instr_response_count <= instr_response_count + 1;
      $display("EDGE_RESPONSE:I,%08x", ptop.instr_rdata_q);
    end
    if (ptop.data_rvalid_q) begin
      data_response_count <= data_response_count + 1;
      $display("EDGE_RESPONSE:D,%08x", ptop.data_rdata_q);
    end
  end
  always @(posedge final_dump)
    $display("EDGE_TOTAL:%0d,%0d,%0d,%0d", instr_accept_count,
             instr_response_count, data_accept_count, data_response_count);
'''
    return top.replace('endmodule', observer + '\nendmodule', 1)


def parse_edges(stdout: str) -> dict:
    rows = []
    totals = None
    outstanding = {'I': 0, 'D': 0}
    pending = {'I': [], 'D': []}
    counts = {'I': [0, 0], 'D': [0, 0]}
    first_unmatched = None
    printer_bytes = []
    printer_total = None
    for line in stdout.splitlines():
        if line.startswith('EDGE_ACCEPT:'):
            port, addr, we, sel, data = line[12:].split(',')
            if port not in outstanding:
                raise RuntimeError(f'unknown accepted port: {port}')
            rows.append({'kind': 'accept', 'port': port, 'address': addr,
                         'write': int(we), 'select': sel, 'data': data})
            if outstanding[port] != 0 and first_unmatched is None:
                first_unmatched = {'event_index': len(rows) - 1, 'port': port,
                                   'reason': 'second_accept_before_response'}
            outstanding[port] += 1
            pending[port].append(rows[-1])
            counts[port][0] += 1
        elif line.startswith('EDGE_RESPONSE:'):
            port, data = line[14:].split(',')
            if port not in outstanding:
                raise RuntimeError(f'unknown response port: {port}')
            rows.append({'kind': 'response', 'port': port, 'data': data})
            counts[port][1] += 1
            if outstanding[port] == 0:
                if first_unmatched is None:
                    first_unmatched = {'event_index': len(rows) - 1, 'port': port,
                                       'reason': 'response_before_accept'}
            else:
                outstanding[port] -= 1
                pending[port].pop(0)
        elif line.startswith('EDGE_TOTAL:'):
            if totals is not None:
                raise RuntimeError('duplicate EDGE_TOTAL')
            totals = [int(value) for value in line[11:].split(',')]
        elif line.startswith('PRINTER_BYTE:'):
            index, value = line[13:].split(',')
            if int(index) != len(printer_bytes):
                raise RuntimeError('printer byte index gap')
            printer_bytes.append(int(value, 16))
        elif line.startswith('PRINTER_COUNT:'):
            if printer_total is not None:
                raise RuntimeError('duplicate PRINTER_COUNT')
            printer_total = int(line[14:])
    if totals is None or len(totals) != 4:
        raise RuntimeError('missing or malformed EDGE_TOTAL')
    observed = [*counts['I'], *counts['D']]
    if observed != totals:
        raise RuntimeError(f'edge total mismatch: {observed} != {totals}')
    if printer_total is not None:
        expected_printer = [int(row['data'], 16) & 0xFF for row in rows
                            if row['kind'] == 'accept' and row['port'] == 'D'
                            and row['write'] == 1 and row['address'] == '10000000']
        if printer_total != len(printer_bytes) or printer_bytes != expected_printer:
            raise RuntimeError('printer accepts or final count differ')
    terminal_cutoff_accounted = (
        first_unmatched is None and not pending['D'] and len(pending['I']) == 1
        and pending['I'][0] is rows[-1]
    )
    return {'rows': rows, 'totals': {'instr_accept': totals[0],
                                    'instr_response': totals[1],
                                    'data_accept': totals[2],
                                    'data_response': totals[3]},
            'outstanding': outstanding, 'terminal_pending': pending,
            'first_unmatched': first_unmatched,
            'reconciled': first_unmatched is None and all(value == 0 for value in outstanding.values()),
            'terminal_cutoff_accounted': terminal_cutoff_accounted,
            'printer_count': printer_total, 'printer_bytes': printer_bytes}


def select_profile(name: str) -> None:
    if name == 'reference':
        diagnostic.MUTATE = lambda original: original
        diagnostic.MUTATION_DESCRIPTION = {'profile': 'repaired_C_reference',
                                           'effect': 'no wrapper mutation'}
    elif name == 'high_region_read':
        import p1c_cv32e40s_high_region_lane  # sets NEW for the selected private read fault
        diagnostic.MUTATION_DESCRIPTION = {'profile': name,
                                           'effect': 'swap read halfwords when data address bit 16 is set'}
    elif name == 'write_upper_zero':
        import p1c_cv32e40s_write_high_byte  # sets MUTATE for the selected private write fault
    else:
        raise RuntimeError(f'unsupported profile: {name}')


def main() -> int:
    ap = argparse.ArgumentParser(add_help=False)
    ap.add_argument('--profile', required=True,
                    choices=('reference', 'high_region_read', 'write_upper_zero'))
    args, remaining = ap.parse_known_args()
    sys.argv = [sys.argv[0], *remaining]
    select_profile(args.profile)
    diagnostic.MONITOR_TOP = monitor_top
    diagnostic.PARSE_EXTRA = parse_edges
    return diagnostic.main()


if __name__ == '__main__':
    raise SystemExit(main())
