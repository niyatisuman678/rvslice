// Loads Pyodide from CDN once, copies rvslice/*.py into its virtual filesystem,
// and exposes simple JS functions calling rvslice.bridge.

const PYODIDE_CDN = "https://cdn.jsdelivr.net/pyodide/v0.27.5/full/pyodide.js";
const PY_FILES = [
  "__init__.py",
  "assembler.py",
  "disasm.py",
  "simulator.py",
  "slicer.py",
  "bridge.py",
];

let initPromise = null;
let pyodideInstance = null;

function loadScript(src) {
  return new Promise((resolve, reject) => {
    if (document.querySelector(`script[src="${src}"]`)) {
      resolve();
      return;
    }
    const script = document.createElement("script");
    script.src = src;
    script.async = true;
    script.onload = () => resolve();
    script.onerror = () => reject(new Error(`Failed to load ${src}`));
    document.head.appendChild(script);
  });
}

export async function initPyodide() {
  if (pyodideInstance) return pyodideInstance;
  if (initPromise) return initPromise;

  initPromise = (async () => {
    await loadScript(PYODIDE_CDN);
    const pyodide = await window.loadPyodide({
      indexURL: "https://cdn.jsdelivr.net/pyodide/v0.27.5/full/",
    });

    pyodide.FS.mkdirTree("/home/pyodide/rvslice");
    const base = import.meta.env.BASE_URL || "/";

    for (const name of PY_FILES) {
      const resp = await fetch(`${base}py/rvslice/${name}`);
      if (!resp.ok) {
        throw new Error(`Could not fetch Python module rvslice/${name} (${resp.status})`);
      }
      const text = await resp.text();
      pyodide.FS.writeFile(`/home/pyodide/rvslice/${name}`, text);
    }

    await pyodide.runPythonAsync(`
import sys
if "/home/pyodide" not in sys.path:
    sys.path.insert(0, "/home/pyodide")
from rvslice.bridge import run_program_json, explain_json
`);

    pyodideInstance = pyodide;
    return pyodide;
  })();

  return initPromise;
}

export async function runProgram(source) {
  const py = await initPyodide();
  py.globals.set("_rv_source", source);
  const raw = await py.runPythonAsync("run_program_json(_rv_source)");
  return JSON.parse(raw);
}

export async function explainTarget(source, target, includeControl = true) {
  const py = await initPyodide();
  py.globals.set("_rv_source", source);
  py.globals.set("_rv_target", target);
  py.globals.set("_rv_ctrl", Boolean(includeControl));
  const raw = await py.runPythonAsync("explain_json(_rv_source, _rv_target, _rv_ctrl)");
  return JSON.parse(raw);
}
