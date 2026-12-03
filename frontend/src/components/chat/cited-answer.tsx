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
    <div className="space-y-3.5">
      {isRefusal ? (
        <div className="inline-flex items-center gap-1.5 rounded-full border border-amber-200/90 bg-amber-50 px-3 py-1 text-[11px] font-semibold text-amber-900 dark:border-amber-500/30 dark:bg-amber-500/12 dark:text-amber-300">
          <ShieldAlert className="h-3.5 w-3.5 text-amber-600 dark:text-amber-400" aria-hidden="true" />
          Insufficient evidence in documents
        </div>
      ) : null}

      <p className="whitespace-pre-wrap text-[14.5px] leading-7 text-foreground">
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
              className={`mx-0.5 inline-flex h-5 min-w-5 items-center justify-center rounded-full px-1.5 font-mono text-[11px] font-bold align-baseline transition-all hover:scale-105 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring ${
                isSelected
                  ? "bg-accent text-accent-foreground shadow-xs shadow-accent/30"
                  : "border border-accent/30 bg-accent/10 text-accent hover:bg-accent hover:text-accent-foreground"
              }`}
            >
              {num}
            </button>
          );
        })}
      </p>

      {citations.length > 0 ? (
        <div className="flex flex-wrap gap-2 border-t border-border/60 pt-3">
          {citations.map((c) => {
            const isSelected = activeCitationId === c.id;
            return (
              <button
                key={c.id}
                type="button"
                onClick={() => onSelectCitation(c)}
                className={`inline-flex max-w-xs items-center gap-1.5 rounded-full border px-3 py-1 text-xs transition-all ${
                  isSelected
                    ? "border-accent/60 bg-accent/12 text-foreground shadow-2xs"
                    : "border-border/80 bg-card text-muted-foreground hover:border-accent/40 hover:text-foreground"
                }`}
              >
                <BookCheck
                  className="h-3.5 w-3.5 shrink-0 text-emerald-600 dark:text-emerald-400"
                  aria-hidden="true"
                />
                <span className="font-mono font-semibold text-foreground">
                  [{c.citation_index}]
                </span>
                <span className="truncate font-medium">{c.document_name}</span>
                <span className="shrink-0 font-mono text-[11px] text-muted-foreground">
                  p.{c.page_number}
                </span>
              </button>
            );
          })}
        </div>
      ) : null}
    </div>
  );
}
