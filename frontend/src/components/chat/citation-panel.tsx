"use client";

import { BookOpenCheck, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { DocumentViewer } from "@/components/viewer/document-viewer";
import type { CitationItem } from "@/types/api";

interface CitationPanelProps {
  citations: CitationItem[];
  selectedCitation: CitationItem | null;
  onSelectCitation: (citation: CitationItem) => void;
  onClose: () => void;
}

export function CitationPanel({
  citations,
  selectedCitation,
  onSelectCitation,
  onClose,
}: CitationPanelProps) {
  const active = selectedCitation ?? citations[0] ?? null;

  return (
    <aside
      aria-label="Citation source inspector"
      className="flex h-full w-full flex-col border-l border-border bg-card lg:w-[420px] shrink-0"
    >
      <div className="flex items-center justify-between border-b border-border px-4 py-3">
        <div className="flex items-center gap-2 min-w-0">
          <BookOpenCheck className="h-4 w-4 shrink-0 text-accent" aria-hidden="true" />
          <div className="min-w-0">
            <h2 className="truncate text-sm font-semibold">
              {active ? active.document_name : "Verified Sources"}
            </h2>
            <p className="text-[11px] text-muted-foreground">
              {citations.length} verified {citations.length === 1 ? "citation" : "citations"}
            </p>
          </div>
        </div>
        <Button
          variant="ghost"
          size="icon"
          aria-label="Close citation panel"
          onClick={onClose}
        >
          <X className="h-4 w-4" />
        </Button>
      </div>

      <div className="flex-1 space-y-4 overflow-y-auto p-4">
        {citations.length > 1 ? (
          <div className="flex flex-wrap gap-1.5">
            {citations.map((item) => {
              const isCurrent = active?.id === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => onSelectCitation(item)}
                  className={`rounded-md border px-2.5 py-1 text-xs font-medium transition-colors ${
                    isCurrent
                      ? "border-accent bg-accent text-accent-foreground"
                      : "border-border bg-muted/40 text-muted-foreground hover:text-foreground"
                  }`}
                >
                  [{item.citation_index}] p.{item.page_number}
                </button>
              );
            })}
          </div>
        ) : null}

        {active ? (
          <DocumentViewer citation={active} />
        ) : (
          <p className="py-10 text-center text-xs text-muted-foreground">
            Click any inline citation badge [1] in an answer to inspect its exact source
            page and verified quote.
          </p>
        )}
      </div>
    </aside>
  );
}
