    .option norvc
    .section .text
    .globl _start
_start:
    addi x1, x0, 256
    addi x2, x0, 0
    addi x3, x0, 3
loop:
    addi x2, x2, 1
    blt  x2, x3, loop
    beq  x2, x0, wrong
    beq  x2, x3, forward
wrong:
    addi x4, x0, 99
    sw   x4, 0(x1)
forward:
    jal  x5, subroutine
afterreturn:
    addi x6, x2, 4
    sw   x6, 0(x1)
    lw   x7, 0(x1)
    addi x9, x0, 5
    jal  x0, terminal
    .org 0x40
subroutine:
    addi x8, x0, 11
    jalr x0, 0(x5)
terminal:
    sw   x9, 60(x0)
done:
    jal  x0, done
