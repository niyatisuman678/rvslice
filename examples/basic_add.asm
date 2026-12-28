# Basic register dependency chain
# Try: python -m rvslice.why examples/basic_add.asm a0
addi s1, zero, 5
addi s2, zero, 7
add a0, s1, s1
add a1, s1, s2
beq zero, zero, 0x00000000
