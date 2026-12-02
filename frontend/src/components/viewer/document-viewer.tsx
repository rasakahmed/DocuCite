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
  loading: () => <Skeleton className="h-80 w-full" />,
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
        <mark className="rounded bg-amber-200/80 px-0.5 text-foreground">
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
    <div className="space-y-3" data-testid="document-viewer">
      {/* Verified Excerpt Callout */}
      <div className="rounded-md border border-emerald-200 bg-emerald-50/50 p-3">
        <div className="mb-1.5 flex items-center justify-between gap-2">
          <div className="flex items-center gap-1.5">
            <Badge variant="success" className="gap-1">
              <CheckCircle2 className="h-3 w-3" aria-hidden="true" />
              Verified Excerpt
            </Badge>
            <span className="font-mono text-xs text-muted-foreground">
              Page {citation.page_number}
            </span>
          </div>
          <a
            href={isPdf ? `${fileUrl}#page=${citation.page_number}` : fileUrl}
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1 text-xs font-medium text-muted-foreground hover:text-foreground"
          >
            Open raw <ExternalLink className="h-3 w-3" />
          </a>
        </div>
        <blockquote
          data-testid="verified-quote-excerpt"
          className="border-l-2 border-emerald-500 pl-2.5 text-xs italic leading-relaxed text-foreground"
        >
          “{citation.supporting_quote}”
        </blockquote>
      </div>

      {/* Original Document Page View */}
      {isPdf ? (
        <PdfPageCanvas fileUrl={fileUrl} initialPage={citation.page_number} />
      ) : textQuery.isLoading ? (
        <Skeleton className="h-64 w-full" />
      ) : textQuery.isError ? (
        <div role="alert" className="rounded-md border border-red-200 bg-red-50 p-3 text-xs text-red-800">
          Unable to load source text document.
        </div>
      ) : (
        <div className="space-y-1.5">
          <div
            className="rounded-md border border-border bg-muted/40 px-2.5 py-1 font-mono text-xs text-muted-foreground"
            data-testid="viewer-page-indicator"
          >
            {citation.document_name} · Page {citation.page_number}
          </div>
          <pre className="max-h-[50vh] overflow-auto whitespace-pre-wrap rounded-md border border-border bg-card p-3.5 font-sans text-xs leading-relaxed text-foreground">
            {renderHighlightedText(textPageContent, citation.supporting_quote)}
          </pre>
        </div>
      )}
    </div>
  );
}
