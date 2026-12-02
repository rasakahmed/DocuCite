"use client";

import { AlertCircle, FileText, MessageSquare, RotateCcw, Trash2 } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { UploadDropzone } from "@/components/documents/upload-dropzone";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import { EmptyState } from "@/components/ui/empty-state";
import { Skeleton } from "@/components/ui/skeleton";
import { DocumentStatusBadge } from "@/components/ui/status-badge";
import { useCollections } from "@/hooks/use-collections";
import {
  useDeleteDocument,
  useDocuments,
  useReprocessDocument,
  useUploadDocuments,
} from "@/hooks/use-documents";
import { formatBytes, formatShortDate } from "@/lib/format";
import type { DocumentItem, DocumentStatus } from "@/types/api";

const FILTER_TABS: Array<{ label: string; value: DocumentStatus | "all" }> = [
  { label: "All", value: "all" },
  { label: "Ready", value: "ready" },
  { label: "Processing", value: "processing" },
  { label: "Failed", value: "failed" },
];

export default function DocumentsPage() {
  const [statusFilter, setStatusFilter] = useState<DocumentStatus | "all">("all");
  const [docToDelete, setDocToDelete] = useState<DocumentItem | null>(null);

  const { data: collectionsData } = useCollections();
  const { data, isLoading, isError, error, refetch } = useDocuments(
    statusFilter === "all" ? undefined : { status: statusFilter }
  );
  const uploadMutation = useUploadDocuments();
  const reprocessMutation = useReprocessDocument();
  const deleteMutation = useDeleteDocument();

  return (
    <div className="mx-auto max-w-5xl space-y-6 px-6 py-7">
      <div>
        <h1 className="text-xl font-semibold tracking-tight">Documents</h1>
        <p className="text-sm text-muted-foreground">
          Upload PDF and TXT files. Documents are chunked and embedded in the background.
        </p>
      </div>

      <UploadDropzone
        collections={collectionsData?.items ?? []}
        isUploading={uploadMutation.isPending}
        onUpload={async (files, collectionId) => {
          await uploadMutation.mutateAsync({ files, collectionId });
        }}
      />

      <Card>
        <CardHeader className="flex flex-wrap items-center justify-between gap-3 sm:flex-row space-y-0">
          <CardTitle>Library ({data?.total ?? 0})</CardTitle>
          <div className="flex items-center gap-1 rounded-md border border-border bg-muted/40 p-0.5">
            {FILTER_TABS.map((tab) => (
              <button
                key={tab.value}
                type="button"
                onClick={() => setStatusFilter(tab.value)}
                className={`rounded px-2.5 py-1 text-xs font-medium transition-colors ${
                  statusFilter === tab.value
                    ? "bg-card text-foreground shadow-sm"
                    : "text-muted-foreground hover:text-foreground"
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>
        </CardHeader>

        <CardContent>
          {isError ? (
            <div
              role="alert"
              className="flex items-center justify-between rounded-md border border-red-200 bg-red-50 p-3 text-xs text-red-900"
            >
              <span className="flex items-center gap-2">
                <AlertCircle className="h-4 w-4 text-red-600" />
                {error instanceof Error ? error.message : "Failed to load documents."}
              </span>
              <Button size="sm" variant="outline" onClick={() => void refetch()}>
                Retry
              </Button>
            </div>
          ) : isLoading ? (
            <div className="space-y-3">
              <Skeleton className="h-12 w-full" />
              <Skeleton className="h-12 w-full" />
              <Skeleton className="h-12 w-full" />
            </div>
          ) : !data || data.items.length === 0 ? (
            <EmptyState
              icon={FileText}
              title="No matching documents"
              description="Drop one or more PDF or TXT documents above to index them into pgvector."
            />
          ) : (
            <div className="divide-y divide-border">
              {data.items.map((doc) => (
                <div
                  key={doc.id}
                  className="flex flex-wrap items-center justify-between gap-4 py-3.5 first:pt-0 last:pb-0"
                >
                  <div className="min-w-0 flex-1 space-y-1">
                    <div className="flex items-center gap-2">
                      <span className="truncate text-sm font-medium">
                        {doc.original_filename}
                      </span>
                      <Badge variant="outline" className="uppercase text-[10px]">
                        {doc.mime_type === "application/pdf" ? "PDF" : "TXT"}
                      </Badge>
                    </div>
                    <p className="text-xs text-muted-foreground">
                      {formatBytes(doc.file_size_bytes)}
                      {doc.page_count ? ` · ${doc.page_count} pages` : ""}
                      {doc.chunk_count > 0 ? ` · ${doc.chunk_count} chunks` : ""} ·{" "}
                      {formatShortDate(doc.created_at)}
                    </p>
                    {doc.status === "failed" && doc.error_message ? (
                      <p className="text-xs text-red-600">{doc.error_message}</p>
                    ) : null}
                  </div>

                  <div className="flex items-center gap-2">
                    <DocumentStatusBadge status={doc.status} />

                    {doc.status === "ready" ? (
                      <Link href={`/chat?document=${doc.id}`}>
                        <Button variant="outline" size="sm">
                          <MessageSquare className="h-3.5 w-3.5" />
                          Ask
                        </Button>
                      </Link>
                    ) : null}

                    {doc.status === "failed" ? (
                      <Button
                        variant="outline"
                        size="sm"
                        disabled={reprocessMutation.isPending}
                        onClick={() => reprocessMutation.mutate(doc.id)}
                      >
                        <RotateCcw className="h-3.5 w-3.5" />
                        Reprocess
                      </Button>
                    ) : null}

                    <Button
                      variant="ghost"
                      size="icon"
                      aria-label={`Delete ${doc.original_filename}`}
                      onClick={() => setDocToDelete(doc)}
                    >
                      <Trash2 className="h-4 w-4 text-muted-foreground hover:text-red-600" />
                    </Button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>

      <ConfirmDialog
        open={Boolean(docToDelete)}
        onOpenChange={(open) => {
          if (!open) setDocToDelete(null);
        }}
        title="Delete document?"
        description={
          docToDelete
            ? `"${docToDelete.original_filename}" and all of its vector chunks and citations will be permanently removed.`
            : ""
        }
        isPending={deleteMutation.isPending}
        onConfirm={() => {
          if (!docToDelete) return;
          deleteMutation.mutate(docToDelete.id, {
            onSuccess: () => setDocToDelete(null),
          });
        }}
      />
    </div>
  );
}
