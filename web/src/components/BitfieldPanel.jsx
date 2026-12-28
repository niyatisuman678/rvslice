import React from "react";

const FIELD_COLORS = ["bf-0", "bf-1", "bf-2", "bf-3", "bf-4", "bf-5", "bf-6", "bf-7"];

export default function BitfieldPanel({ instructions = [], onJumpToLine }) {
  if (instructions.length === 0) {
    return (
      <div className="panel">
        <div className="empty-note">Run a valid program to inspect its 32-bit instruction encodings.</div>
      </div>
    );
  }

  return (
    <div className="panel">
      <p className="muted small hint">
        Every RV32I instruction is exactly 32 bits. Click a row to jump to that source line.
      </p>
      <div className="bf-list">
        {instructions.map((inst) => (
          <div
            key={inst.pc}
            className="bf-card"
            onClick={() => onJumpToLine(inst.line_no)}
          >
            <div className="bf-head">
              <span className="mono strong">{inst.source}</span>
              <span className="mono muted small">
                {inst.type}-type · {inst.pc} · {inst.hex}
              </span>
            </div>
            <div className="bf-strip">
              {inst.fields.map((f, idx) => (
                <div
                  key={`${f.name}-${idx}`}
                  className={`bf-cell ${FIELD_COLORS[idx % FIELD_COLORS.length]}`}
                  style={{ flexGrow: f.bits.length }}
                  title={`${f.name} [${f.range}]: ${f.meaning}`}
                >
                  <div className="bf-name">{f.name}</div>
                  <div className="bf-bits mono">{f.bits}</div>
                  <div className="bf-meaning">{f.meaning}</div>
                </div>
              ))}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
