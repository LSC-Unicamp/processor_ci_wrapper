# First fixed2 terminal-drain receipt

The first private I-sw-00 fixed2/parity/rearm drain used top SHA
`36c114a784dd4a136295b0563128dd9beb9c25a9b9732b02768f4eb2520d172e`,
C++ SHA `fa161b6fba0236e8109490b08b89c40315f87d31cbff7aaeb3bed958940e5ce8`
and wrapper SHA `a956e7efae78fbc3b01716d5e10f610453136d50b512b73fa6c2f06ff3d17a20`.
The immutable raw report and stdout are the adjacent `json.gz` and
`json.stdout.gz` files with this receipt's stem.

The compile and simulation returned zero after 15.783 and 0.055 seconds;
child peak RSS was 346768 KiB and scratch was 183312769 bytes. The validator
found tohost 1. The accepted terminal DATA edge was tick 8006, with address
0x0001a3a0, full mask and data 1. The C++ RVFI pulse marker fired once at
half-cycle 16016, with no timeout. The wait schedule, read-response oracle,
Sail signature comparison and final RAM replay had no first mismatch.

The runner status is `captured_nonpass`: 163 accepted DATA writes but only 162
logged RVFI stores. The sole unmatched bus edge is the terminal tohost store.
The passive `RETMEM` logger runs on `negedge clk`; C++ returned immediately at
the `posedge` RVFI pulse before the logger's next edge. Thus the saved stdout
cannot establish terminal bus/RVFI reconciliation. It does establish that the
retirement pulse occurred. The next private harness change should latch that
pulse and allow its following negedge before final capture, keeping a finite
timeout and preserving this receipt.
