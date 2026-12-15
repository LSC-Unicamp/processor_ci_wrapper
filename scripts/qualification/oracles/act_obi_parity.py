"""Private, pinned CV32E40S OBI odd-parity control for ACT diagnostics."""

import hashlib


ORIGINAL_SHA256 = 'e2e78b35e7a46cfce55f3d2a5c7d106a60ef4efe4f32a7c6e6f181fb8714b3b2'
PORTS = {
    '.instr_gntpar_i      (0),': '.instr_gntpar_i      (~_core_ack),',
    '.instr_rvalidpar_i   (0),': '.instr_rvalidpar_i   (~instr_rvalid_q),',
    '.data_gntpar_i       (0),': '.data_gntpar_i       (~_data_mem_ack),',
    '.data_rvalidpar_i    (0),': '.data_rvalidpar_i    (~data_rvalid_q),',
}


def corrected_private_wrapper(original: bytes) -> bytes:
    if hashlib.sha256(original).hexdigest() != ORIGINAL_SHA256:
        raise ValueError('pinned historical CV32E40S wrapper changed')
    text = original.decode()
    for before, after in PORTS.items():
        if text.count(before) != 1:
            raise ValueError(f'expected one OBI parity binding: {before}')
        text = text.replace(before, after, 1)
    if any(before in text for before in PORTS):
        raise ValueError('legacy OBI parity tie-off remains')
    return text.encode()
