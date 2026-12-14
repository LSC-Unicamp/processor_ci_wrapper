"""Image-backed CORE ACK and retirement check for the selected zero boot base."""


def verify_fetch_retire(stdout: str, image: bytes) -> tuple[int, int]:
    words = [int(line, 16) for line in image.splitlines()]
    if not words:
        raise ValueError('empty instruction image')
    fetched: dict[int, int] = {}
    fetch_count = retire_count = 0
    for line in stdout.splitlines():
        if line.startswith('CORE_EDGE:'):
            fields = line[10:].split(',')
            if len(fields) != 6:
                raise ValueError('malformed CORE response')
            _, write, addr, mask, _, data = fields
            address, value = int(addr, 16), int(data, 16)
            if (int(write) != 0 or int(mask, 16) != 15 or address % 4
                    or address // 4 >= len(words) or words[address // 4] != value):
                raise ValueError('CORE response disagrees with selected image')
            if fetch_count == 0 and address != 0:
                raise ValueError('first CORE ACK differs from configured boot base zero')
            fetched[address] = value
            fetch_count += 1
        elif line.startswith('RETIRE:'):
            fields = line[7:].split(',')
            if len(fields) != 7:
                raise ValueError('malformed retirement')
            _, pc, insn, trap, *_ = fields
            if int(trap):
                continue
            address, value = int(pc, 16), int(insn, 16)
            if (address % 4 or address // 4 >= len(words)
                    or words[address // 4] != value or fetched.get(address) != value):
                raise ValueError('retirement lacks matching prior image-backed CORE ACK')
            retire_count += 1
    if not fetch_count or not retire_count:
        raise ValueError('missing fetch or non-trap retirement')
    return fetch_count, retire_count
