import { apiFetch } from "@/lib/api-client";
import type {
  CollectionDetail,
  CollectionListResponse,
  CollectionSummary,
} from "@/types/api";

export const collectionService = {
  list: () => apiFetch<CollectionListResponse>("/collections"),

  getById: (collectionId: string) =>
    apiFetch<CollectionDetail>(`/collections/${collectionId}`),

  create: (payload: { name: string; description?: string | null }) =>
    apiFetch<CollectionSummary>("/collections", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  update: (collectionId: string, payload: { name?: string; description?: string | null }) =>
    apiFetch<CollectionSummary>(`/collections/${collectionId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  remove: (collectionId: string) =>
    apiFetch<void>(`/collections/${collectionId}`, {
      method: "DELETE",
    }),

  addDocuments: (collectionId: string, documentIds: string[]) =>
    apiFetch<CollectionDetail>(`/collections/${collectionId}/documents`, {
      method: "POST",
      body: JSON.stringify({ document_ids: documentIds }),
    }),

  removeDocument: (collectionId: string, documentId: string) =>
    apiFetch<void>(`/collections/${collectionId}/documents/${documentId}`, {
      method: "DELETE",
    }),
};
