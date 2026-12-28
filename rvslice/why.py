"""Command-line interface for rvslice: `python -m rvslice.why <file.asm> <reg|0xADDR>`."""

from __future__ import annotations

import argparse
import json
import sys

from .assembler import assemble
from .simulator import SimulatorError, simulate
from .slicer import slice_memory, slice_register


def format_slice_text(result_dict: dict) -> str:
    """Format a SliceResult dictionary for clean terminal reading."""
    lines: list[str] = []
    header = (
        f"{result_dict['target']} = {result_dict['final_signed']} "
        f"(unsigned: {result_dict['final_value']}, hex: {result_dict['final_hex']})"
    )
    lines.append(header)

    if result_dict["note"]:
        lines.append(f"  {result_dict['note']}")
        return "\n".join(lines)

    for node in result_dict["steps"]:
        extra = ""
        if node["branch_detail"]:
            extra = f"   [{node['branch_detail']}]"
        elif node["writes"]:
            extra = f"   [{node['writes']}]"
        lines.append(f"  step {node['step']:>2} | line {node['line_no']:>2}: {node['source']}{extra}")
        for msg in node["warnings"]:
            lines.append(f"           WARNING: {msg}")

    return "\n".join(lines)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="python -m rvslice.why",
        description="Explain why a RISC-V register (or memory address) ended up with its value.",
    )
    parser.add_argument("asm_file", help="Path to the RV32I .asm file")
    parser.add_argument("target", help="Register name (e.g. a0, t1, x10) or hex memory address (e.g. 0x00010000)")
    parser.add_argument("--no-control", action="store_true", help="Show data dependencies only (hide branch reasons)")
    parser.add_argument("--step", type=int, default=None, help="Explain value as of a specific execution step")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Print output as JSON")
    parser.add_argument("--warnings", action="store_true", help="Also list all warnings from the full run")
    args = parser.parse_args(argv)

    with open(args.asm_file, "r", encoding="utf-8") as f:
        source = f.read()

    asm_res = assemble(source)
    if not asm_res.ok:
        for err in asm_res.errors:
            print(f"Line {err['line']}: {err['message']}", file=sys.stderr)
        sys.exit(1)

    try:
        sim_res = simulate(
            asm_res.binary,
            pc_to_line=asm_res.pc_to_line,
            pc_to_source=asm_res.pc_to_source,
        )
    except SimulatorError as err:
        print(str(err), file=sys.stderr)
        sys.exit(1)

    try:
        if args.target.strip().lower().startswith("0x"):
            res = slice_memory(
                sim_res,
                int(args.target, 16),
                at_step=args.step,
                include_control=not args.no_control,
            )
        else:
            res = slice_register(
                sim_res,
                args.target,
                at_step=args.step,
                include_control=not args.no_control,
            )
    except ValueError as err:
        print(str(err), file=sys.stderr)
        sys.exit(1)

    data = res.to_dict()
    if args.as_json:
        if args.warnings:
            data["all_warnings"] = asm_res.warnings + sim_res.warnings
        print(json.dumps(data, indent=2))
        return

    print(format_slice_text(data))

    if args.warnings:
        all_warns = asm_res.warnings + sim_res.warnings
        if all_warns:
            print("\nAll warnings:")
            for w in all_warns:
                print(f"  line {w['line']}: {w['message']}")


if __name__ == "__main__":
    main()
