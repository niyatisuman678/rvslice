# Memory dependency chain: sw writes 0x00010000, lw reads it back
# Try: python -m rvslice.why examples/memory_chain.asm a0
# Try: python -m rvslice.why examples/memory_chain.asm 0x00010000
lui s0, 16
addi s1, zero, 42
sw s1, 0(s0)
lw a0, 0(s0)
addi a0, a0, 8
beq zero, zero, 0x00000000
