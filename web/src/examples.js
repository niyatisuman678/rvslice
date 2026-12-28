export const EXAMPLES = [
  {
    id: "branch_bug",
    label: "branch_bug.asm (uninitialized reg)",
    defaultTarget: "a0",
    code: `# Branch bug demo: why did a0 become 100 instead of 20?
# Hint: t1 is read before being set (defaults to 0)!
addi t0, zero, 10
addi a0, zero, 20
bge t0, t1, WrongPath
addi a0, zero, 50
beq zero, zero, Done
WrongPath: addi a0, zero, 100
Done: beq zero, zero, Done
`,
  },
  {
    id: "loop_sum",
    label: "loop_sum.asm (capital label + loop)",
    defaultTarget: "a0",
    code: `# Sums 0 + 1 + 2 = 3 into a0
# Notice the capitalized label "Loop:" and label halt "End:"
addi t0, zero, 0
addi t1, zero, 3
addi a0, zero, 0
Loop: add a0, a0, t0
addi t0, t0, 1
blt t0, t1, Loop
End: beq zero, zero, End
`,
  },
  {
    id: "memory_chain",
    label: "memory_chain.asm (sw -> lw)",
    defaultTarget: "a0",
    code: `# Memory dependency chain: sw writes 0x00010000, lw reads it back
lui s0, 16
addi s1, zero, 42
sw s1, 0(s0)
lw a0, 0(s0)
addi a0, a0, 8
beq zero, zero, 0x00000000
`,
  },
  {
    id: "basic_add",
    label: "basic_add.asm (simple chain)",
    defaultTarget: "a0",
    code: `# Basic register dependency chain
# Unrelated writes to s2 and a1 are left out of a0's slice
addi s1, zero, 5
addi s2, zero, 7
add a0, s1, s1
add a1, s1, s2
beq zero, zero, 0x00000000
`,
  },
];
