"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { DASHBOARD_QUERY_KEY } from "@/hooks/use-dashboard";
import { collectionService } from "@/services/collection-service";

export const COLLECTIONS_QUERY_KEY = ["collections"] as const;

export function useCollections() {
  return useQuery({
    queryKey: COLLECTIONS_QUERY_KEY,
    queryFn: () => collectionService.list(),
    staleTime: 0,
    refetchOnMount: "always",
  });
}

export function useCollectionDetail(collectionId: string | null) {
  return useQuery({
    queryKey: [...COLLECTIONS_QUERY_KEY, "detail", collectionId],
    queryFn: () => collectionService.getById(collectionId!),
    enabled: Boolean(collectionId),
    refetchInterval: (query) => {
      const docs = query.state.data?.documents ?? [];
      return docs.some((d) => d.status === "queued" || d.status === "processing")
        ? 2500
        : false;
    },
  });
}

export function useCreateCollection() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: collectionService.create,
    onSuccess: () => {
      toast.success("Collection created");
      void queryClient.invalidateQueries({ queryKey: COLLECTIONS_QUERY_KEY });
      void queryClient.invalidateQueries({ queryKey: DASHBOARD_QUERY_KEY });
    },
    onError: (err: Error) => {
      toast.error(err.message || "Failed to create collection.");
    },
  });
}

export function useUpdateCollection() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      collectionId,
      payload,
    }: {
      collectionId: string;
      payload: { name?: string; description?: string | null };
    }) => collectionService.update(collectionId, payload),
    onSuccess: () => {
      toast.success("Collection updated");
      void queryClient.invalidateQueries({ queryKey: COLLECTIONS_QUERY_KEY });
    },
    onError: (err: Error) => {
      toast.error(err.message || "Failed to update collection.");
    },
  });
}

export function useDeleteCollection() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (collectionId: string) => collectionService.remove(collectionId),
    onSuccess: () => {
      toast.success("Collection deleted");
      void queryClient.invalidateQueries({ queryKey: COLLECTIONS_QUERY_KEY });
      void queryClient.invalidateQueries({ queryKey: DASHBOARD_QUERY_KEY });
    },
    onError: (err: Error) => {
      toast.error(err.message || "Failed to delete collection.");
    },
  });
}

export function useAddDocumentsToCollection() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      collectionId,
      documentIds,
    }: {
      collectionId: string;
      documentIds: string[];
    }) => collectionService.addDocuments(collectionId, documentIds),
    onSuccess: () => {
      toast.success("Documents added to collection");
      void queryClient.invalidateQueries({ queryKey: COLLECTIONS_QUERY_KEY });
    },
    onError: (err: Error) => {
      toast.error(err.message || "Failed to add documents.");
    },
  });
}

export function useRemoveDocumentFromCollection() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      collectionId,
      documentId,
    }: {
      collectionId: string;
      documentId: string;
    }) => collectionService.removeDocument(collectionId, documentId),
    onSuccess: () => {
      toast.success("Removed from collection");
      void queryClient.invalidateQueries({ queryKey: COLLECTIONS_QUERY_KEY });
    },
    onError: (err: Error) => {
      toast.error(err.message || "Failed to remove document.");
    },
  });
}
