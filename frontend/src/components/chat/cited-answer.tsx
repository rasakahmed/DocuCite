"use client";

import { BookCheck, ShieldAlert } from "lucide-react";
import { Fragment } from "react";
import type { CitationItem } from "@/types/api";

interface CitedAnswerProps {
  content: string;
  isRefusal: boolean;
  citations: CitationItem[];
  activeCitationId?: string | null;
  onSelectCitation: (citation: CitationItem) => void;
}

const CITATION_SPLIT_RE = /(\[\d+\])/g;

export function CitedAnswer({
  content,
  isRefusal,
  citations,
  activeCitationId,
  onSelectCitation,
}: CitedAnswerProps) {
  const byIndex = new Map<number, CitationItem>();
  for (const c of citations) {
    byIndex.set(c.citation_index, c);
  }

  const parts = content.split(CITATION_SPLIT_RE);

  return (
    <div className="space-y-3">
      {isRefusal ? (
        <div className="inline-flex items-center gap-1.5 rounded-md border border-amber-200 bg-amber-50 px-2 py-0.5 text-[11px] font-medium text-amber-900">
          <ShieldAlert className="h-3 w-3 text-amber-700" aria-hidden="true" />
          Insufficient evidence in documents
        </div>
      ) : null}

      <p className="whitespace-pre-wrap text-sm leading-relaxed text-foreground">
        {parts.map((part, idx) => {
          const match = /^\[(\d+)\]$/.exec(part);
          if (!match) {
            return <Fragment key={idx}>{part}</Fragment>;
          }
          const num = Number(match[1]);
          const citation = byIndex.get(num);
          if (!citation) {
            return <Fragment key={idx}>{part}</Fragment>;
          }
          const isSelected = activeCitationId === citation.id;
          return (
            <button
              key={idx}
              type="button"
              onClick={() => onSelectCitation(citation)}
              aria-label={`Citation ${num}: ${citation.document_name} page ${citation.page_number}`}
              title={`${citation.document_name} — Page ${citation.page_number}`}
              className={`mx-0.5 inline-flex h-5 min-w-[1.25rem] items-center justify-center rounded px-1 text-[11px] font-semibold align-baseline transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring ${
                isSelected
                  ? "bg-accent text-accent-foreground"
                  : "border border-border bg-muted text-foreground hover:border-accent hover:text-accent"
              }`}
            >
              {num}
            </button>
          );
        })}
      </p>

      {citations.length > 0 ? (
        <div className="flex flex-wrap gap-1.5 pt-1">
          {citations.map((c) => {
            const isSelected = activeCitationId === c.id;
            return (
              <button
                key={c.id}
                type="button"
                onClick={() => onSelectCitation(c)}
                className={`inline-flex max-w-xs items-center gap-1.5 rounded-md border px-2 py-1 text-xs transition-colors ${
                  isSelected
                    ? "border-accent bg-accent/10 text-foreground"
                    : "border-border bg-card text-muted-foreground hover:bg-muted hover:text-foreground"
                }`}
              >
                <BookCheck className="h-3 w-3 shrink-0 text-emerald-600" aria-hidden="true" />
                <span className="font-semibold text-foreground">[{c.citation_index}]</span>
                <span className="truncate">{c.document_name}</span>
                <span className="shrink-0 font-mono text-[11px]">p.{c.page_number}</span>
              </button>
            );
          })}
        </div>
      ) : null}
    </div>
  );
}
