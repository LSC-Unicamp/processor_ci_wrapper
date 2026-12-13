# ACT LB/LBU/LH/LHU source and result control

The immutable seven-package ACT manifest remains SHA-256
`cc2946c3dfe992c40f3da996e5c83b5e26046c7d348a81f8c57ac5ab84807e91`.
A separate SHA-pinned extension
`03df334847bf55879175a99f29082b9226968df55e763d942bc76e34e4c5879b`
adds exactly I-lb-00, I-lbu-00, I-lh-00 and I-lhu-00. It pins each upstream
assembly source, ACT package, 512 KiB loaded image, Sail signature, generated
assembly results and reference log. The selected producer revision and tool
hashes remain those of the base manifest. The default seven-case command
and all older receipts keep their original bytes.

Only `--subword-loads` admits the four extra cases. The private monitor adds
RVFI read mask, effective address and read data to one `RETLOAD` record per
retired memory load. The four exact observed-top SHAs are
`dea89575836c68ccf3578d58ec387827c9a2e093a13578229ba45a63fffcbaad`,
`38a2cd91fda9f31d5d7ec7c8e795d8e1eae4479ce63202eccf13d7185543b856`,
`8b79856a970236e7df1970106f6a4917f99f90f522c2bb71d784874e4ea020ab`
and `9c8ab37a52f2b28868af53ee4856b16e9399928e5d9a3e2b20d1c2faac9269b6`
in case order. The pinned core RVFI source reports the initial effective
address and byte mask; its user manual describes read data for load
instructions. These signals provide a separate association to the accepted
DATA read edges.

The private result oracle requires one accepted DATA read response for each
nontrapping retired load and one matching RVFI read record in order. It
checks the effective byte address, unshifted RVFI read mask and lane-shifted
DATA select, then derives LB/LH signed or
LBU/LHU unsigned register data from the accepted response word; LW is
included for helper loads. Register x0 remains zero. The existing image
replay independently checks each accepted response against initial RAM and
earlier writes. A split load crossing a word fails closed for this finite
increment. Seven focused pure tests passed, including byte/halfword sign
and zero extension, wrong response, wrong mask, missing RVFI read and
extension-byte mutation. Real HDL runs are still needed, one package at a
time. No preloaded Sail signature equality is treated as standalone proof.
