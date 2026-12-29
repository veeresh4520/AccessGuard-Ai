"use client";

import { useState } from "react";
import dynamic from "next/dynamic";
import { Check, Copy } from "lucide-react";

import { Button } from "@/components/ui/button";

const MonacoEditor = dynamic(() => import("@monaco-editor/react"), {
  ssr: false,
  loading: () => (
    <div className="flex h-64 items-center justify-center rounded-md border border-border bg-background font-mono text-xs text-muted">
      Loading code viewer...
    </div>
  ),
});

export function CodeViewer({
  code,
  language = "typescript",
  filePath,
  highlightStart,
  highlightEnd,
  height = 280,
}: {
  code: string;
  language?: string;
  filePath: string;
  highlightStart?: number;
  highlightEnd?: number;
  height?: number;
}) {
  const [copied, setCopied] = useState(false);

  async function handleCopy() {
    try {
      await navigator.clipboard.writeText(code);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      setCopied(false);
    }
  }

  return (
    <div className="overflow-hidden rounded-lg border border-border bg-background">
      <div className="flex items-center justify-between border-b border-border bg-surface px-3 py-2">
        <span className="truncate font-mono text-xs text-muted">{filePath}</span>
        <Button variant="ghost" size="sm" onClick={handleCopy}>
          {copied ? (
            <>
              <Check className="h-3.5 w-3.5 text-verified" />
              <span className="text-verified">Copied</span>
            </>
          ) : (
            <>
              <Copy className="h-3.5 w-3.5" />
              <span>Copy</span>
            </>
          )}
        </Button>
      </div>
      <MonacoEditor
        height={height}
        language={language}
        theme="light"
        value={code}
        options={{
          readOnly: true,
          minimap: { enabled: false },
          fontSize: 13,
          fontFamily: "var(--font-jetbrains-mono), monospace",
          lineNumbers: "on",
          scrollBeyondLastLine: false,
          wordWrap: "on",
          automaticLayout: true,
        }}
        onMount={(editor, monaco) => {
          if (highlightStart && highlightEnd) {
            editor.deltaDecorations(
              [],
              [
                {
                  range: new monaco.Range(highlightStart, 1, highlightEnd, 1),
                  options: {
                    isWholeLine: true,
                    className: "ag-error-line",
                  },
                },
              ]
            );
          }
        }}
      />
    </div>
  );
}
