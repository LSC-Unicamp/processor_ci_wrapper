    .option norvc
    .section .text
    .globl _start
_start:
    addi x1, x0, 256
    lui  x2, 0x11223
    addi x2, x2, 0x344
    sw   x2, 0(x1)
    addi x3, x0, -1
    sb   x3, 1(x1)
    lui  x4, 0x8
    addi x4, x4, 0x765
    sh   x4, 2(x1)
    lb   x5, 1(x1)
    lbu  x6, 1(x1)
    lh   x7, 2(x1)
    lhu  x8, 2(x1)
    lb   x9, 3(x1)
    lbu  x10, 3(x1)
    lw   x11, 0(x1)
    sw   x11, 4(x1)
    lw   x12, 4(x1)
    addi x13, x0, 5
    sw   x13, 60(x0)
done:
    jal x0, done
