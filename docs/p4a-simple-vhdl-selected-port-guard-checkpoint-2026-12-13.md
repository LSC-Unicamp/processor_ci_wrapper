# Selected simple VHDL AXI4 Processor-port guard

Foundation: `24fab63`. This source-only slice affects only generated VHDL
simple AXI4 with `accepted_handshake_opt_in=true`. The selected Single and
Dual fixtures retain their exact generated wrapper hashes,
`21f09a84a2e07b0390486bcfd4b13b4e258f9f9f9457bba59e1a0abeddddee83`
and `1d4a4c869ef11613e1429c4e1bb7998a611ff95c52cb9617b47b5c08967afe4a`.
Omitted and explicit-false output bytes remain identical in each fixture.

The selected guard now checks the eleven Processor-to-adapter outputs for
every selected role, including Single. Each must have the expected direction,
resolved width, unique self mapping and VHDL case-insensitive identity. It
also keeps the ten feedback inputs per role and clock/reset checks. Any
unrecognized `AXI_` or `DATA_AXI_` Processor port fails closed. Thus burst,
LAST, error, user and additional request ports absent from the pinned simple
adapter cannot silently render as unconnected or guessed signals. The
selected adapter remains pinned at SHA-256
`b61b95769115229dafab953d4ffa0e09ceafa6059b9c2d62d8efb920a991609c`;
the changed `core/make_wrapper.py` SHA-256 is
`90ac14894aa9c653b271c6fd3a086e5c6f6f5eb4d3f3ea99fb3835768c7c1b5d`.

`tests/test_p4a_simple_vhdl_selected_port_guard.py` passed 15 pure cases:
selected and legacy byte checks, unsupported core and DATA port negatives,
output width and direction negatives for both roles, a missing and aliased
Single output, and lower-case VHDL port identity. Python syntax and
`git diff --check` passed. No HDL tool or simulator ran because the accepted
selected fixture bytes are unchanged. This is a finite simple-adapter port
contract; it does not establish full AXI4 behavior or close P2-B/P4-A.
