import fs from "node:fs";
import path from "node:path";
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

const PY_FILES = [
  "__init__.py",
  "assembler.py",
  "disasm.py",
  "simulator.py",
  "slicer.py",
  "bridge.py",
];

// Copies the real Python package into web/public/py/rvslice so Pyodide loads
// the exact same code that pytest tests — zero duplicated logic in JS.
function syncPythonPackage() {
  const srcDir = path.resolve(__dirname, "../rvslice");
  const outDir = path.resolve(__dirname, "public/py/rvslice");

  const copyAll = () => {
    fs.mkdirSync(outDir, { recursive: true });
    for (const file of PY_FILES) {
      fs.copyFileSync(path.join(srcDir, file), path.join(outDir, file));
    }
  };

  return {
    name: "sync-python-package",
    buildStart: copyAll,
    configureServer(server) {
      copyAll();
      server.watcher.add(srcDir);
      server.watcher.on("change", (changed) => {
        if (changed.startsWith(srcDir) && changed.endsWith(".py")) {
          copyAll();
        }
      });
    },
  };
}

export default defineConfig({
  base: process.env.VITE_BASE_PATH || "/",
  plugins: [react(), syncPythonPackage()],
});
