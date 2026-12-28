"""Dynamic backward slicer for RV32I execution traces.

Tracks two kinds of dependency edges:
1. Data dependencies:
   - Which earlier instruction wrote each source register (`rs1`, `rs2`).
   - For `lw`, which earlier `sw` wrote that exact memory address.
2. Control dependencies:
   - Built with a small Control Flow Graph (CFG) and post-dominators.
   - Tells you which branch decided whether an instruction ran, and why
     that branch was taken or not taken (e.g. "blt t0, t1: 2 < 3 -> TAKEN").
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field

from .assembler import assemble
from .disasm import parse_reg, reg_name
from .simulator import (
    INITIAL_SP,
    SimulationResult,
    StepRecord,
    VIRTUAL_HALT,
    simulate,
    to_signed32,
)


@dataclass
class SliceResult:
    """Result of slicing backward from a register or memory address."""

    target: str
    target_kind: str  # "register" or "memory"
    final_value: int
    final_signed: int
    include_control: bool
    note: str = ""
    steps: list[dict] = field(default_factory=list)
    edges: list[dict] = field(default_factory=list)
    warnings: list[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "target": self.target,
            "target_kind": self.target_kind,
            "final_value": self.final_value,
            "final_signed": self.final_signed,
            "final_hex": f"0x{self.final_value & 0xFFFFFFFF:08x}",
            "include_control": self.include_control,
            "note": self.note,
            "steps": self.steps,
            "edges": self.edges,
            "warnings": self.warnings,
        }


def _build_cfg(sim: SimulationResult) -> tuple[dict[int, set[int]], set[int]]:
    """Build successor sets for every instruction PC and find exit (halt) PCs."""
    pcs = set(sim.program_memory.keys())
    succ: dict[int, set[int]] = {pc: set() for pc in pcs}
    exits: set[int] = set()

    for pc, binary in sim.program_memory.items():
        if binary == VIRTUAL_HALT:
            exits.add(pc)
            continue

        decoded = sim.decoded_program[pc]
        inst_type = decoded["type"]
        if inst_type == "B":
            if pc + 4 in pcs:
                succ[pc].add(pc + 4)
            target = (pc + decoded["imm"]) & 0xFFFFFFFF
            if target in pcs:
                succ[pc].add(target)
        elif inst_type == "J":
            target = (pc + decoded["imm"]) & 0xFFFFFFFF
            if target in pcs:
                succ[pc].add(target)
        elif decoded["op"] == "jalr":
            # Indirect jump target is only known dynamically; treat as exit here.
            exits.add(pc)
        else:
            if pc + 4 in pcs:
                succ[pc].add(pc + 4)
            else:
                exits.add(pc)

    if not exits and pcs:
        exits.add(max(pcs))
    return succ, exits


def _compute_ipdom(succ: dict[int, set[int]], exits: set[int]) -> dict[int, int | None]:
    """Compute the immediate post-dominator (rejoin PC) of each node in the CFG.

    Plain-English meaning:
        `ipdom[branch]` is the first instruction PC where BOTH the taken and
        not-taken paths are guaranteed to meet back up.
    """
    nodes = set(succ.keys())
    if not nodes:
        return {}

    pdom: dict[int, set[int]] = {}
    for n in nodes:
        pdom[n] = {n} if n in exits else set(nodes)

    changed = True
    while changed:
        changed = False
        for n in nodes:
            if n in exits:
                continue
            valid_succs = [s for s in succ[n] if s in pdom]
            if not valid_succs:
                continue
            inter = set.intersection(*(pdom[s] for s in valid_succs))
            new_set = {n} | inter
            if new_set != pdom[n]:
                pdom[n] = new_set
                changed = True

    # The immediate post-dominator is the strict post-dominator closest to n
    # (i.e. post-dominated by all other strict post-dominators of n).
    ipdom: dict[int, int | None] = {}
    for n in nodes:
        strict = pdom[n] - {n}
        if not strict:
            ipdom[n] = None
            continue
        chosen = None
        for cand in strict:
            # cand is closest if no other strict post-dominator is post-dominated by cand
            if all(other == cand or cand not in pdom[other] for other in strict):
                chosen = cand
                break
        ipdom[n] = chosen
    return ipdom


def _build_dependency_graph(
    sim: SimulationResult,
    max_step: int,
) -> tuple[dict[int, list[tuple[int, str]]], dict[int, int | None], dict[int, int], dict[int, int]]:
    """Replay trace records up to `max_step` to build data & control dependency links.

    Returns:
        data_deps:    step -> [(producer_step, label), ...]
        control_dep:  step -> controlling_branch_step (or None)
        last_reg:     reg_index -> step that last wrote it
        last_mem:     memory_address -> step that last wrote it
    """
    succ, exits = _build_cfg(sim)
    ipdom = _compute_ipdom(succ, exits)

    data_deps: dict[int, list[tuple[int, str]]] = {}
    control_dep: dict[int, int | None] = {}
    last_reg: dict[int, int] = {}
    last_mem: dict[int, int] = {}

    # Stack of active conditional branches: (branch_step, branch_pc, rejoin_pc)
    ctrl_stack: list[tuple[int, int, int | None]] = []

    for rec in sim.trace:
        if rec.step > max_step or rec.is_halt:
            break

        # Pop branches once control flow rejoins at their immediate post-dominator.
        while ctrl_stack and ctrl_stack[-1][2] == rec.pc:
            ctrl_stack.pop()

        # The top of the stack is the branch that decided this instruction ran.
        control_dep[rec.step] = ctrl_stack[-1][0] if ctrl_stack else None

        # Collect data dependencies for all source registers (and memory for lw).
        deps: list[tuple[int, str]] = []
        for r in rec.read_regs:
            if r != 0 and r in last_reg:
                deps.append((last_reg[r], reg_name(r)))
        if rec.read_mem is not None and rec.read_mem in last_mem:
            deps.append((last_mem[rec.read_mem], f"mem[0x{rec.read_mem:08x}]"))
        data_deps[rec.step] = deps

        # Record writes produced by this step.
        if rec.written_reg is not None and rec.written_reg != 0:
            last_reg[rec.written_reg] = rec.step
        if rec.written_mem is not None:
            last_mem[rec.written_mem] = rec.step

        # Conditional branches govern subsequent instructions until rejoin_pc.
        if rec.inst_type == "B" and rec.branch_taken is not None:
            rejoin = ipdom.get(rec.pc)
            # In a loop, refresh the latest decision for the same branch rather
            # than growing the stack once per iteration.
            if ctrl_stack and ctrl_stack[-1][1] == rec.pc and ctrl_stack[-1][2] == rejoin:
                ctrl_stack[-1] = (rec.step, rec.pc, rejoin)
            else:
                ctrl_stack.append((rec.step, rec.pc, rejoin))

    return data_deps, control_dep, last_reg, last_mem


def _walk_slice(
    sim: SimulationResult,
    start_step: int,
    data_deps: dict[int, list[tuple[int, str]]],
    control_dep: dict[int, int | None],
    include_control: bool,
) -> tuple[list[dict], list[dict], list[dict]]:
    """Walk backward from `start_step` collecting all contributing steps and edges."""
    by_step: dict[int, StepRecord] = {r.step: r for r in sim.trace}
    visited: set[int] = set()
    queue: deque[int] = deque([start_step])
    edges: list[dict] = []
    seen_edges: set[tuple[int, int, str, str]] = set()
    reasons_by_step: dict[int, list[str]] = {}

    while queue:
        cur = queue.popleft()
        if cur in visited or cur not in by_step:
            continue
        visited.add(cur)

        for prod, label in data_deps.get(cur, []):
            key = (prod, cur, "data", label)
            if key not in seen_edges:
                seen_edges.add(key)
                edges.append({"from_step": prod, "to_step": cur, "kind": "data", "label": label})
            reasons_by_step.setdefault(cur, []).append(
                f"reads {label} written on line {by_step[prod].line_no}"
            )
            if prod not in visited:
                queue.append(prod)

        if include_control:
            ctrl = control_dep.get(cur)
            if ctrl is not None and ctrl in by_step:
                key = (ctrl, cur, "control", "branch")
                if key not in seen_edges:
                    seen_edges.add(key)
                    edges.append({"from_step": ctrl, "to_step": cur, "kind": "control", "label": "branch"})
                branch_rec = by_step[ctrl]
                reasons_by_step.setdefault(cur, []).append(
                    f"controlled by branch on line {branch_rec.line_no} ({branch_rec.branch_detail})"
                )
                if ctrl not in visited:
                    queue.append(ctrl)

    ordered_steps = sorted(visited)
    nodes: list[dict] = []
    warn_by_step: dict[int, list[dict]] = {}
    for w in sim.warnings:
        warn_by_step.setdefault(w.get("step", -1), []).append(w)

    slice_warnings: list[dict] = []
    for s in ordered_steps:
        rec = by_step[s]
        step_warns = warn_by_step.get(s, [])
        slice_warnings.extend(step_warns)

        writes = None
        if rec.written_reg is not None and rec.written_value is not None:
            writes = f"{reg_name(rec.written_reg)} = {to_signed32(rec.written_value)} (0x{rec.written_value:08x})"
        elif rec.written_mem is not None and rec.written_value is not None:
            writes = f"mem[0x{rec.written_mem:08x}] = {to_signed32(rec.written_value)} (0x{rec.written_value:08x})"

        reads = [
            f"{reg_name(r)}={to_signed32(rec.reg_values_before.get(r, 0))}"
            for r in rec.read_regs
        ]
        if rec.read_mem is not None:
            reads.append(f"mem[0x{rec.read_mem:08x}]")

        nodes.append({
            "step": rec.step,
            "line_no": rec.line_no,
            "pc": f"0x{rec.pc:08x}",
            "source": rec.source,
            "op": rec.op,
            "inst_type": rec.inst_type,
            "reads": reads,
            "writes": writes,
            "branch_taken": rec.branch_taken,
            "branch_detail": rec.branch_detail,
            "reasons": reasons_by_step.get(s, []),
            "warnings": [w["message"] for w in step_warns],
        })

    return nodes, edges, slice_warnings


def _resolve_max_step(sim: SimulationResult, at_step: int | None) -> int:
    if not sim.trace:
        return -1
    if at_step is None:
        return sim.trace[-1].step
    return max(-1, min(at_step, sim.trace[-1].step))


def slice_register(
    sim: SimulationResult,
    reg: str | int,
    at_step: int | None = None,
    include_control: bool = True,
) -> SliceResult:
    """Explain how a register got its value (at the end or at `at_step`)."""
    reg_idx = parse_reg(reg) if isinstance(reg, str) else reg
    name = reg_name(reg_idx)
    max_step = _resolve_max_step(sim, at_step)

    if reg_idx == 0:
        return SliceResult(
            target=name,
            target_kind="register",
            final_value=0,
            final_signed=0,
            include_control=include_control,
            note="zero (x0) is hard-wired to 0 in RV32I; writes to it are ignored.",
        )

    data_deps, control_dep, last_reg, _ = _build_dependency_graph(sim, max_step)
    if reg_idx not in last_reg:
        init_val = INITIAL_SP if reg_idx == 2 else 0
        note = (
            f"sp (x2) still holds its initial stack pointer value (0x{INITIAL_SP:08x})."
            if reg_idx == 2
            else f"{name} was never written before this point, so it still holds its initial value (0)."
        )
        return SliceResult(
            target=name,
            target_kind="register",
            final_value=init_val,
            final_signed=to_signed32(init_val),
            include_control=include_control,
            note=note,
        )

    producer = last_reg[reg_idx]
    prod_rec = next(r for r in sim.trace if r.step == producer)
    final_val = prod_rec.written_value or 0
    nodes, edges, warnings = _walk_slice(sim, producer, data_deps, control_dep, include_control)

    return SliceResult(
        target=name,
        target_kind="register",
        final_value=final_val,
        final_signed=to_signed32(final_val),
        include_control=include_control,
        steps=nodes,
        edges=edges,
        warnings=warnings,
    )


def slice_memory(
    sim: SimulationResult,
    address: int,
    at_step: int | None = None,
    include_control: bool = True,
) -> SliceResult:
    """Explain how a word-aligned memory address got its value."""
    addr = address & 0xFFFFFFFF
    target_str = f"0x{addr:08x}"
    max_step = _resolve_max_step(sim, at_step)
    data_deps, control_dep, _, last_mem = _build_dependency_graph(sim, max_step)

    if addr not in last_mem:
        return SliceResult(
            target=target_str,
            target_kind="memory",
            final_value=0,
            final_signed=0,
            include_control=include_control,
            note=f"Memory address {target_str} was never written by sw, so it still holds 0.",
        )

    producer = last_mem[addr]
    prod_rec = next(r for r in sim.trace if r.step == producer)
    final_val = prod_rec.written_value or 0
    nodes, edges, warnings = _walk_slice(sim, producer, data_deps, control_dep, include_control)

    return SliceResult(
        target=target_str,
        target_kind="memory",
        final_value=final_val,
        final_signed=to_signed32(final_val),
        include_control=include_control,
        steps=nodes,
        edges=edges,
        warnings=warnings,
    )


def explain(
    source: str,
    target: str,
    include_control: bool = True,
    at_step: int | None = None,
    max_steps: int = 10_000,
) -> SliceResult:
    """One-call helper: assemble, simulate, and slice a register or memory address."""
    asm_res = assemble(source)
    if not asm_res.ok:
        raise ValueError(
            "Assembly failed: " + "; ".join(f"Line {e['line']}: {e['message']}" for e in asm_res.errors)
        )
    sim_res = simulate(
        asm_res.binary,
        pc_to_line=asm_res.pc_to_line,
        pc_to_source=asm_res.pc_to_source,
        max_steps=max_steps,
    )
    if target.strip().lower().startswith("0x"):
        return slice_memory(sim_res, int(target, 16), at_step=at_step, include_control=include_control)
    return slice_register(sim_res, target, at_step=at_step, include_control=include_control)
