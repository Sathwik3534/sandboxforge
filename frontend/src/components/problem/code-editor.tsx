"use client";

import Editor, { type Monaco, type OnMount, loader } from "@monaco-editor/react";
import { useEffect, useRef } from "react";
import { useTheme } from "@/components/theme-provider";

// Pin Monaco to an exact CDN version (allowed by our CSP). Lazy: only problem
// & playground pages ever load it.
loader.config({ paths: { vs: "https://cdn.jsdelivr.net/npm/monaco-editor@0.52.2/min/vs" } });

type Editor = Parameters<OnMount>[0];

function defineThemes(monaco: Monaco) {
  monaco.editor.defineTheme("sf-dark", {
    base: "vs-dark",
    inherit: true,
    rules: [
      { token: "comment", foreground: "6b6b80", fontStyle: "italic" },
      { token: "keyword", foreground: "ffffff", fontStyle: "bold" },
      { token: "string", foreground: "3dff9e" },
      { token: "number", foreground: "ffd23f" },
      { token: "type", foreground: "b4b4ac" },
      { token: "identifier.function", foreground: "b4b4ac" },
      { token: "delimiter", foreground: "a3a3b2" },
    ],
    colors: {
      focusBorder: "#00000000", // .gradient-ring already marks editor focus
      "editor.background": "#00000000",
      "editor.foreground": "#eeeef2",
      "editorLineNumber.foreground": "#4a4a5a",
      "editorLineNumber.activeForeground": "#00f0ff",
      "editor.lineHighlightBackground": "#ffffff08",
      "editor.lineHighlightBorder": "#00000000",
      "editor.selectionBackground": "#00f0ff40",
      "editor.inactiveSelectionBackground": "#00f0ff20",
      "editorCursor.foreground": "#00f0ff",
      "editorIndentGuide.background1": "#ffffff0d",
      "editorIndentGuide.activeBackground1": "#ffffff26",
      "editorBracketMatch.border": "#00f0ff80",
      "editorBracketMatch.background": "#00f0ff14",
      "scrollbarSlider.background": "#ffffff14",
      "scrollbarSlider.hoverBackground": "#ffffff24",
      "editorWidget.background": "#070d17",
      "editorSuggestWidget.background": "#070d17",
      "editorSuggestWidget.border": "#ffffff14",
      "editorSuggestWidget.selectedBackground": "#00f0ff30",
    },
  });
  monaco.editor.defineTheme("sf-light", {
    base: "vs",
    inherit: true,
    rules: [
      { token: "comment", foreground: "8a8a99", fontStyle: "italic" },
      { token: "keyword", foreground: "000000" },
      { token: "string", foreground: "00603a" },
      { token: "number", foreground: "6e4b00" },
      { token: "type", foreground: "33332f" },
    ],
    colors: {
      focusBorder: "#00000000",
      "editor.background": "#00000000",
      "editorLineNumber.foreground": "#b4b4c2",
      "editorLineNumber.activeForeground": "#000000",
      "editor.lineHighlightBackground": "#0a0a1e08",
      "editor.lineHighlightBorder": "#00000000",
      "editor.selectionBackground": "#0047d630",
      "editorCursor.foreground": "#000000",
    },
  });
}

export function CodeEditor({
  value,
  onChange,
  language,
  vim,
  onRun,
  onSubmit,
  height = "100%",
  ariaLabel = "Code editor",
}: {
  value: string;
  onChange: (v: string) => void;
  language: string;
  vim: boolean;
  onRun?: () => void;
  onSubmit?: () => void;
  height?: string;
  ariaLabel?: string;
}) {
  const { theme } = useTheme();
  const editorRef = useRef<Editor | null>(null);
  const vimRef = useRef<{ dispose: () => void } | null>(null);
  const statusRef = useRef<HTMLDivElement>(null);
  const handlers = useRef({ onRun, onSubmit });
  handlers.current = { onRun, onSubmit };

  const onMount: OnMount = (editor, monaco) => {
    editorRef.current = editor;
    // Ctrl/Cmd+Enter = submit, Ctrl/Cmd+' = run samples
    editor.addCommand(monaco.KeyMod.CtrlCmd | monaco.KeyCode.Enter, () => handlers.current.onSubmit?.());
    editor.addCommand(monaco.KeyMod.CtrlCmd | monaco.KeyCode.Quote, () => handlers.current.onRun?.());
    if (vim) void enableVim();
  };

  async function enableVim() {
    if (!editorRef.current || !statusRef.current || vimRef.current) return;
    const { initVimMode } = await import("monaco-vim");
    vimRef.current = initVimMode(editorRef.current, statusRef.current);
  }

  useEffect(() => {
    if (vim) void enableVim();
    else {
      vimRef.current?.dispose();
      vimRef.current = null;
    }
  }, [vim]);

  return (
    <div className="flex h-full flex-col">
      <div className="min-h-0 flex-1">
        <Editor
          height={height}
          language={language}
          value={value}
          onChange={(v) => onChange(v ?? "")}
          beforeMount={defineThemes}
          onMount={onMount}
          theme={theme === "dark" ? "sf-dark" : "sf-light"}
          loading={<div className="skeleton m-4 h-[60%] w-[calc(100%-2rem)] rounded-lg" />}
          options={{
            fontFamily: "var(--font-jetbrains), JetBrains Mono, monospace",
            fontLigatures: true,
            fontSize: 14,
            lineHeight: 22,
            minimap: { enabled: false },
            scrollBeyondLastLine: false,
            smoothScrolling: true,
            cursorSmoothCaretAnimation: "on",
            cursorBlinking: "smooth",
            padding: { top: 14, bottom: 14 },
            renderLineHighlight: "all",
            bracketPairColorization: { enabled: true },
            guides: { bracketPairs: "active" },
            tabSize: 4,
            automaticLayout: true,
            ariaLabel,
            accessibilitySupport: "auto",
            scrollbar: { verticalScrollbarSize: 8, horizontalScrollbarSize: 8 },
          }}
        />
      </div>
      <div
        ref={statusRef}
        className={vim ? "border-t border-border bg-surface px-3 py-1 font-mono text-[11px] text-fg-subtle" : "hidden"}
        aria-live="polite"
      />
    </div>
  );
}
