# rvslice

A **"why is this value wrong?"** debugger for RV32I RISC-V assembly.

Pick a register (like `a0`) or a memory address (like `0x00010000`) after running a program, and `rvslice` traces backward to show **only the instructions that produced that value**—including the branches that decided which code ran—plus warnings for common mistakes like reading a register before setting it.

Runs both on the command line (pure Python) and **100% in the browser** via React, Monaco Editor, and Pyodide (WebAssembly)—no backend server and no database.

---

## Quick Example

Suppose you expect `a0` to stay `20`, but it becomes `100`:

```asm
addi t0, zero, 10
addi a0, zero, 20
bge  t0, t1, WrongPath
addi a0, zero, 50
beq  zero, zero, Done
WrongPath: addi a0, zero, 100
Done: beq zero, zero, Done
```

Run:

```bash
python -m rvslice.why examples/branch_bug.asm a0
```

Output:

```text
a0 = 100 (unsigned: 100, hex: 0x00000064)
  step  0 | line  4: addi t0, zero, 10   [t0 = 10 (0x0000000a)]
  step  2 | line  6: bge t0, t1, WrongPath   [bge t0, t1: 10 >= 0 (signed) -> TAKEN]
           WARNING: Register 't1' was read before being set (its value defaulted to 0).
  step  3 | line  9: WrongPath: addi a0, zero, 100   [a0 = 100 (0x00000064)]
```

Immediately you see the bug: `t1` was never set, so it defaulted to `0`, making `10 >= 0` true and sending execution down `WrongPath`.

---

## What It Does

- **RV32I Assembler (`rvslice/assembler.py`):** Two-pass assembler supporting R, I, S, B, U, and J instructions, labels (case-sensitive), `#` comments, decimal/hex immediates, line-to-PC mapping, and helpful warnings (e.g., writes to `zero`/`x0`).
- **RV32I Simulator (`rvslice/simulator.py`):** Executes the assembled 32-bit binary with explicit runtime errors (no silent failures on bad or unaligned memory addresses), infinite-loop protection (`max_steps`), and a full per-step execution trace.
- **Dynamic Backward Slicer (`rvslice/slicer.py`):**
  - **Data dependencies:** follows register writes (`rs1`, `rs2`) and memory stores (`sw` → `lw`).
  - **Control dependencies:** builds a small Control Flow Graph (CFG) and computes immediate post-dominators to find which branch decided whether an instruction executed—and reports the exact comparison values (`10 >= 0 -> TAKEN`).
  - **Diagnostics:** flags registers read before they were ever written.
- **Bitfield Inspector (`rvslice/disasm.py`):** Breaks every 32-bit instruction into its exact RV32I bit fields (`funct7`, `rs2`, `rs1`, `funct3`, `rd`, `opcode`, etc.).
- **CLI (`rvslice/why.py`):** Terminal explanations with `--no-control`, `--step N`, `--warnings`, and `--json`.
- **Browser UI (`web/`):** React + Monaco Editor + Pyodide runs the **exact same Python files** in your browser, with line highlighting for the active slice, clickable registers/memory, inline error squiggles, and a visual 32-bit instruction decoder.

---

## Honest Comparison With Existing Tools

`rvslice` does **not** claim to invent RISC-V debugging:
- **ARES** already includes reverse debugging and calling-convention checks.
- **RARS** and **Venus** are mature, widely used educational RV32I simulators.

What `rvslice` focuses on is **one specific student workflow**: answering *"why did this register/memory word end up with the wrong value?"* by automatically computing a dynamic backward slice (data + branch decisions) over the program you just ran, right inside the browser.

---

## Project Layout

```text
rvslice/
├── rvslice/              # Python package (plain Python, no heavy dependencies)
│   ├── __init__.py       # Public exports
│   ├── assembler.py      # Two-pass RV32I assembler (text -> 32-bit binary)
│   ├── simulator.py      # RV32I simulator (binary -> trace + final state)
│   ├── disasm.py         # 32-bit instruction decoder & bitfield breakdown
│   ├── slicer.py         # Dynamic backward slicer (data + control deps)
│   ├── why.py            # Command-line tool (`python -m rvslice.why`)
│   └── bridge.py         # Thin JSON wrapper called by the browser UI
├── examples/             # Four small programs to experiment with
├── tests/                # Pytest test suite + bug regression tests
├── web/                  # React + Vite + Monaco + Pyodide frontend
├── .github/workflows/    # GitHub Actions CI & GitHub Pages deploy
├── pyproject.toml        # Python packaging & pytest configuration
├── LEARNING_GUIDE.md     # Plain-English walkthrough & interview Q&A
└── README.md             # You are here
```

---

## Quickstart

### 1. Run the Python CLI (no extra libraries needed)

Requires Python 3.10+. From the outer `rvslice/` folder:

```bash
python -m rvslice.why examples/basic_add.asm a0
python -m rvslice.why examples/loop_sum.asm a0
python -m rvslice.why examples/branch_bug.asm a0 --warnings
python -m rvslice.why examples/memory_chain.asm 0x00010000
```

Hide branch reasons (data dependencies only):

```bash
python -m rvslice.why examples/branch_bug.asm a0 --no-control
```

### 2. Run the Tests

```bash
pip install -e . pytest
pytest
```

### 3. Run the Web UI Locally

Requires Node.js 18+ (internet needed the first time to download Pyodide from CDN):

```bash
cd web
npm install
npm run dev
```

Open the local URL printed by Vite (usually `http://localhost:5173`).
*(During dev and build, `web/vite.config.js` automatically copies `rvslice/*.py` into `web/public/py/rvslice/` so the browser always runs the real Python code—nothing is duplicated in JavaScript.)*

### 4. Deploy to GitHub Pages

1. Push this repo to GitHub.
2. Go to **Settings → Pages → Build and deployment → Source → GitHub Actions**.
3. Trigger the **Deploy Web UI to GitHub Pages** workflow (or push to `main`).

*(Note: Keep the repo **Private** until you've confirmed your course rules allow publishing coursework-derived code.)*

---

## Coursework Bugs Fixed

The base Semester 2 assembler and simulator had four known bugs—all four now have regression tests in `tests/`:

| Bug | Cause | Fix |
|---|---|---|
| Capital-letter labels (e.g. `Loop:`) failed | `second_pass` lowercased *all* tokens, turning `Loop` into `loop` | Only lowercase opcodes and registers; preserve label casing |
| `beq zero,zero,0x00000000` rejected as halt | Virtual halt check compared string `tokens[3] == "0"`, and encoders used `int(target)` (base-10 only) | Parse integers with `int(text, 0)` in encoders and halt check |
| Invalid memory addresses failed silently | `Simulator.py` caught `Exception` with `DEBUG = False` and returned cleanly | Raise `SimulatorError` with PC and line number; CLI exits with code `1` |
| Label used as halt target (e.g. `End: beq zero,zero,End`) rejected | Halt check ran *before* `first_pass` resolved labels | Run halt check *after* `first_pass` and check resolved offset `== 0` |

---

## Credits & Academic Integrity

- The base RV32I assembler and simulator started as a **Semester 2 Computer Organization team course project** (4-person team).
  - *Original team members:* [Add your name and teammates' names here before publishing]
- Built on top afterward: package refactoring, bug fixes, `pytest` suite, GitHub Actions CI, dynamic backward slicer (data + memory + CFG branch control dependencies), instruction bitfield inspector, and the React + Monaco + Pyodide web UI.
- **No course grader/test files (`automatedTesting/`) or assignment PDFs are included in this repository.**
- Please check your university/course policy before making this repository public.
