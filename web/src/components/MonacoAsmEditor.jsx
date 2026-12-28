import React, { useEffect, useRef } from "react";
import Editor from "@monaco-editor/react";

const RV32I_LANG_ID = "rv32i";
let languageRegistered = false;

function registerRv32i(monaco) {
  if (languageRegistered) return;
  languageRegistered = true;

  monaco.languages.register({ id: RV32I_LANG_ID });
  monaco.languages.setMonarchTokensProvider(RV32I_LANG_ID, {
    tokenizer: {
      root: [
        [/#.*$/, "comment"],
        [/[A-Za-z_][A-Za-z0-9_]*:/, "type.identifier"],
        [
          /\b(add|sub|sll|slt|sltu|xor|srl|or|and|lw|addi|sltiu|jalr|sw|beq|bne|blt|bge|bltu|bgeu|lui|auipc|jal)\b/i,
          "keyword",
        ],
        [
          /\b(zero|ra|sp|gp|tp|fp|t[0-6]|s([0-9]|1[01])|a[0-7]|x([0-9]|[12][0-9]|3[01]))\b/i,
          "variable",
        ],
        [/-?0x[0-9a-fA-F]+/, "number.hex"],
        [/-?\d+/, "number"],
      ],
    },
  });
}

export default function MonacoAsmEditor({
  value,
  onChange,
  sliceLines = [],
  branchLines = [],
  errors = [],
  focusLine = null,
}) {
  const editorRef = useRef(null);
  const monacoRef = useRef(null);
  const decorationsRef = useRef([]);

  useEffect(() => {
    const editor = editorRef.current;
    const monaco = monacoRef.current;
    if (!editor || !monaco) return;

    const model = editor.getModel();
    if (!model) return;

    // Error squiggles in Monaco
    const markers = errors.map((e) => ({
      severity: monaco.MarkerSeverity.Error,
      message: e.message,
      startLineNumber: e.line || 1,
      startColumn: 1,
      endLineNumber: e.line || 1,
      endColumn: model.getLineMaxColumn(Math.min(e.line || 1, model.getLineCount())),
    }));
    monaco.editor.setModelMarkers(model, "rvslice", markers);

    // Slice line highlights (branch lines in amber, data lines in teal)
    const branchSet = new Set(branchLines);
    const dataOnly = [...new Set(sliceLines)].filter((ln) => !branchSet.has(ln));
    const uniqueBranch = [...branchSet];

    const newDecorations = [
      ...dataOnly.map((ln) => ({
        range: new monaco.Range(ln, 1, ln, 1),
        options: {
          isWholeLine: true,
          className: "rv-line-data",
          linesDecorationsClassName: "rv-gutter-data",
        },
      })),
      ...uniqueBranch.map((ln) => ({
        range: new monaco.Range(ln, 1, ln, 1),
        options: {
          isWholeLine: true,
          className: "rv-line-branch",
          linesDecorationsClassName: "rv-gutter-branch",
        },
      })),
    ];

    decorationsRef.current = editor.deltaDecorations(decorationsRef.current, newDecorations);
  }, [sliceLines, branchLines, errors, value]);

  useEffect(() => {
    if (!focusLine || !editorRef.current) return;
    editorRef.current.revealLineInCenter(focusLine);
    editorRef.current.setPosition({ lineNumber: focusLine, column: 1 });
  }, [focusLine]);

  return (
    <Editor
      height="100%"
      defaultLanguage={RV32I_LANG_ID}
      theme="vs-dark"
      value={value}
      onChange={(v) => onChange(v ?? "")}
      beforeMount={(monaco) => {
        registerRv32i(monaco);
      }}
      onMount={(editor, monaco) => {
        editorRef.current = editor;
        monacoRef.current = monaco;
      }}
      options={{
        minimap: { enabled: false },
        fontSize: 14,
        lineHeight: 22,
        fontFamily: "'JetBrains Mono', 'Cascadia Code', Consolas, monospace",
        scrollBeyondLastLine: false,
        automaticLayout: true,
        padding: { top: 12 },
        glyphMargin: true,
      }}
    />
  );
}
