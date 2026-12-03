"use client";

import { useQuery } from "@tanstack/react-query";
import { CheckCircle2, ExternalLink } from "lucide-react";
import dynamic from "next/dynamic";
import type { ReactNode } from "react";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { documentService } from "@/services/document-service";
import type { CitationItem } from "@/types/api";

const PdfPageCanvas = dynamic(() => import("@/components/viewer/pdf-page-canvas"), {
  ssr: false,
  loading: () => <Skeleton className="h-80 w-full rounded-2xl" />,
});

interface DocumentViewerProps {
  citation: CitationItem;
}

function renderHighlightedText(pageText: string, quote: string): ReactNode {
  const trimmedQuote = quote.trim();
  if (!trimmedQuote) return pageText;

  const exactIdx = pageText.indexOf(trimmedQuote);
  if (exactIdx !== -1) {
    return (
      <>
        {pageText.slice(0, exactIdx)}
        <mark className="rounded bg-amber-200/85 px-1 text-slate-900 dark:bg-amber-400/30 dark:text-amber-100">
          {pageText.slice(exactIdx, exactIdx + trimmedQuote.length)}
        </mark>
        {pageText.slice(exactIdx + trimmedQuote.length)}
      </>
    );
  }
  return pageText;
}

export function DocumentViewer({ citation }: DocumentViewerProps) {
  const isPdf = citation.document_name.toLowerCase().endsWith(".pdf");
  const fileUrl = documentService.getFileUrl(citation.document_id);

  const textQuery = useQuery({
    queryKey: ["document-text", citation.document_id],
    queryFn: () => documentService.fetchTextContent(citation.document_id),
    enabled: !isPdf,
  });

  const textPageContent = (() => {
    if (!textQuery.data) return "";
    const pages = textQuery.data.includes("\f")
      ? textQuery.data.split("\f")
      : [textQuery.data];
    const idx = Math.max(0, Math.min(citation.page_number - 1, pages.length - 1));
    return pages[idx] ?? "";
  })();

  return (
    <div className="space-y-3.5" data-testid="document-viewer">
      {/* Verified Excerpt Callout */}
      <div className="rounded-2xl border border-emerald-200/90 bg-emerald-50/55 p-3.5 dark:border-emerald-500/30 dark:bg-emerald-500/10">
        <div className="mb-2 flex items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Badge variant="success" className="gap-1">
              <CheckCircle2 className="h-3 w-3" aria-hidden="true" />
              Verified Excerpt
            </Badge>
            <span className="font-mono text-xs font-medium text-muted-foreground">
              Page {citation.page_number}
            </span>
          </div>
          <a
            href={isPdf ? `${fileUrl}#page=${citation.page_number}` : fileUrl}
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium text-muted-foreground transition-colors hover:bg-muted hover:text-foreground"
          >
            Open raw <ExternalLink className="h-3 w-3" />
          </a>
        </div>
        <blockquote
          data-testid="verified-quote-excerpt"
          className="border-l-2 border-emerald-500 pl-3 text-xs italic leading-relaxed text-foreground"
        >
          “{citation.supporting_quote}”
        </blockquote>
      </div>

      {/* Original Document Page View */}
      {isPdf ? (
        <PdfPageCanvas fileUrl={fileUrl} initialPage={citation.page_number} />
      ) : textQuery.isLoading ? (
        <Skeleton className="h-64 w-full rounded-2xl" />
      ) : textQuery.isError ? (
        <div
          role="alert"
          className="rounded-2xl border border-red-200 bg-red-50 p-3.5 text-xs text-red-800 dark:border-red-500/30 dark:bg-red-500/12 dark:text-red-300"
        >
          Unable to load source text document.
        </div>
      ) : (
        <div className="space-y-2">
          <div
            className="rounded-full border border-border/80 bg-muted/45 px-3 py-1 font-mono text-xs text-muted-foreground"
            data-testid="viewer-page-indicator"
          >
            {citation.document_name} · Page {citation.page_number}
          </div>
          <pre className="max-h-[50vh] overflow-auto whitespace-pre-wrap rounded-2xl border border-border/80 bg-background/60 p-4 font-sans text-xs leading-relaxed text-foreground">
            {renderHighlightedText(textPageContent, citation.supporting_quote)}
          </pre>
        </div>
      )}
    </div>
  );
}
