"""JSON bridge used by the browser UI (Pyodide) so JS <-> Python stays tiny and clean."""

from __future__ import annotations

import json

from .assembler import assemble
from .disasm import ABI_NAMES, decode_with_bitfields
from .simulator import DATA_BASE, STACK_BASE, STACK_END, SimulatorError, simulate, to_signed32
from .slicer import slice_memory, slice_register


def run_program(source: str) -> dict:
    """Assemble and simulate RV32I source, returning structured data for the web UI."""
    asm_res = assemble(source)
    if not asm_res.ok:
        return {
            "ok": False,
            "stage": "assemble",
            "errors": asm_res.errors,
            "warnings": asm_res.warnings,
        }

    try:
        sim_res = simulate(
            asm_res.binary,
            pc_to_line=asm_res.pc_to_line,
            pc_to_source=asm_res.pc_to_source,
        )
    except SimulatorError as err:
        return {
            "ok": False,
            "stage": "simulate",
            "errors": [{"line": err.line_no or 1, "message": f"PC 0x{err.pc:08x}: {err.message}"}],
            "warnings": asm_res.warnings,
        }

    instructions = []
    for idx, bits in enumerate(asm_res.binary):
        pc = idx * 4
        info = decode_with_bitfields(bits)
        info["pc"] = f"0x{pc:08x}"
        info["line_no"] = asm_res.pc_to_line.get(pc, idx + 1)
        info["source"] = asm_res.pc_to_source.get(pc, info["text"])
        instructions.append(info)

    regs = [
        {
            "index": i,
            "abi": ABI_NAMES[i],
            "unsigned": sim_res.registers[i] & 0xFFFFFFFF,
            "signed": to_signed32(sim_res.registers[i]),
            "hex": f"0x{sim_res.registers[i] & 0xFFFFFFFF:08x}",
        }
        for i in range(32)
    ]

    data_mem = [
        {
            "address": f"0x{DATA_BASE + i * 4:08x}",
            "value": sim_res.data_memory.get(DATA_BASE + i * 4, 0),
            "signed": to_signed32(sim_res.data_memory.get(DATA_BASE + i * 4, 0)),
            "hex": f"0x{sim_res.data_memory.get(DATA_BASE + i * 4, 0) & 0xFFFFFFFF:08x}",
        }
        for i in range(32)
    ]

    stack_mem = [
        {
            "address": f"0x{addr:08x}",
            "value": sim_res.stack_memory.get(addr, 0),
            "signed": to_signed32(sim_res.stack_memory.get(addr, 0)),
            "hex": f"0x{sim_res.stack_memory.get(addr, 0) & 0xFFFFFFFF:08x}",
        }
        for addr in range(STACK_BASE, STACK_END + 1, 4)
    ]

    trace = [
        {
            "step": rec.step,
            "line_no": rec.line_no,
            "pc": f"0x{rec.pc:08x}",
            "source": rec.source,
            "op": rec.op,
            "is_halt": rec.is_halt,
            "branch_detail": rec.branch_detail,
            "written_reg": ABI_NAMES[rec.written_reg] if rec.written_reg is not None else None,
            "written_value": to_signed32(rec.written_value) if rec.written_value is not None else None,
        }
        for rec in sim_res.trace
    ]

    return {
        "ok": True,
        "halted": sim_res.halted,
        "step_count": len(sim_res.trace),
        "labels": asm_res.labels,
        "instructions": instructions,
        "registers": regs,
        "data_memory": data_mem,
        "stack_memory": stack_mem,
        "trace": trace,
        "warnings": asm_res.warnings + sim_res.warnings,
    }


def explain_json(
    source: str,
    target: str,
    include_control: bool = True,
    at_step: int | None = None,
) -> str:
    """Assemble, simulate, and slice `target`, returning a JSON string."""
    asm_res = assemble(source)
    if not asm_res.ok:
        return json.dumps({"ok": False, "errors": asm_res.errors})

    try:
        sim_res = simulate(
            asm_res.binary,
            pc_to_line=asm_res.pc_to_line,
            pc_to_source=asm_res.pc_to_source,
        )
        if target.strip().lower().startswith("0x"):
            res = slice_memory(sim_res, int(target, 16), at_step=at_step, include_control=include_control)
        else:
            res = slice_register(sim_res, target, at_step=at_step, include_control=include_control)
        return json.dumps({"ok": True, "slice": res.to_dict()})
    except (SimulatorError, ValueError) as err:
        return json.dumps({"ok": False, "errors": [{"line": 1, "message": str(err)}]})


def run_program_json(source: str) -> str:
    """JSON wrapper around run_program for Pyodide."""
    return json.dumps(run_program(source))
