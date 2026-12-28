import React, { useCallback, useEffect, useMemo, useState } from "react";
import { EXAMPLES } from "./examples.js";
import { explainTarget, initPyodide, runProgram } from "./pyodideClient.js";
import MonacoAsmEditor from "./components/MonacoAsmEditor.jsx";
import SlicePanel from "./components/SlicePanel.jsx";
import RegistersPanel from "./components/RegistersPanel.jsx";
import MemoryPanel from "./components/MemoryPanel.jsx";
import BitfieldPanel from "./components/BitfieldPanel.jsx";

export default function App() {
  const [exampleId, setExampleId] = useState(EXAMPLES[0].id);
  const [code, setCode] = useState(EXAMPLES[0].code);
  const [target, setTarget] = useState(EXAMPLES[0].defaultTarget);
  const [includeControl, setIncludeControl] = useState(true);
  const [activeTab, setActiveTab] = useState("slice");

  const [pyStatus, setPyStatus] = useState("loading"); // loading | ready | error
  const [statusError, setStatusError] = useState("");
  const [busy, setBusy] = useState(false);

  const [runResult, setRunResult] = useState(null);
  const [sliceData, setSliceData] = useState(null);
  const [errors, setErrors] = useState([]);
  const [focusLine, setFocusLine] = useState(null);

  const execute = useCallback(
    async (src, regTarget, withCtrl) => {
      setBusy(true);
      setErrors([]);
      try {
        const res = await runProgram(src);
        setRunResult(res);
        if (!res.ok) {
          setSliceData(null);
          setErrors(res.errors || []);
          return;
        }
        const ex = await explainTarget(src, regTarget, withCtrl);
        if (ex.ok) {
          setSliceData(ex.slice);
        } else {
          setSliceData(null);
          setErrors(ex.errors || []);
        }
      } catch (err) {
        setErrors([{ line: 1, message: err.message }]);
      } finally {
        setBusy(false);
      }
    },
    []
  );

  const handleExplainOnly = useCallback(
    async (regTarget, withCtrl) => {
      if (!regTarget.trim()) return;
      setBusy(true);
      try {
        const ex = await explainTarget(code, regTarget, withCtrl);
        if (ex.ok) {
          setSliceData(ex.slice);
          setErrors([]);
        } else {
          setSliceData(null);
          setErrors(ex.errors || []);
        }
      } catch (err) {
        setErrors([{ line: 1, message: err.message }]);
      } finally {
        setBusy(false);
      }
    },
    [code]
  );

  // Boot Pyodide once and automatically run the starter example.
  useEffect(() => {
    let cancelled = false;
    initPyodide()
      .then(() => {
        if (cancelled) return;
        setPyStatus("ready");
        execute(EXAMPLES[0].code, EXAMPLES[0].defaultTarget, true);
      })
      .catch((err) => {
        if (cancelled) return;
        setPyStatus("error");
        setStatusError(err.message);
      });
    return () => {
      cancelled = true;
    };
  }, [execute]);

  const handleExampleChange = (id) => {
    const picked = EXAMPLES.find((e) => e.id === id);
    if (!picked) return;
    setExampleId(id);
    setCode(picked.code);
    setTarget(picked.defaultTarget);
    if (pyStatus === "ready") {
      execute(picked.code, picked.defaultTarget, includeControl);
    }
  };

  const { sliceLines, branchLines } = useMemo(() => {
    if (!sliceData || !sliceData.steps) return { sliceLines: [], branchLines: [] };
    const sLines = [];
    const bLines = [];
    for (const node of sliceData.steps) {
      sLines.push(node.line_no);
      if (node.inst_type === "B") bLines.push(node.line_no);
    }
    return { sliceLines: sLines, branchLines: bLines };
  }, [sliceData]);

  const warnings = runResult?.warnings || [];

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">
          <span className="brand-mark">rvslice</span>
          <span className="brand-sub">RV32I Dynamic-Slicing Debugger</span>
        </div>

        <div className="controls">
          <select
            className="select"
            value={exampleId}
            onChange={(e) => handleExampleChange(e.target.value)}
            aria-label="Load example program"
          >
            {EXAMPLES.map((ex) => (
              <option key={ex.id} value={ex.id}>
                {ex.label}
              </option>
            ))}
          </select>

          <button
            className="btn btn-primary"
            disabled={pyStatus !== "ready" || busy}
            onClick={() => execute(code, target, includeControl)}
          >
            {busy ? "Running..." : "Run & Trace"}
          </button>

          <span className={`pill pill-${pyStatus}`}>
            {pyStatus === "loading" && "Loading Python (Pyodide)..."}
            {pyStatus === "ready" && "Python ready in browser"}
            {pyStatus === "error" && "Pyodide error"}
          </span>
        </div>
      </header>

      {pyStatus === "error" && (
        <div className="banner banner-error">
          Failed to start Pyodide: {statusError}
        </div>
      )}

      <main className="workspace">
        <section className="editor-pane">
          <div className="pane-header">
            <span>Assembly Source (RV32I)</span>
            <div className="legend">
              <span className="legend-dot dot-data">data slice</span>
              <span className="legend-dot dot-branch">branch reason</span>
            </div>
          </div>
          <div className="editor-wrap">
            <MonacoAsmEditor
              value={code}
              onChange={setCode}
              sliceLines={sliceLines}
              branchLines={branchLines}
              errors={errors}
              focusLine={focusLine}
            />
          </div>
          <div className="diagnostics">
            {errors.length > 0 && (
              <div className="diag-block diag-error">
                <strong>Errors ({errors.length}):</strong>
                {errors.map((e, i) => (
                  <button
                    key={i}
                    type="button"
                    className="diag-item"
                    onClick={() => setFocusLine(e.line)}
                  >
                    Line {e.line}: {e.message}
                  </button>
                ))}
              </div>
            )}
            {errors.length === 0 && warnings.length > 0 && (
              <div className="diag-block diag-warn">
                <strong>Warnings ({warnings.length}):</strong>
                {warnings.map((w, i) => (
                  <button
                    key={i}
                    type="button"
                    className="diag-item"
                    onClick={() => setFocusLine(w.line)}
                  >
                    Line {w.line}: {w.message}
                  </button>
                ))}
              </div>
            )}
            {errors.length === 0 && warnings.length === 0 && runResult?.ok && (
              <div className="diag-block diag-ok">
                Ran {runResult.step_count} step(s) · Halted cleanly · No warnings
              </div>
            )}
          </div>
        </section>

        <section className="inspector-pane">
          <div className="tabs">
            {[
              { id: "slice", label: "Why? (Slice)" },
              { id: "regs", label: "Registers" },
              { id: "mem", label: "Memory" },
              { id: "bits", label: "Bitfields" },
            ].map((t) => (
              <button
                key={t.id}
                type="button"
                className={`tab ${activeTab === t.id ? "tab-active" : ""}`}
                onClick={() => setActiveTab(t.id)}
              >
                {t.label}
              </button>
            ))}
          </div>

          <div className="tab-body">
            {activeTab === "slice" && (
              <SlicePanel
                target={target}
                onTargetChange={setTarget}
                onExplain={handleExplainOnly}
                includeControl={includeControl}
                onToggleControl={setIncludeControl}
                sliceData={sliceData}
                onJumpToLine={setFocusLine}
                loading={busy || pyStatus !== "ready"}
              />
            )}
            {activeTab === "regs" && (
              <RegistersPanel
                registers={runResult?.registers || []}
                activeTarget={target}
                onSelectRegister={(abi) => {
                  setTarget(abi);
                  setActiveTab("slice");
                  handleExplainOnly(abi, includeControl);
                }}
              />
            )}
            {activeTab === "mem" && (
              <MemoryPanel
                dataMemory={runResult?.data_memory || []}
                stackMemory={runResult?.stack_memory || []}
                onSelectAddress={(addr) => {
                  setTarget(addr);
                  setActiveTab("slice");
                  handleExplainOnly(addr, includeControl);
                }}
              />
            )}
            {activeTab === "bits" && (
              <BitfieldPanel
                instructions={runResult?.instructions || []}
                onJumpToLine={setFocusLine}
              />
            )}
          </div>
        </section>
      </main>
    </div>
  );
}
