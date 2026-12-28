# Loop with a capitalized label ("Loop") and branch control dependencies
# Sums 0 + 1 + 2 = 3 into a0
# Try: python -m rvslice.why examples/loop_sum.asm a0
addi t0, zero, 0
addi t1, zero, 3
addi a0, zero, 0
Loop: add a0, a0, t0
addi t0, t0, 1
blt t0, t1, Loop
End: beq zero, zero, End
