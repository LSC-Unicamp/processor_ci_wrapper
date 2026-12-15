    .option norvc
    .section .text
    .globl _start
_start:
    addi x1, x0, 256
    lw   x2, 0(x1)
    sw   x2, 4(x1)
    sw   x2, 60(x0)
done:
    jal  x0, done
