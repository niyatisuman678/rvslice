"""RV32I two-pass assembler.

Built on the Semester 2 Computer Organization team assembler and refactored into
a pure, importable module with structured errors, line-to-PC mapping, and fixes
for capital-letter labels, hex immediates/halts, and label-based halt targets.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import sys

registers = {
    "zero": "00000", "x0": "00000",
    "ra": "00001", "x1": "00001",
    "sp": "00010", "x2": "00010",
    "gp": "00011", "x3": "00011",
    "tp": "00100", "x4": "00100",
    "t0": "00101", "x5": "00101",
    "t1": "00110", "x6": "00110",
    "t2": "00111", "x7": "00111",
    "s0": "01000", "x8": "01000", "fp": "01000",
    "s1": "01001", "x9": "01001",
    "a0": "01010", "x10": "01010",
    "a1": "01011", "x11": "01011",
    "a2": "01100", "x12": "01100",
    "a3": "01101", "x13": "01101",
    "a4": "01110", "x14": "01110",
    "a5": "01111", "x15": "01111",
    "a6": "10000", "x16": "10000",
    "a7": "10001", "x17": "10001",
    "s2": "10010", "x18": "10010",
    "s3": "10011", "x19": "10011",
    "s4": "10100", "x20": "10100",
    "s5": "10101", "x21": "10101",
    "s6": "10110", "x22": "10110",
    "s7": "10111", "x23": "10111",
    "s8": "11000", "x24": "11000",
    "s9": "11001", "x25": "11001",
    "s10": "11010", "x26": "11010",
    "s11": "11011", "x27": "11011",
    "t3": "11100", "x28": "11100",
    "t4": "11101", "x29": "11101",
    "t5": "11110", "x30": "11110",
    "t6": "11111", "x31": "11111",
}

Rtype = {
    "add": ("0000000", "000", "0110011"),
    "sub": ("0100000", "000", "0110011"),
    "sll": ("0000000", "001", "0110011"),
    "slt": ("0000000", "010", "0110011"),
    "sltu": ("0000000", "011", "0110011"),
    "xor": ("0000000", "100", "0110011"),
    "srl": ("0000000", "101", "0110011"),
    "or": ("0000000", "110", "0110011"),
    "and": ("0000000", "111", "0110011"),
}

Itype = {
    "lw": ("010", "0000011"),
    "addi": ("000", "0010011"),
    "sltiu": ("011", "0010011"),
    "jalr": ("000", "1100111"),
}

Stype = {"sw": ("010", "0100011")}

Btype = {
    "beq": ("000", "1100011"),
    "bne": ("001", "1100011"),
    "blt": ("100", "1100011"),
    "bge": ("101", "1100011"),
    "bltu": ("110", "1100011"),
    "bgeu": ("111", "1100011"),
}

Utype = {"lui": "0110111", "auipc": "0010111"}
Jtype = {"jal": "1101111"}


class AssemblerError(Exception):
    """Raised when assembly fails and a caller requests strict mode."""

    def __init__(self, errors: list[dict]):
        self.errors = errors
        summary = "; ".join(f"Line {e['line']}: {e['message']}" for e in errors)
        super().__init__(summary)


@dataclass
class AssemblyResult:
    """Output of assembling RV32I source code."""

    binary: list[str] = field(default_factory=list)
    pc_to_line: dict[int, int] = field(default_factory=dict)
    pc_to_source: dict[int, str] = field(default_factory=dict)
    labels: dict[str, int] = field(default_factory=dict)
    errors: list[dict] = field(default_factory=list)
    warnings: list[dict] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return len(self.errors) == 0


def parse_int(text: str) -> int:
    """Parse decimal or prefixed hex/binary/octal integer literals (e.g. 0x0, -4)."""
    # BUG FIX #2: Original code used int(target), which rejected hex like 0x00000000.
    return int(text, 0)


def to_bin(num: int, bits: int) -> str:
    """Convert a signed or unsigned integer to a fixed-width two's-complement bitstring."""
    if num < 0:
        num = num + (1 << bits)
    b = bin(num)[2:]
    return b.zfill(bits)


def _strip_comment(line: str) -> str:
    """Remove trailing '#' comments while leaving the instruction text intact."""
    if "#" in line:
        return line.split("#", 1)[0]
    return line


def _tokenize_instruction(text: str) -> list[str]:
    """Split an instruction into tokens, handling commas and imm(reg) syntax.

    BUG FIX #1: Only lowercase the opcode and register names, NOT branch/jump
    label targets, so labels like 'Loop' keep their exact casing.
    """
    cleaned = text.replace(",", " ")
    raw_parts = cleaned.split()
    tokens: list[str] = []
    for part in raw_parts:
        if "(" in part and ")" in part:
            immediate, reg_part = part.split("(", 1)
            reg = reg_part.replace(")", "").strip()
            tokens.append(immediate)
            tokens.append(reg.lower())
        else:
            tokens.append(part)

    if tokens:
        tokens[0] = tokens[0].lower()
    return tokens


def _reg_bits(token: str) -> str:
    """Look up a register case-insensitively."""
    return registers[token.lower()]


def encode_R(instruction: list[str], pc: int, labels: dict[str, int]) -> str:
    if len(instruction) != 4:
        raise ValueError("R-type instruction expects: op rd, rs1, rs2.")
    op = instruction[0]
    try:
        funct7, funct3, opcode = Rtype[op]
        rd = _reg_bits(instruction[1])
        rs1 = _reg_bits(instruction[2])
        rs2 = _reg_bits(instruction[3])
    except KeyError as exc:
        raise ValueError(f"Invalid register or opcode: {exc.args[0]}") from exc
    return funct7 + rs2 + rs1 + funct3 + rd + opcode


def encode_I(instruction: list[str], pc: int, labels: dict[str, int]) -> str:
    if len(instruction) != 4:
        raise ValueError("I-type instruction expects 3 operands.")
    op = instruction[0]
    if op == "lw":
        try:
            rd = _reg_bits(instruction[1])
            rs1 = _reg_bits(instruction[3])
        except KeyError as exc:
            raise ValueError(f"Invalid register name: {exc.args[0]}") from exc
        try:
            imm = parse_int(instruction[2])
        except ValueError as exc:
            raise ValueError(f"Invalid immediate value: '{instruction[2]}'") from exc
    else:
        try:
            rd = _reg_bits(instruction[1])
            rs1 = _reg_bits(instruction[2])
        except KeyError as exc:
            raise ValueError(f"Invalid register name: {exc.args[0]}") from exc
        try:
            imm = parse_int(instruction[3])
        except ValueError as exc:
            raise ValueError(f"Invalid immediate value: '{instruction[3]}'") from exc

    if imm < -2048 or imm > 2047:
        raise ValueError(f"Immediate {imm} out of 12-bit signed range [-2048, 2047].")

    funct3, opcode = Itype[op]
    return to_bin(imm, 12) + rs1 + funct3 + rd + opcode


def encode_S(instruction: list[str], pc: int, labels: dict[str, int]) -> str:
    if len(instruction) != 4:
        raise ValueError("S-type instruction expects: sw rs2, imm(rs1).")
    op = instruction[0]
    try:
        rs2 = _reg_bits(instruction[1])
        rs1 = _reg_bits(instruction[3])
    except KeyError as exc:
        raise ValueError(f"Invalid register name: {exc.args[0]}") from exc
    try:
        imm = parse_int(instruction[2])
    except ValueError as exc:
        raise ValueError(f"Invalid immediate value: '{instruction[2]}'") from exc

    if imm < -2048 or imm > 2047:
        raise ValueError(f"Immediate {imm} out of 12-bit signed range [-2048, 2047].")

    imm_binary = to_bin(imm, 12)
    funct3, opcode = Stype[op]
    return imm_binary[:7] + rs2 + rs1 + funct3 + imm_binary[7:] + opcode


def _resolve_target_offset(target: str, pc: int, labels: dict[str, int]) -> int:
    """Resolve a branch/jump target that may be a label or numeric offset."""
    if target in labels:
        return labels[target] - pc
    try:
        return parse_int(target)
    except ValueError as exc:
        raise ValueError(f"Invalid branch/jump target or unknown label '{target}'.") from exc


def encode_B(instruction: list[str], pc: int, labels: dict[str, int]) -> str:
    if len(instruction) != 4:
        raise ValueError("B-type instruction expects: op rs1, rs2, target.")
    op = instruction[0]
    try:
        rs1 = _reg_bits(instruction[1])
        rs2 = _reg_bits(instruction[2])
    except KeyError as exc:
        raise ValueError(f"Invalid register name: {exc.args[0]}") from exc

    offset = _resolve_target_offset(instruction[3], pc, labels)
    if offset % 2 != 0:
        raise ValueError(f"Branch offset {offset} must be a multiple of 2.")
    if offset < -4096 or offset > 4094:
        raise ValueError(f"Branch offset {offset} out of range [-4096, 4094].")

    imm_binary = to_bin(offset, 13)
    imm12 = imm_binary[0]
    imm11 = imm_binary[1]
    imm10_5 = imm_binary[2:8]
    imm4_1 = imm_binary[8:12]
    funct3, opcode = Btype[op]
    return imm12 + imm10_5 + rs2 + rs1 + funct3 + imm4_1 + imm11 + opcode


def encode_U(instruction: list[str], pc: int, labels: dict[str, int]) -> str:
    if len(instruction) != 3:
        raise ValueError("U-type instruction expects: op rd, imm.")
    op = instruction[0]
    try:
        rd = _reg_bits(instruction[1])
    except KeyError as exc:
        raise ValueError(f"Invalid register name: {exc.args[0]}") from exc
    try:
        imm = parse_int(instruction[2])
    except ValueError as exc:
        raise ValueError(f"Invalid immediate value: '{instruction[2]}'") from exc
    if imm < -524288 or imm > 524287:
        raise ValueError(f"Immediate {imm} out of 20-bit range [-524288, 524287].")
    return to_bin(imm, 20) + rd + Utype[op]


def encode_J(instruction: list[str], pc: int, labels: dict[str, int]) -> str:
    if len(instruction) != 3:
        raise ValueError("J-type instruction expects: jal rd, target.")
    op = instruction[0]
    try:
        rd = _reg_bits(instruction[1])
    except KeyError as exc:
        raise ValueError(f"Invalid register name: {exc.args[0]}") from exc

    offset = _resolve_target_offset(instruction[2], pc, labels)
    if offset % 2 != 0:
        raise ValueError(f"Jump offset {offset} must be a multiple of 2.")
    if offset < -1048576 or offset > 1048574:
        raise ValueError(f"Jump offset {offset} out of range [-1048576, 1048574].")

    imm_binary = to_bin(offset, 21)
    bit20 = imm_binary[0]
    bit19to12 = imm_binary[1:9]
    bit11 = imm_binary[9]
    bit10to1 = imm_binary[10:20]
    return bit20 + bit10to1 + bit11 + bit19to12 + rd + Jtype[op]


INSTRUCTION_MAP = {
    "add": encode_R, "sub": encode_R, "sll": encode_R, "slt": encode_R,
    "sltu": encode_R, "xor": encode_R, "srl": encode_R, "or": encode_R, "and": encode_R,
    "lw": encode_I, "addi": encode_I, "sltiu": encode_I, "jalr": encode_I,
    "sw": encode_S,
    "beq": encode_B, "bne": encode_B, "blt": encode_B, "bge": encode_B,
    "bltu": encode_B, "bgeu": encode_B,
    "lui": encode_U, "auipc": encode_U,
    "jal": encode_J,
}


def first_pass(lines: list[str]) -> tuple[dict[str, int], list[dict], int]:
    """Collect label addresses (preserving exact casing) and count instruction PCs."""
    labels: dict[str, int] = {}
    errors: list[dict] = []
    pc = 0

    for line_no, raw_line in enumerate(lines, start=1):
        line = _strip_comment(raw_line).strip()
        if not line:
            continue

        if ":" in line:
            label_name, rest_of_line = line.split(":", 1)
            label_name = label_name.strip()
            rest_of_line = rest_of_line.strip()

            if not label_name:
                errors.append({"line": line_no, "message": "Empty label name."})
            elif not (label_name[0].isalpha() or label_name[0] == "_"):
                errors.append({"line": line_no, "message": f"Label '{label_name}' must start with a letter or '_'."})
            elif not all(ch.isalnum() or ch == "_" for ch in label_name):
                errors.append({"line": line_no, "message": f"Label '{label_name}' contains invalid characters."})
            elif label_name in labels:
                errors.append({"line": line_no, "message": f"Duplicate label '{label_name}'."})
            else:
                labels[label_name] = pc

            if rest_of_line:
                pc += 4
        else:
            pc += 4

    return labels, errors, pc


def _is_virtual_halt(tokens: list[str], pc: int, labels: dict[str, int]) -> bool:
    """Return True if instruction tokens encode `beq zero, zero, 0` (including hex or label)."""
    # BUG FIX #4: Runs after first_pass so `end: beq zero, zero, end` resolves to offset 0.
    if len(tokens) != 4 or tokens[0] != "beq":
        return False
    r1 = tokens[1].lower()
    r2 = tokens[2].lower()
    if r1 not in ("zero", "x0") or r2 not in ("zero", "x0"):
        return False
    try:
        offset = _resolve_target_offset(tokens[3], pc, labels)
    except ValueError:
        return False
    return offset == 0


def second_pass(
    lines: list[str],
    labels: dict[str, int],
) -> tuple[list[str], dict[int, int], dict[int, str], list[dict], list[dict], tuple[list[str], int, int] | None]:
    """Encode all instructions into 32-bit binary strings."""
    binary_output: list[str] = []
    pc_to_line: dict[int, int] = {}
    pc_to_source: dict[int, str] = {}
    errors: list[dict] = []
    warnings: list[dict] = []
    last_inst: tuple[list[str], int, int] | None = None
    pc = 0

    for line_no, raw_line in enumerate(lines, start=1):
        display_line = raw_line.strip()
        stripped = _strip_comment(raw_line).strip()
        if not stripped:
            continue

        if ":" in stripped:
            _, rest = stripped.split(":", 1)
            stripped = rest.strip()
            if not stripped:
                continue

        tokens = _tokenize_instruction(stripped)
        if not tokens:
            continue

        pc_to_line[pc] = line_no
        pc_to_source[pc] = display_line
        last_inst = (tokens, pc, line_no)
        opcode = tokens[0]

        if opcode not in INSTRUCTION_MAP:
            errors.append({"line": line_no, "message": f"Unknown instruction '{opcode}'."})
            pc += 4
            continue

        # Warn on writes to x0/zero (ignoring canonical nop `addi zero, zero, 0`)
        if opcode in Rtype or opcode in Itype or opcode in Utype or opcode in Jtype:
            if len(tokens) >= 2 and tokens[1].lower() in ("zero", "x0"):
                is_nop = (
                    opcode == "addi"
                    and len(tokens) == 4
                    and tokens[2].lower() in ("zero", "x0")
                    and tokens[3] in ("0", "0x0", "0x00000000")
                )
                if not is_nop:
                    warnings.append({
                        "line": line_no,
                        "message": f"Writing to '{tokens[1]}' has no effect because x0 is hard-wired to 0.",
                    })

        try:
            binary = INSTRUCTION_MAP[opcode](tokens, pc, labels)
            binary_output.append(binary)
        except ValueError as err:
            errors.append({"line": line_no, "message": str(err)})
        except IndexError:
            errors.append({"line": line_no, "message": f"'{opcode}' does not have enough operands."})

        pc += 4

    return binary_output, pc_to_line, pc_to_source, errors, warnings, last_inst


def assemble_lines(lines: list[str], require_halt: bool = True) -> AssemblyResult:
    """Assemble a list of source lines into an AssemblyResult."""
    result = AssemblyResult()
    labels, pass1_errors, _ = first_pass(lines)
    result.labels = labels
    result.errors.extend(pass1_errors)

    binary, pc_to_line, pc_to_source, pass2_errors, warnings, last_inst = second_pass(lines, labels)
    result.binary = binary
    result.pc_to_line = pc_to_line
    result.pc_to_source = pc_to_source
    result.errors.extend(pass2_errors)
    result.warnings.extend(warnings)

    if last_inst is None:
        result.errors.append({"line": 1, "message": "No instructions were found in the input."})
        return result

    if require_halt:
        last_tokens, last_pc, last_line_no = last_inst
        if not _is_virtual_halt(last_tokens, last_pc, labels):
            result.errors.append({
                "line": last_line_no,
                "message": "Last instruction must be a virtual halt (e.g. 'beq zero, zero, 0' or a self-branch label).",
            })

    return result


def assemble(source: str, require_halt: bool = True) -> AssemblyResult:
    """Assemble RV32I assembly source text into an AssemblyResult."""
    return assemble_lines(source.splitlines(), require_halt=require_halt)


def main() -> None:
    if len(sys.argv) < 3:
        print("Usage: python -m rvslice.assembler <input.asm> <output.bin>", file=sys.stderr)
        sys.exit(1)

    input_path, output_path = sys.argv[1], sys.argv[2]
    with open(input_path, "r", encoding="utf-8") as file:
        source = file.read()

    result = assemble(source)
    if not result.ok:
        for err in result.errors:
            print(f"Line {err['line']}: {err['message']}", file=sys.stderr)
        sys.exit(1)

    with open(output_path, "w", encoding="utf-8") as out:
        for binary_line in result.binary:
            out.write(binary_line + "\n")


if __name__ == "__main__":
    main()
