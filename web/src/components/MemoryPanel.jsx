import React, { useState } from "react";

export default function MemoryPanel({ dataMemory = [], stackMemory = [], onSelectAddress }) {
  const [nonZeroOnly, setNonZeroOnly] = useState(true);

  const filterRows = (rows) => (nonZeroOnly ? rows.filter((r) => r.value !== 0) : rows);
  const dataRows = filterRows(dataMemory);
  const stackRows = filterRows(stackMemory);

  const renderTable = (title, rows) => (
    <div className="mem-section">
      <h3>{title}</h3>
      {rows.length === 0 ? (
        <div className="empty-note">All words are 0. Uncheck filter to see every slot.</div>
      ) : (
        <table className="data-table mono">
          <thead>
            <tr>
              <th>Address</th>
              <th>Signed</th>
              <th>Hex</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.address} className={row.value !== 0 ? "row-nonzero" : ""}>
                <td>{row.address}</td>
                <td>{row.signed}</td>
                <td>{row.hex}</td>
                <td>
                  <button
                    type="button"
                    className="link-btn"
                    onClick={() => onSelectAddress(row.address)}
                  >
                    Why?
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );

  return (
    <div className="panel">
      <label className="checkbox-row">
        <input
          type="checkbox"
          checked={nonZeroOnly}
          onChange={(e) => setNonZeroOnly(e.target.checked)}
        />
        Show non-zero addresses only
      </label>
      {renderTable("Data Memory (0x00010000 – 0x0001007C)", dataRows)}
      {renderTable("Stack Memory (0x00000100 – 0x0000017C)", stackRows)}
    </div>
  );
}
