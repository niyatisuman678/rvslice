"""Tests for the dynamic backward slicer (data, memory, and branch control deps)."""

from rvslice.slicer import explain


def test_register_data_dependency_chain():
    src = """
    addi s1, zero, 5
    addi s2, zero, 99
    add a0, s1, s1
    beq zero, zero, 0
    """
    res = explain(src, "a0")
    assert res.final_signed == 10
    sources = [s["source"] for s in res.steps]
    assert "addi s1, zero, 5" in sources
    assert "add a0, s1, s1" in sources
    # Unrelated write to s2 must NOT appear in a0's slice.
    assert "addi s2, zero, 99" not in sources


def test_memory_sw_to_lw_dependency():
    src = """
    lui s0, 16
    addi s1, zero, 42
    sw s1, 0(s0)
    lw a0, 0(s0)
    addi a0, a0, 8
    beq zero, zero, 0
    """
    res = explain(src, "a0")
    assert res.final_signed == 50
    ops = [s["op"] for s in res.steps]
    assert "sw" in ops
    assert "lw" in ops
    assert "addi" in ops

    mem_res = explain(src, "0x00010000")
    assert mem_res.final_signed == 42
    assert any(s["op"] == "sw" for s in mem_res.steps)


def test_control_dependency_explains_branch():
    src = """
    addi t0, zero, 10
    addi t1, zero, 5
    addi a0, zero, 1
    bge t0, t1, Taken
    addi a0, zero, 2
    beq zero, zero, Done
    Taken: addi a0, zero, 100
    Done: beq zero, zero, Done
    """
    with_ctrl = explain(src, "a0", include_control=True)
    assert with_ctrl.final_signed == 100
    assert any(s["op"] == "bge" and "TAKEN" in (s["branch_detail"] or "") for s in with_ctrl.steps)
    # Because bge depends on t0 and t1, their definitions should also be pulled in!
    ops = [s["op"] for s in with_ctrl.steps]
    assert any("t0" in s["source"] for s in with_ctrl.steps if s["op"] == "addi")
    assert any("t1" in s["source"] for s in with_ctrl.steps if s["op"] == "addi")

    without_ctrl = explain(src, "a0", include_control=False)
    assert not any(s["op"] == "bge" for s in without_ctrl.steps)
    assert ops


def test_loop_slice_tracks_iterations_and_branch():
    src = """
    addi t0, zero, 0
    addi t1, zero, 3
    addi a0, zero, 0
    Loop: add a0, a0, t0
    addi t0, t0, 1
    blt t0, t1, Loop
    End: beq zero, zero, End
    """
    res = explain(src, "a0")
    assert res.final_signed == 3  # 0 + 1 + 2
    assert any(s["op"] == "blt" for s in res.steps)


def test_uninitialized_register_warning_in_slice():
    src = """
    addi t0, zero, 10
    bge t0, t1, Bad
    addi a0, zero, 1
    beq zero, zero, Done
    Bad: addi a0, zero, 99
    Done: beq zero, zero, Done
    """
    res = explain(src, "a0", include_control=True)
    assert res.final_signed == 99
    assert any(w["register"] == "t1" for w in res.warnings)


def test_zero_register_explanation():
    res = explain("beq zero, zero, 0\n", "zero")
    assert res.final_value == 0
    assert "hard-wired" in res.note
