import React from "react";

const COMMON_TARGETS = ["a0", "a1", "t0", "t1", "s0", "s1", "sp", "ra", "0x00010000"];

export default function SlicePanel({
  target,
  onTargetChange,
  onExplain,
  includeControl,
  onToggleControl,
  sliceData,
  onJumpToLine,
  loading,
}) {
  const handleSubmit = (e) => {
    e.preventDefault();
    onExplain(target, includeControl);
  };

  return (
    <div className="panel">
      <form className="slice-controls" onSubmit={handleSubmit}>
        <label className="field-label" htmlFor="target-input">
          Why did this register or address get its value?
        </label>
        <div className="slice-row">
          <input
            id="target-input"
            className="text-input"
            value={target}
            onChange={(e) => onTargetChange(e.target.value)}
            placeholder="e.g. a0, s1, or 0x00010000"
          />
          <button type="submit" className="btn btn-primary" disabled={loading}>
            Explain
          </button>
        </div>
        <div className="quick-chips">
          {COMMON_TARGETS.map((t) => (
            <button
              key={t}
              type="button"
              className={`chip ${target === t ? "chip-active" : ""}`}
              onClick={() => {
                onTargetChange(t);
                onExplain(t, includeControl);
              }}
            >
              {t}
            </button>
          ))}
        </div>
        <label className="checkbox-row">
          <input
            type="checkbox"
            checked={includeControl}
            onChange={(e) => {
              onToggleControl(e.target.checked);
              onExplain(target, e.target.checked);
            }}
          />
          Include branches that decided which code ran (control dependencies)
        </label>
      </form>

      {sliceData && (
        <div className="slice-result">
          <div className="slice-summary">
            <span className="mono strong">{sliceData.target}</span>
            <span className="muted"> = </span>
            <span className="mono value-big">{sliceData.final_signed}</span>
            <span className="mono muted small">
              {" "}
              (unsigned {sliceData.final_value}, {sliceData.final_hex})
            </span>
          </div>

          {sliceData.note && <div className="empty-note">{sliceData.note}</div>}

          {sliceData.steps && sliceData.steps.length > 0 && (
            <ol className="slice-chain">
              {sliceData.steps.map((node) => {
                const isBranch = node.inst_type === "B";
                return (
                  <li
                    key={node.step}
                    className={`slice-node ${isBranch ? "node-branch" : "node-data"}`}
                    onClick={() => onJumpToLine(node.line_no)}
                    title="Click to jump to this line in the editor"
                  >
                    <div className="node-header">
                      <span className={`badge ${isBranch ? "badge-branch" : "badge-data"}`}>
                        {isBranch ? "branch" : "data"}
                      </span>
                      <span className="mono muted small">
                        step {node.step} · line {node.line_no} · {node.pc}
                      </span>
                    </div>
                    <div className="node-code mono">{node.source}</div>
                    {node.branch_detail && (
                      <div className="node-detail branch-text">{node.branch_detail}</div>
                    )}
                    {!node.branch_detail && node.writes && (
                      <div className="node-detail mono">{node.writes}</div>
                    )}
                    {node.reasons && node.reasons.length > 0 && (
                      <div className="node-reasons">
                        {node.reasons.map((r, i) => (
                          <span key={i} className="reason-pill">
                            {r}
                          </span>
                        ))}
                      </div>
                    )}
                    {node.warnings &&
                      node.warnings.map((w, i) => (
                        <div key={i} className="node-warning">
                          Warning: {w}
                        </div>
                      ))}
                  </li>
                );
              })}
            </ol>
          )}
        </div>
      )}
    </div>
  );
}
