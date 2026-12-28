import React from "react";

export default function RegistersPanel({ registers = [], activeTarget, onSelectRegister }) {
  return (
    <div className="panel">
      <p className="muted small hint">
        Click any register to trace why it ended up with that value.
      </p>
      <div className="reg-grid">
        {registers.map((r) => {
          const isActive = activeTarget === r.abi || activeTarget === `x${r.index}`;
          const nonZero = r.unsigned !== 0;
          return (
            <button
              key={r.index}
              type="button"
              className={`reg-card ${nonZero ? "reg-nonzero" : ""} ${isActive ? "reg-active" : ""}`}
              onClick={() => onSelectRegister(r.abi)}
            >
              <div className="reg-top">
                <span className="mono strong">{r.abi}</span>
                <span className="mono muted tiny">x{r.index}</span>
              </div>
              <div className="mono reg-val">{r.signed}</div>
              <div className="mono muted tiny">{r.hex}</div>
            </button>
          );
        })}
      </div>
    </div>
  );
}
