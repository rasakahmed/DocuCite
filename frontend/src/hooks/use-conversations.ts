"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { DASHBOARD_QUERY_KEY } from "@/hooks/use-dashboard";
import { conversationService } from "@/services/conversation-service";

export const CONVERSATIONS_QUERY_KEY = ["conversations"] as const;

export function useConversations() {
  return useQuery({
    queryKey: CONVERSATIONS_QUERY_KEY,
    queryFn: () => conversationService.list(),
  });
}

export function useConversationDetail(conversationId: string | null) {
  return useQuery({
    queryKey: [...CONVERSATIONS_QUERY_KEY, "detail", conversationId],
    queryFn: () => conversationService.getById(conversationId!),
    enabled: Boolean(conversationId),
  });
}

export function useCreateConversation() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: conversationService.create,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: CONVERSATIONS_QUERY_KEY });
      void queryClient.invalidateQueries({ queryKey: DASHBOARD_QUERY_KEY });
    },
    onError: (err: Error) => {
      toast.error(err.message || "Failed to start conversation.");
    },
  });
}

export function useRenameConversation() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({ conversationId, title }: { conversationId: string; title: string }) =>
      conversationService.rename(conversationId, title),
    onSuccess: () => {
      toast.success("Conversation renamed");
      void queryClient.invalidateQueries({ queryKey: CONVERSATIONS_QUERY_KEY });
    },
    onError: (err: Error) => {
      toast.error(err.message || "Failed to rename conversation.");
    },
  });
}

export function useDeleteConversation() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (conversationId: string) => conversationService.remove(conversationId),
    onSuccess: () => {
      toast.success("Conversation deleted");
      void queryClient.invalidateQueries({ queryKey: CONVERSATIONS_QUERY_KEY });
      void queryClient.invalidateQueries({ queryKey: DASHBOARD_QUERY_KEY });
    },
    onError: (err: Error) => {
      toast.error(err.message || "Failed to delete conversation.");
    },
  });
}
