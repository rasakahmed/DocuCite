import { apiFetch, apiFetchText, buildApiUrl } from "@/lib/api-client";
import type {
  DocumentItem,
  DocumentListResponse,
  DocumentStatus,
  DocumentUploadResponse,
} from "@/types/api";

export const documentService = {
  list: (params?: { status?: DocumentStatus; collectionId?: string }) => {
    const search = new URLSearchParams();
    if (params?.status) search.set("status", params.status);
    if (params?.collectionId) search.set("collection_id", params.collectionId);
    const qs = search.toString();
    return apiFetch<DocumentListResponse>(`/documents${qs ? `?${qs}` : ""}`);
  },

  getById: (documentId: string) => apiFetch<DocumentItem>(`/documents/${documentId}`),

  upload: (files: File[], collectionId?: string) => {
    const formData = new FormData();
    for (const file of files) {
      formData.append("files", file);
    }
    if (collectionId) {
      formData.append("collection_id", collectionId);
    }
    return apiFetch<DocumentUploadResponse>("/documents/upload", {
      method: "POST",
      body: formData,
    });
  },

  reprocess: (documentId: string) =>
    apiFetch<DocumentItem>(`/documents/${documentId}/reprocess`, {
      method: "POST",
    }),

  remove: (documentId: string) =>
    apiFetch<void>(`/documents/${documentId}`, {
      method: "DELETE",
    }),

  getFileUrl: (documentId: string) => buildApiUrl(`/documents/${documentId}/file`),

  fetchTextContent: (documentId: string) => apiFetchText(`/documents/${documentId}/file`),
};
