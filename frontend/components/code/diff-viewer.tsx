"use client";

import { useState } from "react";
import dynamic from "next/dynamic";
import { Check, Columns2, Copy, Rows3 } from "lucide-react";

import { Button } from "@/components/ui/button";

const MonacoDiffEditor = dynamic(
  () => import("@monaco-editor/react").then((m) => m.DiffEditor),
  {
    ssr: false,
    loading: () => (
      <div className="flex h-80 items-center justify-center rounded-md border border-border bg-background font-mono text-xs text-muted">
        Loading diff editor...
      </div>
    ),
  }
);

export function DiffViewer({
  filePath,
  language = "typescript",
  originalCode,
  suggestedCode,
  height = 360,
}: {
  filePath: string;
  language?: string;
  originalCode: string;
  suggestedCode: string;
  patchId: string;
  height?: number;
}) {
  const [sideBySide, setSideBySide] = useState(true);
  const [copied, setCopied] = useState(false);

  async function handleCopySuggested() {
    try {
      await navigator.clipboard.writeText(suggestedCode);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      setCopied(false);
    }
  }

  return (
    <div className="overflow-hidden rounded-lg border border-border bg-background">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border bg-surface px-3 py-2">
        <span className="truncate font-mono text-xs text-muted">{filePath}</span>
        <div className="flex flex-wrap items-center gap-1.5">
          <Button
            variant="outline"
            size="sm"
            onClick={() => setSideBySide((prev) => !prev)}
          >
            {sideBySide ? (
              <>
                <Rows3 className="h-3.5 w-3.5" />
                <span>Inline</span>
              </>
            ) : (
              <>
                <Columns2 className="h-3.5 w-3.5" />
                <span>Side-by-side</span>
              </>
            )}
          </Button>
          <Button variant="outline" size="sm" onClick={handleCopySuggested}>
            {copied ? (
              <>
                <Check className="h-3.5 w-3.5 text-verified" />
                <span className="text-verified">Copied</span>
              </>
            ) : (
              <>
                <Copy className="h-3.5 w-3.5" />
                <span>Copy fix</span>
              </>
            )}
          </Button>
        </div>
      </div>
      <MonacoDiffEditor
        height={height}
        language={language}
        theme="light"
        original={originalCode}
        modified={suggestedCode}
        options={{
          readOnly: true,
          renderSideBySide: sideBySide,
          minimap: { enabled: false },
          fontSize: 13,
          fontFamily: "var(--font-jetbrains-mono), monospace",
          scrollBeyondLastLine: false,
          automaticLayout: true,
        }}
      />
    </div>
  );
}
