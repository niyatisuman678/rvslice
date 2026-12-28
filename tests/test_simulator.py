"""Tests for the RV32I simulator, including silent-failure regression tests."""

import pytest

from rvslice.assembler import assemble
from rvslice.simulator import DATA_BASE, INITIAL_SP, SimulatorError, simulate, to_signed32


def _run(src: str):
    asm_res = assemble(src)
    assert asm_res.ok, asm_res.errors
    return simulate(asm_res.binary, pc_to_line=asm_res.pc_to_line, pc_to_source=asm_res.pc_to_source)


def test_arithmetic_and_x0_stays_zero():
    res = _run("""
    addi a0, zero, 10
    addi a1, zero, -3
    add a2, a0, a1
    sub a3, a1, a0
    addi zero, zero, 99
    beq zero, zero, 0
    """)
    assert res.halted
    assert res.registers[10] == 10
    assert to_signed32(res.registers[11]) == -3
    assert res.registers[12] == 7
    assert to_signed32(res.registers[13]) == -13
    assert res.registers[0] == 0
    assert res.registers[2] == INITIAL_SP


def test_store_and_load_data_memory():
    res = _run("""
    lui s0, 16
    addi s1, zero, 42
    sw s1, 0(s0)
    lw a0, 0(s0)
    beq zero, zero, 0
    """)
    assert res.data_memory[DATA_BASE] == 42
    assert res.registers[10] == 42


def test_bugfix_invalid_memory_address_raises():
    """Regression test: invalid lw/sw addresses used to fail silently with exit 0."""
    with pytest.raises(SimulatorError, match="invalid memory address"):
        _run("""
        addi s0, zero, 100
        lw a0, 0(s0)
        beq zero, zero, 0
        """)


def test_bugfix_unaligned_memory_address_raises():
    with pytest.raises(SimulatorError, match="unaligned"):
        _run("""
        lui s0, 16
        sw s1, 2(s0)
        beq zero, zero, 0
        """)


def test_signed_vs_unsigned_branches():
    res = _run("""
    addi t0, zero, -1
    addi t1, zero, 1
    blt t0, t1, SignedLess
    addi a0, zero, 99
    SignedLess: bltu t0, t1, UnsignedLess
    addi a1, zero, 1
    beq zero, zero, Done
    UnsignedLess: addi a1, zero, 2
    Done: beq zero, zero, Done
    """)
    assert res.registers[10] == 0  # skipped because -1 < 1 (signed)
    assert res.registers[11] == 1  # unsigned 0xFFFFFFFF is NOT < 1


def test_uninitialized_register_warning():
    res = _run("""
    add a0, t3, zero
    beq zero, zero, 0
    """)
    assert len(res.warnings) == 1
    assert res.warnings[0]["register"] == "t3"
