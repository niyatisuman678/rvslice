"""Tests for RV32I instruction decoding and bitfield breakdown."""

from rvslice.assembler import assemble
from rvslice.disasm import decode_with_bitfields


def test_r_type_bitfields():
    res = assemble("add a0, s1, s2\nbeq zero, zero, 0\n")
    assert res.ok
    info = decode_with_bitfields(res.binary[0])
    assert info["type"] == "R"
    assert info["op"] == "add"
    assert info["text"] == "add a0, s1, s2"
    names = [f["name"] for f in info["fields"]]
    assert names == ["funct7", "rs2", "rs1", "funct3", "rd", "opcode"]
    assert len(info["binary"]) == 32


def test_b_type_bitfields():
    res = assemble("beq zero, zero, 0x00000000\n")
    assert res.ok
    info = decode_with_bitfields(res.binary[0])
    assert info["type"] == "B"
    assert info["op"] == "beq"
    assert info["hex"] == "0x00000063"
