# Branch bug demo: why did a0 become 100 instead of 20?
# Hint: t1 is uninitialized (read before being set -> defaults to 0)!
# Try: python -m rvslice.why examples/branch_bug.asm a0
addi t0, zero, 10
addi a0, zero, 20
bge t0, t1, WrongPath
addi a0, zero, 50
beq zero, zero, Done
WrongPath: addi a0, zero, 100
Done: beq zero, zero, Done
