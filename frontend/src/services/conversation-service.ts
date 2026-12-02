import { ApiClientError, apiFetch, streamSseEvents } from "@/lib/api-client";
import type {
  ChatTurnResponse,
  CitationItem,
  ConversationDetail,
  ConversationListResponse,
  ConversationSummary,
  RetrievalMode,
} from "@/types/api";

export interface StreamQuestionCallbacks {
  onStatus?: (stage: string) => void;
  onMetadata?: (meta: {
    rewritten_query: string | null;
    retrieval_mode: string | null;
    is_refusal: boolean;
  }) => void;
  onDelta?: (delta: string) => void;
  onCitations?: (citations: CitationItem[]) => void;
}

export const conversationService = {
  list: (params?: { collectionId?: string; documentId?: string }) => {
    const search = new URLSearchParams();
    if (params?.collectionId) search.set("collection_id", params.collectionId);
    if (params?.documentId) search.set("document_id", params.documentId);
    const qs = search.toString();
    return apiFetch<ConversationListResponse>(`/conversations${qs ? `?${qs}` : ""}`);
  },

  getById: (conversationId: string) =>
    apiFetch<ConversationDetail>(`/conversations/${conversationId}`),

  create: (payload: {
    title?: string;
    collection_id?: string | null;
    document_id?: string | null;
  }) =>
    apiFetch<ConversationSummary>("/conversations", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  rename: (conversationId: string, title: string) =>
    apiFetch<ConversationSummary>(`/conversations/${conversationId}`, {
      method: "PATCH",
      body: JSON.stringify({ title }),
    }),

  remove: (conversationId: string) =>
    apiFetch<void>(`/conversations/${conversationId}`, {
      method: "DELETE",
    }),

  ask: (
    conversationId: string,
    payload: { question: string; retrieval_mode?: RetrievalMode; top_k?: number }
  ) =>
    apiFetch<ChatTurnResponse>(`/conversations/${conversationId}/messages`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  streamQuestion: async (
    conversationId: string,
    payload: { question: string; retrieval_mode?: RetrievalMode; top_k?: number },
    callbacks: StreamQuestionCallbacks,
    signal?: AbortSignal
  ): Promise<ChatTurnResponse> => {
    let finalTurn: ChatTurnResponse | null = null;

    await streamSseEvents(
      `/conversations/${conversationId}/messages/stream`,
      payload,
      ({ event, data }) => {
        const obj = (data ?? {}) as Record<string, unknown>;
        if (event === "status" && typeof obj.stage === "string") {
          callbacks.onStatus?.(obj.stage);
        } else if (event === "metadata") {
          callbacks.onMetadata?.({
            rewritten_query: (obj.rewritten_query as string | null) ?? null,
            retrieval_mode: (obj.retrieval_mode as string | null) ?? null,
            is_refusal: Boolean(obj.is_refusal),
          });
        } else if (event === "delta" && typeof obj.content === "string") {
          callbacks.onDelta?.(obj.content);
        } else if (event === "citations" && Array.isArray(obj.citations)) {
          callbacks.onCitations?.(obj.citations as CitationItem[]);
        } else if (event === "done") {
          finalTurn = data as ChatTurnResponse;
        } else if (event === "error") {
          throw new ApiClientError(
            typeof obj.message === "string" ? obj.message : "Streaming generation failed.",
            500,
            typeof obj.code === "string" ? obj.code : "STREAM_ERROR"
          );
        }
      },
      signal
    );

    if (!finalTurn) {
      throw new ApiClientError(
        "Stream closed before final message was received.",
        500,
        "INCOMPLETE_STREAM"
      );
    }
    return finalTurn;
  },
};
