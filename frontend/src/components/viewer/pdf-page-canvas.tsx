"use client";

import { ChevronLeft, ChevronRight, ZoomIn, ZoomOut } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Document, Page, pdfjs } from "react-pdf";
import "react-pdf/dist/Page/AnnotationLayer.css";
import "react-pdf/dist/Page/TextLayer.css";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";

pdfjs.GlobalWorkerOptions.workerSrc = "/pdf.worker.min.mjs";

interface PdfPageCanvasProps {
  fileUrl: string;
  initialPage: number;
}

export default function PdfPageCanvas({ fileUrl, initialPage }: PdfPageCanvasProps) {
  const [numPages, setNumPages] = useState<number>(0);
  const [pageNumber, setPageNumber] = useState<number>(initialPage);
  const [scale, setScale] = useState<number>(1.0);
  const [loadError, setLoadError] = useState<string | null>(null);

  useEffect(() => {
    setPageNumber(Math.max(1, initialPage));
    setLoadError(null);
  }, [fileUrl, initialPage]);

  const fileSource = useMemo(
    () => ({
      url: fileUrl,
      withCredentials: true,
    }),
    [fileUrl]
  );

  return (
    <div className="space-y-2.5">
      <div className="flex items-center justify-between rounded-md border border-border bg-muted/40 px-2.5 py-1.5 text-xs">
        <div className="flex items-center gap-1">
          <Button
            variant="ghost"
            size="icon"
            className="h-7 w-7"
            aria-label="Previous page"
            disabled={pageNumber <= 1}
            onClick={() => setPageNumber((p) => Math.max(1, p - 1))}
          >
            <ChevronLeft className="h-3.5 w-3.5" />
          </Button>
          <span className="px-1.5 font-mono text-xs" data-testid="viewer-page-indicator">
            Page {pageNumber}
            {numPages > 0 ? ` / ${numPages}` : ""}
          </span>
          <Button
            variant="ghost"
            size="icon"
            className="h-7 w-7"
            aria-label="Next page"
            disabled={numPages > 0 && pageNumber >= numPages}
            onClick={() =>
              setPageNumber((p) => (numPages > 0 ? Math.min(numPages, p + 1) : p + 1))
            }
          >
            <ChevronRight className="h-3.5 w-3.5" />
          </Button>
        </div>

        <div className="flex items-center gap-1">
          <Button
            variant="ghost"
            size="icon"
            className="h-7 w-7"
            aria-label="Zoom out"
            disabled={scale <= 0.7}
            onClick={() => setScale((s) => Math.max(0.6, Number((s - 0.15).toFixed(2))))}
          >
            <ZoomOut className="h-3.5 w-3.5" />
          </Button>
          <span className="w-11 text-center font-mono text-[11px]">
            {Math.round(scale * 100)}%
          </span>
          <Button
            variant="ghost"
            size="icon"
            className="h-7 w-7"
            aria-label="Zoom in"
            disabled={scale >= 1.8}
            onClick={() => setScale((s) => Math.min(1.9, Number((s + 0.15).toFixed(2))))}
          >
            <ZoomIn className="h-3.5 w-3.5" />
          </Button>
        </div>
      </div>

      <div className="max-h-[55vh] overflow-auto rounded-md border border-border bg-zinc-100/70 p-2">
        {loadError ? (
          <div role="alert" className="p-4 text-center text-xs text-red-700">
            {loadError}
          </div>
        ) : (
          <Document
            file={fileSource}
            onLoadSuccess={({ numPages: loaded }) => {
              setNumPages(loaded);
              setPageNumber((prev) => Math.min(Math.max(1, prev), loaded));
            }}
            onLoadError={(err) => setLoadError(err.message || "Unable to load PDF file.")}
            loading={<Skeleton className="h-80 w-full" />}
          >
            <Page
              pageNumber={pageNumber}
              width={Math.round(360 * scale)}
              renderAnnotationLayer={false}
              renderTextLayer={true}
              loading={<Skeleton className="h-80 w-full" />}
            />
          </Document>
        )}
      </div>
    </div>
  );
}
