"""Instruction decoder and RV32I bitfield breakdown helper."""

from __future__ import annotations

ABI_NAMES = [
    "zero", "ra", "sp", "gp", "tp", "t0", "t1", "t2",
    "s0", "s1", "a0", "a1", "a2", "a3", "a4", "a5",
    "a6", "a7", "s2", "s3", "s4", "s5", "s6", "s7",
    "s8", "s9", "s10", "s11", "t3", "t4", "t5", "t6",
]

REG_TO_INDEX: dict[str, int] = {}
for _i, _name in enumerate(ABI_NAMES):
    REG_TO_INDEX[_name] = _i
    REG_TO_INDEX[f"x{_i}"] = _i
REG_TO_INDEX["fp"] = 8  # Standard alias for s0/x8

OPCODE_TYPE = {
    "0110011": "R",
    "0000011": "I",
    "1100111": "I",
    "0010011": "I",
    "0100011": "S",
    "1100011": "B",
    "0110111": "U",
    "0010111": "U",
    "1101111": "J",
}

R_FUNCT = {
    ("0000000", "000"): "add",
    ("0100000", "000"): "sub",
    ("0000000", "001"): "sll",
    ("0000000", "010"): "slt",
    ("0000000", "011"): "sltu",
    ("0000000", "100"): "xor",
    ("0000000", "101"): "srl",
    ("0000000", "110"): "or",
    ("0000000", "111"): "and",
}

I_FUNCT = {
    ("0000011", "010"): "lw",
    ("0010011", "000"): "addi",
    ("0010011", "011"): "sltiu",
    ("1100111", "000"): "jalr",
}

S_FUNCT = {"010": "sw"}

B_FUNCT = {
    "000": "beq",
    "001": "bne",
    "100": "blt",
    "101": "bge",
    "110": "bltu",
    "111": "bgeu",
}


def reg_name(index: int) -> str:
    """Return the ABI name for a register index 0..31."""
    if 0 <= index < 32:
        return ABI_NAMES[index]
    raise ValueError(f"Register index out of range: {index}")


def parse_reg(name: str) -> int:
    """Parse an ABI name (e.g. 'a0', 'zero', 'fp') or x-name ('x10') to 0..31."""
    key = name.strip().lower()
    if key not in REG_TO_INDEX:
        raise ValueError(f"Unknown register '{name}'")
    return REG_TO_INDEX[key]


def sign_extend(bits: str) -> int:
    """Convert a two's-complement binary string into a signed Python int."""
    if bits[0] == "1":
        return int(bits, 2) - (1 << len(bits))
    return int(bits, 2)


def decode_instruction(inst: str) -> dict:
    """Decode a 32-bit binary instruction string into structured fields."""
    if len(inst) != 32 or any(c not in "01" for c in inst):
        raise ValueError(f"Expected 32-bit binary instruction, got '{inst}'")

    opcode = inst[25:32]
    if opcode not in OPCODE_TYPE:
        raise ValueError(f"Invalid opcode '{opcode}'")

    rd = inst[20:25]
    funct3 = inst[17:20]
    rs1 = inst[12:17]
    rs2 = inst[7:12]
    funct7 = inst[0:7]
    inst_type = OPCODE_TYPE[opcode]

    if inst_type == "R":
        if (funct7, funct3) not in R_FUNCT:
            raise ValueError(f"Invalid R-type encoding: funct7={funct7}, funct3={funct3}")
        return {
            "type": "R",
            "op": R_FUNCT[(funct7, funct3)],
            "rd": int(rd, 2),
            "rs1": int(rs1, 2),
            "rs2": int(rs2, 2),
            "funct3": funct3,
            "funct7": funct7,
            "opcode": opcode,
        }

    if inst_type == "I":
        if (opcode, funct3) not in I_FUNCT:
            raise ValueError(f"Invalid I-type encoding: opcode={opcode}, funct3={funct3}")
        imm = sign_extend(inst[0:12])
        return {
            "type": "I",
            "op": I_FUNCT[(opcode, funct3)],
            "rd": int(rd, 2),
            "rs1": int(rs1, 2),
            "imm": imm,
            "funct3": funct3,
            "opcode": opcode,
        }

    if inst_type == "S":
        if funct3 not in S_FUNCT:
            raise ValueError(f"Invalid S-type encoding: funct3={funct3}")
        imm = sign_extend(inst[0:7] + inst[20:25])
        return {
            "type": "S",
            "op": S_FUNCT[funct3],
            "rs1": int(rs1, 2),
            "rs2": int(rs2, 2),
            "imm": imm,
            "funct3": funct3,
            "opcode": opcode,
        }

    if inst_type == "B":
        if funct3 not in B_FUNCT:
            raise ValueError(f"Invalid B-type encoding: funct3={funct3}")
        imm = sign_extend(inst[0] + inst[24] + inst[1:7] + inst[20:24] + "0")
        return {
            "type": "B",
            "op": B_FUNCT[funct3],
            "rs1": int(rs1, 2),
            "rs2": int(rs2, 2),
            "imm": imm,
            "funct3": funct3,
            "opcode": opcode,
        }

    if inst_type == "U":
        return {
            "type": "U",
            "op": "lui" if opcode == "0110111" else "auipc",
            "rd": int(rd, 2),
            "imm": int(inst[0:20], 2),
            "opcode": opcode,
        }

    # J-type
    imm = sign_extend(inst[0] + inst[12:20] + inst[11] + inst[1:11] + "0")
    return {
        "type": "J",
        "op": "jal",
        "rd": int(rd, 2),
        "imm": imm,
        "opcode": opcode,
    }


def format_disassembly(decoded: dict) -> str:
    """Format a decoded instruction dict as readable RV32I assembly."""
    op = decoded["op"]
    t = decoded["type"]
    if t == "R":
        return f"{op} {reg_name(decoded['rd'])}, {reg_name(decoded['rs1'])}, {reg_name(decoded['rs2'])}"
    if t == "I":
        if op == "lw":
            return f"lw {reg_name(decoded['rd'])}, {decoded['imm']}({reg_name(decoded['rs1'])})"
        return f"{op} {reg_name(decoded['rd'])}, {reg_name(decoded['rs1'])}, {decoded['imm']}"
    if t == "S":
        return f"sw {reg_name(decoded['rs2'])}, {decoded['imm']}({reg_name(decoded['rs1'])})"
    if t == "B":
        return f"{op} {reg_name(decoded['rs1'])}, {reg_name(decoded['rs2'])}, {decoded['imm']}"
    if t == "U":
        return f"{op} {reg_name(decoded['rd'])}, {decoded['imm']}"
    return f"{op} {reg_name(decoded['rd'])}, {decoded['imm']}"


def decode_with_bitfields(inst: str) -> dict:
    """Return decoded info plus ordered bitfield segments for UI inspection."""
    decoded = decode_instruction(inst)
    t = decoded["type"]

    if t == "R":
        fields = [
            {"name": "funct7", "range": "31:25", "bits": inst[0:7], "meaning": decoded["op"]},
            {"name": "rs2", "range": "24:20", "bits": inst[7:12], "meaning": reg_name(decoded["rs2"])},
            {"name": "rs1", "range": "19:15", "bits": inst[12:17], "meaning": reg_name(decoded["rs1"])},
            {"name": "funct3", "range": "14:12", "bits": inst[17:20], "meaning": decoded["op"]},
            {"name": "rd", "range": "11:7", "bits": inst[20:25], "meaning": reg_name(decoded["rd"])},
            {"name": "opcode", "range": "6:0", "bits": inst[25:32], "meaning": "R-type"},
        ]
    elif t == "I":
        fields = [
            {"name": "imm[11:0]", "range": "31:20", "bits": inst[0:12], "meaning": str(decoded["imm"])},
            {"name": "rs1", "range": "19:15", "bits": inst[12:17], "meaning": reg_name(decoded["rs1"])},
            {"name": "funct3", "range": "14:12", "bits": inst[17:20], "meaning": decoded["op"]},
            {"name": "rd", "range": "11:7", "bits": inst[20:25], "meaning": reg_name(decoded["rd"])},
            {"name": "opcode", "range": "6:0", "bits": inst[25:32], "meaning": "I-type"},
        ]
    elif t == "S":
        fields = [
            {"name": "imm[11:5]", "range": "31:25", "bits": inst[0:7], "meaning": f"upper of {decoded['imm']}"},
            {"name": "rs2", "range": "24:20", "bits": inst[7:12], "meaning": reg_name(decoded["rs2"])},
            {"name": "rs1", "range": "19:15", "bits": inst[12:17], "meaning": reg_name(decoded["rs1"])},
            {"name": "funct3", "range": "14:12", "bits": inst[17:20], "meaning": "sw"},
            {"name": "imm[4:0]", "range": "11:7", "bits": inst[20:25], "meaning": f"lower of {decoded['imm']}"},
            {"name": "opcode", "range": "6:0", "bits": inst[25:32], "meaning": "S-type"},
        ]
    elif t == "B":
        fields = [
            {"name": "imm[12]", "range": "31", "bits": inst[0], "meaning": f"sign of {decoded['imm']}"},
            {"name": "imm[10:5]", "range": "30:25", "bits": inst[1:7], "meaning": "bits 10..5"},
            {"name": "rs2", "range": "24:20", "bits": inst[7:12], "meaning": reg_name(decoded["rs2"])},
            {"name": "rs1", "range": "19:15", "bits": inst[12:17], "meaning": reg_name(decoded["rs1"])},
            {"name": "funct3", "range": "14:12", "bits": inst[17:20], "meaning": decoded["op"]},
            {"name": "imm[4:1]", "range": "11:8", "bits": inst[20:24], "meaning": "bits 4..1"},
            {"name": "imm[11]", "range": "7", "bits": inst[24], "meaning": "bit 11"},
            {"name": "opcode", "range": "6:0", "bits": inst[25:32], "meaning": "B-type"},
        ]
    elif t == "U":
        fields = [
            {"name": "imm[31:12]", "range": "31:12", "bits": inst[0:20], "meaning": f"0x{decoded['imm']:05x}"},
            {"name": "rd", "range": "11:7", "bits": inst[20:25], "meaning": reg_name(decoded["rd"])},
            {"name": "opcode", "range": "6:0", "bits": inst[25:32], "meaning": decoded["op"]},
        ]
    else:
        fields = [
            {"name": "imm[20]", "range": "31", "bits": inst[0], "meaning": f"sign of {decoded['imm']}"},
            {"name": "imm[10:1]", "range": "30:21", "bits": inst[1:11], "meaning": "bits 10..1"},
            {"name": "imm[11]", "range": "20", "bits": inst[11], "meaning": "bit 11"},
            {"name": "imm[19:12]", "range": "19:12", "bits": inst[12:20], "meaning": "bits 19..12"},
            {"name": "rd", "range": "11:7", "bits": inst[20:25], "meaning": reg_name(decoded["rd"])},
            {"name": "opcode", "range": "6:0", "bits": inst[25:32], "meaning": "J-type"},
        ]

    return {
        "binary": inst,
        "hex": f"0x{int(inst, 2):08x}",
        "type": t,
        "op": decoded["op"],
        "text": format_disassembly(decoded),
        "fields": fields,
    }
