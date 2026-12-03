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
      className="flex h-full w-full shrink-0 flex-col overflow-hidden border-l border-border/75 bg-card md:rounded-3xl md:border lg:w-[430px] shadow-[0_1px_3px_rgba(15,23,42,0.04)] dark:shadow-none"
    >
      <div className="flex items-center justify-between border-b border-border/70 px-4 py-3.5">
        <div className="flex min-w-0 items-center gap-2.5">
          <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-accent/12 text-accent">
            <BookOpenCheck className="h-4 w-4" aria-hidden="true" />
          </div>
          <div className="min-w-0">
            <h2 className="truncate text-sm font-bold tracking-tight">
              {active ? active.document_name : "Source Guide"}
            </h2>
            <p className="text-[11px] text-muted-foreground">
              {citations.length} verified {citations.length === 1 ? "citation" : "citations"}
            </p>
          </div>
        </div>
        <Button
          variant="ghost"
          size="icon"
          className="h-8 w-8"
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
                  className={`rounded-full border px-3 py-1 font-mono text-xs font-medium transition-all ${
                    isCurrent
                      ? "border-accent bg-accent text-accent-foreground shadow-xs"
                      : "border-border/80 bg-muted/45 text-muted-foreground hover:text-foreground"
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
          <p className="py-12 text-center text-xs leading-relaxed text-muted-foreground">
            Click any inline citation pill [1] in an answer to inspect its exact source
            page and verified quote.
          </p>
        )}
      </div>
    </aside>
  );
}
