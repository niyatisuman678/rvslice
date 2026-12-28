"""Tests for the RV32I assembler, including regression tests for coursework bugs."""

from rvslice.assembler import assemble
from rvslice.simulator import VIRTUAL_HALT


def test_basic_r_and_i_encoding():
    src = """
    addi s1, zero, 5
    add a0, s1, s1
    beq zero, zero, 0
    """
    res = assemble(src)
    assert res.ok, res.errors
    assert len(res.binary) == 3
    assert all(len(line) == 32 for line in res.binary)
    assert res.binary[-1] == VIRTUAL_HALT


def test_bugfix_capital_letter_labels():
    """Regression test: labels with uppercase letters like 'Loop' used to fail."""
    src = """
    addi t0, zero, 0
    addi t1, zero, 2
    Loop: addi t0, t0, 1
    blt t0, t1, Loop
    beq zero, zero, 0
    """
    res = assemble(src)
    assert res.ok, res.errors
    assert "Loop" in res.labels
    assert res.labels["Loop"] == 8


def test_bugfix_hex_virtual_halt():
    """Regression test: `beq zero,zero,0x00000000` is the spec halt instruction."""
    src = """
    addi a0, zero, 7
    beq zero,zero,0x00000000
    """
    res = assemble(src)
    assert res.ok, res.errors
    assert res.binary[-1] == VIRTUAL_HALT


def test_bugfix_label_virtual_halt():
    """Regression test: a self-branching label halt should resolve to offset 0."""
    src = """
    addi a0, zero, 9
    Done: beq zero, zero, Done
    """
    res = assemble(src)
    assert res.ok, res.errors
    assert res.binary[-1] == VIRTUAL_HALT


def test_label_starting_with_x_is_allowed():
    """Labels starting with 'x' shouldn't be mistaken for invalid registers."""
    src = """
    xLoop: addi a0, zero, 1
    beq zero, zero, xLoop
    """
    res = assemble(src, require_halt=False)
    assert res.ok, res.errors
    assert "xLoop" in res.labels

    halt_src = """
    addi a0, zero, 1
    xEnd: beq zero, zero, xEnd
    """
    halt_res = assemble(halt_src)
    assert halt_res.ok, halt_res.errors
    assert halt_res.binary[-1] == VIRTUAL_HALT


def test_missing_virtual_halt_is_rejected():
    res = assemble("addi a0, zero, 5\n")
    assert not res.ok
    assert any("virtual halt" in err["message"].lower() for err in res.errors)


def test_out_of_range_immediate_is_rejected():
    src = """
    addi a0, zero, 5000
    beq zero, zero, 0
    """
    res = assemble(src)
    assert not res.ok
    assert any("range" in err["message"].lower() for err in res.errors)


def test_x0_write_emits_warning_not_error():
    src = """
    addi zero, zero, 5
    addi zero, zero, 0
    beq zero, zero, 0
    """
    res = assemble(src)
    assert res.ok
    assert len(res.warnings) == 1
    assert res.warnings[0]["line"] == 2
