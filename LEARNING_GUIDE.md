# Learning Guide: How `rvslice` Works (in Plain English)

This guide is for **you**—written without jargon so you can understand every part of the project, run experiments, and confidently explain it in interviews.

---

## 1. Big Picture: Plain Python vs. Libraries

People often think modern projects are magic. Here's the real split:

### Written in plain Python (no special libraries!)
- **`rvslice/assembler.py`** — turns text like `add a0, s1, s1` into a 32-bit string of `0`s and `1`s.
- **`rvslice/simulator.py`** — reads those 32-bit strings and executes them using a Python list of 32 numbers (`registers`) and two dictionaries (`stack_memory`, `data_memory`).
- **`rvslice/disasm.py`** — slices a 32-bit string into labeled chunks (`funct7`, `rs2`, `rs1`, `funct3`, `rd`, `opcode`).
- **`rvslice/slicer.py`** — keeps a notebook of *"which step last wrote each register/address?"* and walks backward from the register you ask about.
- **`rvslice/why.py`** — parses command-line arguments and prints the slice cleanly.
- **`rvslice/bridge.py`** — wraps the result as JSON text so the web UI can read it.

### Standard tools/libraries wrapped around it
| Tool | What it does in one sentence |
|---|---|
| **`pytest`** | Finds every `test_*.py` file and runs all `test_*()` functions to confirm nothing broke. |
| **GitHub Actions** | Free virtual machine on GitHub that runs `pytest` and builds `web/` every time you push. |
| **React** | JavaScript library that draws the tabs, register cards, and clickable slice list. |
| **Vite** | Fast dev server and bundler for React (also copies `rvslice/*.py` so the browser can load them). |
| **Monaco Editor** | The actual code editor component used inside VS Code. |
| **Pyodide** | CPython compiled to **WebAssembly** so the browser can run your real `.py` files with no server. |

---

## 2. Demystifying the 4 "Scary" Words

### A. "Two-Pass Assembler" (`assembler.py`)
Why two passes? Suppose line 2 says `beq t0, t1, Done`, and `Done:` isn't defined until line 8.
- **Pass 1 (`first_pass`):** Walk the file once *just* to write down every label's address (PC).
- **Pass 2 (`second_pass`):** Walk the file again and encode every instruction into 32 bits—now `Done`'s address is already known!

### B. "Dynamic Backward Slicing" (`slicer.py`)
Suppose `a0` is `10` at the end, and your program had 50 lines. You don't want to read all 50 lines.
- **Dynamic** = based on what *actually ran* (not just reading the code statically).
- **Backward** = start from the end (`a0`) and walk backward to its causes.
- **Data dependency:** `line 5: add a0, s1, s1` read `s1`, which was last written by `line 3: addi s1, zero, 5`. So line 5 depends on line 3. Same for memory: `lw` depends on the last `sw` to that exact address!

### C. "Control Dependency / CFG / Post-Dominator" (`slicer.py`)
Sometimes a register is wrong not because of bad math, but because **the wrong `if` branch ran** (like in `examples/branch_bug.asm`).
- **CFG (Control Flow Graph):** A map of *"from this instruction PC, which PCs could run next?"* (A branch has 2 next options: fall-through `pc + 4` or branch target `pc + imm`.)
- **Immediate post-dominator (`ipdom`):** Plain English: *"the first line where the `if` branch and the `else` branch meet back up."*
  - Until execution reaches that rejoin line, the branch is still **controlling** whether the current instruction runs!
- So during simulation, we keep a simple stack of active branches:
  1. When a branch runs, push it (along with its rejoin PC).
  2. When we reach the rejoin PC, pop it.
  3. Any instruction that runs while a branch is on top of the stack gets a **control dependency** edge pointing to that branch!

### D. "Pyodide / WebAssembly" (`web/src/pyodideClient.js`)
Normally, running Python from a website means paying for a backend server (Flask/FastAPI).
Pyodide compiles Python itself into WebAssembly, which Chrome/Firefox/Edge can run locally inside the tab.
So when you click **Run & Trace**, your browser literally executes `rvslice/assembler.py`, `simulator.py`, and `slicer.py` on your own laptop!

---

## 3. Suggested Hands-On Order to Learn This Repo

Don't try to read every file in one sitting. Read in this order:

1. **Run the examples** (5 min):
   ```bash
   python -m rvslice.why examples/basic_add.asm a0
   python -m rvslice.why examples/branch_bug.asm a0
   python -m rvslice.why examples/loop_sum.asm a0
   python -m rvslice.why examples/memory_chain.asm a0
   ```
2. **Check the 4 bug fixes** (10 min):
   Search for `BUG FIX` in `rvslice/assembler.py` and `rvslice/simulator.py`. Compare them with `tests/test_assembler.py` and `tests/test_simulator.py`.
3. **Trace `examples/branch_bug.asm` by hand** (10 min):
   Predict which branch is taken, then run `rvslice.why` with and without `--no-control` to see the difference.
4. **Read `rvslice/slicer.py` slowly** (15 min):
   Focus on `_build_dependency_graph` and `_walk_slice`—that's the heart of the debugger.
5. **Run the web UI** (5 min):
   ```bash
   cd web
   npm install
   npm run dev
   ```
   Open `branch_bug.asm`, click **Registers → a0**, and click **Bitfields** to see how `addi` and `bge` are packed into 32 bits.

---

## 4. Interview Questions You Should Practice

**Q1: Why build this on top of your coursework instead of just uploading the assignment?**
> "The coursework built a spec-compliant RV32I assembler and simulator. The real pain point I noticed while writing assembly was debugging wrong register values line-by-line. So I refactored the engine into a tested package, fixed four bugs, added dynamic backward slicing with branch tracking, and wrapped it in a zero-backend browser UI using Pyodide."

**Q2: How is this different from existing tools like RARS, Venus, or ARES?**
> "Those are great simulators, and ARES already offers reverse debugging and calling-convention checks. `rvslice` focuses specifically on *why a value is wrong* by computing the minimal dynamic slice—both data/memory provenance and the branch decisions that caused those instructions to run."

**Q3: How does your tracer handle `lw` and `sw`?**
> "During trace replay we maintain two maps: `last_reg[reg] -> step` and `last_mem[address] -> step`. When `sw` writes to `0x00010000`, we record that step in `last_mem`. When a later `lw` reads `0x00010000`, we add a data dependency edge from that `sw` step."

**Q4: How do you know which branch controlled an instruction?**
> "We build a CFG of instruction PCs and compute each node's immediate post-dominator—the first PC where both branch paths rejoin. During trace replay we maintain a stack of active branches and pop a branch once execution hits its rejoin PC. The top of the stack is the controlling branch."

**Q5: Why use Pyodide instead of a backend API or rewriting the simulator in JavaScript?**
> "Rewriting in JS would duplicate all the assembler/simulator logic and risk subtle bugs between the Python tests and the UI. A backend server adds hosting cost and latency for tiny stateless programs. Pyodide lets the browser run the exact same tested Python package statically, so it deploys free on GitHub Pages with no database."

**Q6: What was the trickiest bug you fixed from the original code?**
> "Two good ones: (1) `second_pass` lowercased every token, which broke capitalized labels like `Loop:`, and (2) the simulator caught every runtime exception with `DEBUG = False`, so invalid memory addresses exited quietly with code `0`."

**Q7: What are the current limitations / what would you add next?**
> "Right now `jalr` is treated conservatively in the CFG because its target is only known at runtime. Next steps could include better inter-procedural call/return handling, an 'expected vs. actual' diff mode, or reverse stepping."

---

## 5. Easy Resume Bullet Templates (Edit to Match What You Understand!)

Only put bullets on your resume that you can explain comfortably:

- **rvslice — RV32I Dynamic-Slicing Debugger** *(Python, pytest, React, Monaco, Pyodide, GitHub Actions)*
  - Refactored a Semester 2 RV32I assembler/simulator into a tested Python package, fixing label-casing, hex/label halt, and silent memory-fault bugs with regression tests in GitHub Actions CI.
  - Built a dynamic backward slicer tracing register, `lw`/`sw` memory, and CFG post-dominator branch dependencies, plus uninitialized-register diagnostics and a 32-bit instruction bitfield decoder.
  - Shipped a zero-backend browser UI using React, Monaco Editor, and Pyodide (WebAssembly) to run the exact Python engine client-side with interactive slice highlighting.
