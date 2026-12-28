"""RV32I simulator with explicit error reporting and per-step trace recording.

Built on the Semester 2 Computer Organization team simulator. Refactored into
an importable module that raises SimulatorError on invalid memory/PC accesses
instead of failing silently (BUG FIX #3), and records rich execution steps for
the dynamic backward slicer.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import os
import sys

from .disasm import decode_instruction, reg_name

VIRTUAL_HALT = "00000000000000000000000001100011"

STACK_BASE = 0x00000100
STACK_END = 0x0000017F
INITIAL_SP = 0x0000017C

DATA_BASE = 0x00010000
DATA_END = 0x0001007C  # Last word-aligned address in the 128-byte data region


class SimulatorError(Exception):
    """Raised when the simulator hits an invalid PC, opcode, or memory address."""

    def __init__(self, message: str, pc: int = 0, line_no: int | None = None):
        self.message = message
        self.pc = pc
        self.line_no = line_no
        loc = f"PC {hex(pc)}" + (f" (line {line_no})" if line_no is not None else "")
        super().__init__(f"Runtime error at {loc}: {message}")


@dataclass
class StepRecord:
    """Everything that happened during one executed instruction."""

    step: int
    pc: int
    next_pc: int
    line_no: int
    source: str
    binary: str
    op: str
    inst_type: str
    read_regs: list[int] = field(default_factory=list)
    reg_values_before: dict[int, int] = field(default_factory=dict)
    written_reg: int | None = None
    written_value: int | None = None
    read_mem: int | None = None
    written_mem: int | None = None
    branch_taken: bool | None = None
    branch_detail: str | None = None
    target_pc: int | None = None  # For B/J instructions (CFG construction)
    is_halt: bool = False


@dataclass
class SimulationResult:
    """Complete result of running an RV32I binary program."""

    registers: list[int] = field(default_factory=lambda: [0] * 32)
    final_pc: int = 0
    halted: bool = False
    stack_memory: dict[int, int] = field(default_factory=dict)
    data_memory: dict[int, int] = field(default_factory=dict)
    program_memory: dict[int, str] = field(default_factory=dict)
    decoded_program: dict[int, dict] = field(default_factory=dict)
    pc_to_line: dict[int, int] = field(default_factory=dict)
    pc_to_source: dict[int, str] = field(default_factory=dict)
    trace: list[StepRecord] = field(default_factory=list)
    warnings: list[dict] = field(default_factory=list)


def to_signed32(val: int) -> int:
    """Interpret the lower 32 bits of val as a signed two's-complement integer."""
    val &= 0xFFFFFFFF
    if val >= 0x80000000:
        return val - 0x100000000
    return val


def memory_init() -> tuple[list[int], dict[int, str], dict[int, int], dict[int, int]]:
    registers = [0] * 32
    registers[2] = INITIAL_SP
    program_memory: dict[int, str] = {}
    stack_memory = {addr: 0 for addr in range(STACK_BASE, STACK_END + 1, 4)}
    data_memory = {DATA_BASE + (i * 4): 0 for i in range(32)}
    return registers, program_memory, stack_memory, data_memory


def _check_mem_address(op: str, address: int, pc: int, line_no: int | None) -> str:
    """Validate word alignment and region bounds; return 'stack' or 'data'."""
    if address % 4 != 0:
        raise SimulatorError(f"{op}: unaligned memory address {hex(address)}", pc=pc, line_no=line_no)
    if STACK_BASE <= address <= STACK_END:
        return "stack"
    if DATA_BASE <= address <= DATA_END:
        return "data"
    raise SimulatorError(
        f"{op}: invalid memory address {hex(address)} "
        f"(valid: stack {hex(STACK_BASE)}..{hex(STACK_END)}, data {hex(DATA_BASE)}..{hex(DATA_END)})",
        pc=pc,
        line_no=line_no,
    )


def _eval_branch(op: str, val1: int, val2: int) -> tuple[bool, str]:
    """Evaluate a B-type branch condition and explain the comparison clearly."""
    u1, u2 = val1 & 0xFFFFFFFF, val2 & 0xFFFFFFFF
    s1, s2 = to_signed32(val1), to_signed32(val2)
    if op == "beq":
        taken = u1 == u2
        return taken, f"{s1} == {s2} -> {'TAKEN' if taken else 'NOT TAKEN'}"
    if op == "bne":
        taken = u1 != u2
        return taken, f"{s1} != {s2} -> {'TAKEN' if taken else 'NOT TAKEN'}"
    if op == "blt":
        taken = s1 < s2
        return taken, f"{s1} < {s2} (signed) -> {'TAKEN' if taken else 'NOT TAKEN'}"
    if op == "bge":
        taken = s1 >= s2
        return taken, f"{s1} >= {s2} (signed) -> {'TAKEN' if taken else 'NOT TAKEN'}"
    if op == "bltu":
        taken = u1 < u2
        return taken, f"{u1} < {u2} (unsigned) -> {'TAKEN' if taken else 'NOT TAKEN'}"
    # bgeu
    taken = u1 >= u2
    return taken, f"{u1} >= {u2} (unsigned) -> {'TAKEN' if taken else 'NOT TAKEN'}"


def load_binary(file_path: str) -> tuple[dict[int, str], dict[int, int]]:
    """Load 32-bit binary instruction lines from a file into PC-indexed memory."""
    instructions: dict[int, str] = {}
    line_numbers: dict[int, int] = {}
    pc = 0
    with open(file_path, "r", encoding="utf-8") as f:
        for line_num, raw in enumerate(f, start=1):
            line = raw.strip()
            if not line:
                continue
            if len(line) != 32 or any(c not in "01" for c in line):
                raise SimulatorError(
                    f"Invalid instruction length ({len(line)} chars), expected 32 bits.",
                    pc=pc,
                    line_no=line_num,
                )
            instructions[pc] = line
            line_numbers[pc] = line_num
            pc += 4
    return instructions, line_numbers


def simulate(
    binary_lines: list[str],
    pc_to_line: dict[int, int] | None = None,
    pc_to_source: dict[int, str] | None = None,
    max_steps: int = 10_000,
) -> SimulationResult:
    """Execute a list of 32-bit binary instruction strings and record every step.

    BUG FIX #3: Previously, main() had DEBUG = False and silently returned on
    any exception (bad address, bad PC, etc.). Here we always raise SimulatorError.
    """
    registers, program_memory, stack_memory, data_memory = memory_init()
    line_map: dict[int, int] = {}
    src_map: dict[int, str] = {}
    decoded_program: dict[int, dict] = {}

    for idx, inst in enumerate(binary_lines):
        pc_addr = idx * 4
        clean = inst.strip()
        if len(clean) != 32 or any(c not in "01" for c in clean):
            raise SimulatorError(
                f"Invalid 32-bit binary instruction: '{clean}'",
                pc=pc_addr,
                line_no=(pc_to_line or {}).get(pc_addr, idx + 1),
            )
        program_memory[pc_addr] = clean
        line_map[pc_addr] = (pc_to_line or {}).get(pc_addr, idx + 1)
        src_map[pc_addr] = (pc_to_source or {}).get(pc_addr, clean)
        try:
            decoded_program[pc_addr] = decode_instruction(clean)
        except ValueError as exc:
            raise SimulatorError(str(exc), pc=pc_addr, line_no=line_map[pc_addr]) from exc

    trace: list[StepRecord] = []
    warnings: list[dict] = []
    initialized_regs = {0, 2}  # x0 is hard-wired; sp (x2) starts at 0x17c
    pc = 0
    halted = False

    for step_idx in range(max_steps):
        if pc not in program_memory:
            raise SimulatorError(f"PC {hex(pc)} is outside program memory.", pc=pc)

        inst = program_memory[pc]
        fields = decoded_program[pc]
        line_no = line_map[pc]
        source = src_map[pc]
        op = fields["op"]
        inst_type = fields["type"]

        # Virtual halt: `beq zero, zero, 0`
        if inst == VIRTUAL_HALT:
            trace.append(
                StepRecord(
                    step=step_idx,
                    pc=pc,
                    next_pc=pc,
                    line_no=line_no,
                    source=source,
                    binary=inst,
                    op=op,
                    inst_type=inst_type,
                    is_halt=True,
                )
            )
            halted = True
            break

        read_regs: list[int] = []
        reg_before: dict[int, int] = {}
        written_reg: int | None = None
        written_value: int | None = None
        read_mem: int | None = None
        written_mem: int | None = None
        branch_taken: bool | None = None
        branch_detail: str | None = None
        target_pc: int | None = None
        next_pc = pc + 4

        if inst_type == "R":
            rs1, rs2, rd = fields["rs1"], fields["rs2"], fields["rd"]
            read_regs = [rs1, rs2]
            reg_before = {rs1: registers[rs1], rs2: registers[rs2]}
            v1, v2 = registers[rs1], registers[rs2]

            if op == "add":
                val = (v1 + v2) & 0xFFFFFFFF
            elif op == "sub":
                val = (v1 - v2) & 0xFFFFFFFF
            elif op == "xor":
                val = (v1 ^ v2) & 0xFFFFFFFF
            elif op == "and":
                val = (v1 & v2) & 0xFFFFFFFF
            elif op == "or":
                val = (v1 | v2) & 0xFFFFFFFF
            elif op == "sll":
                val = (v1 << (v2 & 0b11111)) & 0xFFFFFFFF
            elif op == "srl":
                val = ((v1 & 0xFFFFFFFF) >> (v2 & 0b11111)) & 0xFFFFFFFF
            elif op == "slt":
                val = 1 if to_signed32(v1) < to_signed32(v2) else 0
            else:  # sltu
                val = 1 if (v1 & 0xFFFFFFFF) < (v2 & 0xFFFFFFFF) else 0

            if rd != 0:
                registers[rd] = val
                written_reg = rd
                written_value = val

        elif inst_type == "I":
            rs1, rd, imm = fields["rs1"], fields["rd"], fields["imm"]
            read_regs = [rs1]
            reg_before = {rs1: registers[rs1]}

            if op == "addi":
                val = (registers[rs1] + imm) & 0xFFFFFFFF
                if rd != 0:
                    registers[rd] = val
                    written_reg = rd
                    written_value = val
            elif op == "sltiu":
                val = 1 if (registers[rs1] & 0xFFFFFFFF) < (imm & 0xFFFFFFFF) else 0
                if rd != 0:
                    registers[rd] = val
                    written_reg = rd
                    written_value = val
            elif op == "lw":
                addr = (registers[rs1] + imm) & 0xFFFFFFFF
                region = _check_mem_address("lw", addr, pc, line_no)
                mem = stack_memory if region == "stack" else data_memory
                val = mem.get(addr, 0) & 0xFFFFFFFF
                read_mem = addr
                if rd != 0:
                    registers[rd] = val
                    written_reg = rd
                    written_value = val
            else:  # jalr
                new_pc = (registers[rs1] + imm) & 0xFFFFFFFE
                ret_addr = (pc + 4) & 0xFFFFFFFF
                if rd != 0:
                    registers[rd] = ret_addr
                    written_reg = rd
                    written_value = ret_addr
                next_pc = new_pc

        elif inst_type == "S":
            rs1, rs2, imm = fields["rs1"], fields["rs2"], fields["imm"]
            read_regs = [rs1, rs2]
            reg_before = {rs1: registers[rs1], rs2: registers[rs2]}
            addr = (registers[rs1] + imm) & 0xFFFFFFFF
            region = _check_mem_address("sw", addr, pc, line_no)
            mem = stack_memory if region == "stack" else data_memory
            val = registers[rs2] & 0xFFFFFFFF
            mem[addr] = val
            written_mem = addr
            written_value = val

        elif inst_type == "B":
            rs1, rs2, imm = fields["rs1"], fields["rs2"], fields["imm"]
            read_regs = [rs1, rs2]
            reg_before = {rs1: registers[rs1], rs2: registers[rs2]}
            target_pc = (pc + imm) & 0xFFFFFFFF
            taken, detail = _eval_branch(op, registers[rs1], registers[rs2])
            branch_taken = taken
            branch_detail = f"{op} {reg_name(rs1)}, {reg_name(rs2)}: {detail}"
            if taken:
                next_pc = target_pc

        elif inst_type == "U":
            rd, imm = fields["rd"], fields["imm"]
            val = (imm << 12) & 0xFFFFFFFF if op == "lui" else (pc + (imm << 12)) & 0xFFFFFFFF
            if rd != 0:
                registers[rd] = val
                written_reg = rd
                written_value = val

        else:  # J-type (jal)
            rd, imm = fields["rd"], fields["imm"]
            target_pc = (pc + imm) & 0xFFFFFFFF
            ret_addr = (pc + 4) & 0xFFFFFFFF
            if rd != 0:
                registers[rd] = ret_addr
                written_reg = rd
                written_value = ret_addr
            next_pc = target_pc

        # Flag registers read before being initialized (common assembly bug!)
        seen_uninit: set[int] = set()
        for r in read_regs:
            if r not in initialized_regs and r not in seen_uninit:
                seen_uninit.add(r)
                warnings.append({
                    "line": line_no,
                    "step": step_idx,
                    "register": reg_name(r),
                    "message": f"Register '{reg_name(r)}' was read before being set (its value defaulted to 0).",
                })

        if written_reg is not None:
            initialized_regs.add(written_reg)

        registers[0] = 0
        trace.append(
            StepRecord(
                step=step_idx,
                pc=pc,
                next_pc=next_pc,
                line_no=line_no,
                source=source,
                binary=inst,
                op=op,
                inst_type=inst_type,
                read_regs=read_regs,
                reg_values_before=reg_before,
                written_reg=written_reg,
                written_value=written_value,
                read_mem=read_mem,
                written_mem=written_mem,
                branch_taken=branch_taken,
                branch_detail=branch_detail,
                target_pc=target_pc,
            )
        )
        pc = next_pc
    else:
        raise SimulatorError(f"Execution exceeded max_steps ({max_steps}); possible infinite loop.", pc=pc)

    return SimulationResult(
        registers=registers,
        final_pc=pc,
        halted=halted,
        stack_memory=stack_memory,
        data_memory=data_memory,
        program_memory=program_memory,
        decoded_program=decoded_program,
        pc_to_line=line_map,
        pc_to_source=src_map,
        trace=trace,
        warnings=warnings,
    )


def format_trace_line(pc: int, registers: list[int]) -> str:
    """Format one coursework-style trace line: 0bPC 0bx0 ... 0bx31."""
    pc_bin = "0b" + format(pc & 0xFFFFFFFF, "032b")
    regs_bin = ["0b" + format(r & 0xFFFFFFFF, "032b") for r in registers]
    return pc_bin + " " + " ".join(regs_bin)


def format_data_memory(data_memory: dict[int, int]) -> list[str]:
    """Format the 32 data memory words as 0xADDR:0bVALUE lines."""
    lines = []
    for i in range(32):
        address = DATA_BASE + (i * 4)
        value = data_memory.get(address, 0)
        lines.append(f"0x{address:08X}:0b{value & 0xFFFFFFFF:032b}")
    return lines


def main() -> None:
    if len(sys.argv) < 3:
        print("Usage: python -m rvslice.simulator <input.bin> <output.txt>", file=sys.stderr)
        sys.exit(1)

    input_file, output_file = sys.argv[1], sys.argv[2]
    dir_path = os.path.dirname(output_file)
    if dir_path:
        os.makedirs(dir_path, exist_ok=True)

    try:
        program_memory, line_numbers = load_binary(input_file)
        binary_lines = [program_memory[pc] for pc in sorted(program_memory)]
        result = simulate(binary_lines, pc_to_line=line_numbers)
    except SimulatorError as err:
        print(str(err), file=sys.stderr)
        sys.exit(1)

    with open(output_file, "w", encoding="utf-8") as out:
        # Replay coursework trace format using StepRecords
        regs = [0] * 32
        regs[2] = INITIAL_SP
        for rec in result.trace:
            if rec.is_halt:
                out.write(format_trace_line(rec.pc, regs) + "\n")
                for mem_line in format_data_memory(result.data_memory):
                    out.write(mem_line + "\n")
                break
            if rec.written_reg is not None and rec.written_value is not None:
                regs[rec.written_reg] = rec.written_value
            regs[0] = 0
            out.write(format_trace_line(rec.next_pc, regs) + "\n")


if __name__ == "__main__":
    main()
