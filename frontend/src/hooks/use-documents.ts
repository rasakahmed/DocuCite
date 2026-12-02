"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { DASHBOARD_QUERY_KEY } from "@/hooks/use-dashboard";
import { documentService } from "@/services/document-service";
import type { DocumentStatus } from "@/types/api";

export const DOCUMENTS_QUERY_KEY = ["documents"] as const;

export function useDocuments(params?: { status?: DocumentStatus; collectionId?: string }) {
  return useQuery({
    queryKey: [...DOCUMENTS_QUERY_KEY, params ?? {}],
    queryFn: () => documentService.list(params),
    refetchInterval: (query) => {
      const items = query.state.data?.items ?? [];
      const anyActive = items.some(
        (d) => d.status === "queued" || d.status === "processing"
      );
      return anyActive ? 2500 : false;
    },
  });
}

export function useDocument(documentId: string | null) {
  return useQuery({
    queryKey: [...DOCUMENTS_QUERY_KEY, "detail", documentId],
    queryFn: () => documentService.getById(documentId!),
    enabled: Boolean(documentId),
  });
}

export function useUploadDocuments() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({ files, collectionId }: { files: File[]; collectionId?: string }) =>
      documentService.upload(files, collectionId),
    onSuccess: (res) => {
      toast.success(
        `Uploaded ${res.uploaded.length} ${res.uploaded.length === 1 ? "document" : "documents"}`
      );
      void queryClient.invalidateQueries({ queryKey: DOCUMENTS_QUERY_KEY });
      void queryClient.invalidateQueries({ queryKey: ["collections"] });
      void queryClient.invalidateQueries({ queryKey: DASHBOARD_QUERY_KEY });
    },
    onError: (err: Error) => {
      toast.error(err.message || "Document upload failed.");
    },
  });
}

export function useReprocessDocument() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (documentId: string) => documentService.reprocess(documentId),
    onSuccess: () => {
      toast.success("Reprocessing queued");
      void queryClient.invalidateQueries({ queryKey: DOCUMENTS_QUERY_KEY });
      void queryClient.invalidateQueries({ queryKey: DASHBOARD_QUERY_KEY });
    },
    onError: (err: Error) => {
      toast.error(err.message || "Failed to reprocess document.");
    },
  });
}

export function useDeleteDocument() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (documentId: string) => documentService.remove(documentId),
    onSuccess: () => {
      toast.success("Document deleted");
      void queryClient.invalidateQueries({ queryKey: DOCUMENTS_QUERY_KEY });
      void queryClient.invalidateQueries({ queryKey: ["collections"] });
      void queryClient.invalidateQueries({ queryKey: DASHBOARD_QUERY_KEY });
    },
    onError: (err: Error) => {
      toast.error(err.message || "Failed to delete document.");
    },
  });
}
