"""rvslice: Dynamic-slicing debugger for RV32I RISC-V assembly."""

from .assembler import (
    AssemblerError,
    AssemblyResult,
    assemble,
    assemble_lines,
)
from .disasm import decode_with_bitfields
from .simulator import (
    DATA_BASE,
    DATA_END,
    STACK_BASE,
    STACK_END,
    VIRTUAL_HALT,
    SimulatorError,
    SimulationResult,
    StepRecord,
    simulate,
)
from .slicer import SliceResult, explain, slice_register

__all__ = [
    "AssemblerError",
    "AssemblyResult",
    "DATA_BASE",
    "DATA_END",
    "STACK_BASE",
    "STACK_END",
    "SimulationResult",
    "SimulatorError",
    "SliceResult",
    "StepRecord",
    "VIRTUAL_HALT",
    "assemble",
    "assemble_lines",
    "decode_with_bitfields",
    "explain",
    "simulate",
    "slice_register",
]
