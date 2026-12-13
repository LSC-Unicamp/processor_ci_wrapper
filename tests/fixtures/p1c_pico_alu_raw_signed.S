    .option norvc
    .section .text
    .globl _start
_start:
    addi x1, x0, 256
    addi x2, x0, 29
    addi x3, x0, -11
    add  x4, x2, x3
    sub  x5, x4, x2
    slli x6, x5, 2
    srli x7, x6, 1
    srai x8, x6, 1
    xor  x9, x4, x5
    or   x10, x2, x3
    and  x11, x4, x3
    sw   x4, 0(x1)
    lw   x12, 0(x1)
    lw   x13, 0(x1)
    add  x14, x12, x13
    sw   x14, 4(x1)
    lw   x15, 4(x1)
    sw   x9, 252(x0)
    lw   x16, 252(x0)
    addi x17, x0, 5
    sw   x17, 60(x0)
done:
    jal x0, done
