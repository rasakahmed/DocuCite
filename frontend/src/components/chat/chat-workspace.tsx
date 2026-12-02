"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useQueryClient } from "@tanstack/react-query";
import {
  Loader2,
  MessageSquare,
  Pencil,
  Plus,
  Send,
  Trash2,
} from "lucide-react";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { useForm } from "react-hook-form";
import { toast } from "sonner";
import { CitationPanel } from "@/components/chat/citation-panel";
import { CitedAnswer } from "@/components/chat/cited-answer";
import { Button } from "@/components/ui/button";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { EmptyState } from "@/components/ui/empty-state";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { Textarea } from "@/components/ui/textarea";
import { useCollections } from "@/hooks/use-collections";
import {
  CONVERSATIONS_QUERY_KEY,
  useConversationDetail,
  useConversations,
  useCreateConversation,
  useDeleteConversation,
  useRenameConversation,
} from "@/hooks/use-conversations";
import { DASHBOARD_QUERY_KEY } from "@/hooks/use-dashboard";
import { useDocuments } from "@/hooks/use-documents";
import {
  type QuestionComposerValues,
  questionComposerSchema,
  type RenameConversationValues,
  renameConversationSchema,
} from "@/lib/validations/schemas";
import { conversationService } from "@/services/conversation-service";
import type {
  CitationItem,
  ConversationSummary,
  RetrievalMode,
} from "@/types/api";

interface StreamingState {
  question: string;
  stage: string;
  rewrittenQuery: string | null;
  answerSoFar: string;
  isRefusal: boolean;
  citations: CitationItem[];
}

export function ChatWorkspace() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const queryClient = useQueryClient();
  const messagesEndRef = useRef<HTMLDivElement>(null);

  const paramConvId = searchParams.get("c");
  const paramColId = searchParams.get("collection");
  const paramDocId = searchParams.get("document");

  const { data: collectionsData } = useCollections();
  const { data: readyDocsData } = useDocuments({ status: "ready" });
  const { data: conversationsData, isLoading: convsLoading } = useConversations();

  const [activeConvId, setActiveConvId] = useState<string | null>(paramConvId);
  const [scopeType, setScopeType] = useState<"collection" | "document">(
    paramDocId ? "document" : "collection"
  );
  const [selectedScopeId, setSelectedScopeId] = useState<string>(
    paramDocId || paramColId || ""
  );
  const [retrievalMode, setRetrievalMode] = useState<RetrievalMode>("hybrid");

  const [streaming, setStreaming] = useState<StreamingState | null>(null);
  const [panelCitations, setPanelCitations] = useState<CitationItem[]>([]);
  const [selectedCitation, setSelectedCitation] = useState<CitationItem | null>(null);
  const [panelOpen, setPanelOpen] = useState(false);

  const [renamingConv, setRenamingConv] = useState<ConversationSummary | null>(null);
  const [deletingConv, setDeletingConv] = useState<ConversationSummary | null>(null);

  // Sync URL query params into initial scope selection
  useEffect(() => {
    if (paramConvId) {
      setActiveConvId(paramConvId);
    }
  }, [paramConvId]);

  useEffect(() => {
    if (paramDocId) {
      setScopeType("document");
      setSelectedScopeId(paramDocId);
      setActiveConvId(null);
    } else if (paramColId) {
      setScopeType("collection");
      setSelectedScopeId(paramColId);
      setActiveConvId(null);
    }
  }, [paramColId, paramDocId]);

  // Default scope selection when user opens /chat directly
  useEffect(() => {
    if (selectedScopeId) return;
    if (scopeType === "collection") {
      const firstReadyCol = (collectionsData?.items ?? []).find(
        (c) => c.ready_document_count > 0
      );
      if (firstReadyCol) {
        setSelectedScopeId(firstReadyCol.id);
      } else if ((readyDocsData?.items ?? []).length > 0) {
        setScopeType("document");
        setSelectedScopeId(readyDocsData!.items[0].id);
      }
    } else if ((readyDocsData?.items ?? []).length > 0) {
      setSelectedScopeId(readyDocsData!.items[0].id);
    }
  }, [collectionsData, readyDocsData, scopeType, selectedScopeId]);

  const { data: activeConversation, isLoading: messagesLoading } =
    useConversationDetail(activeConvId);

  const createConvMutation = useCreateConversation();
  const renameMutation = useRenameConversation();
  const deleteMutation = useDeleteConversation();

  const composerForm = useForm<QuestionComposerValues>({
    resolver: zodResolver(questionComposerSchema),
    defaultValues: { question: "" },
  });

  const renameForm = useForm<RenameConversationValues>({
    resolver: zodResolver(renameConversationSchema),
    defaultValues: { title: "" },
  });

  useEffect(() => {
    if (renamingConv) {
      renameForm.reset({ title: renamingConv.title });
    }
  }, [renamingConv, renameForm]);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [activeConversation?.messages.length, streaming?.answerSoFar]);

  const handleOpenCitation = (citation: CitationItem, messageCitations: CitationItem[]) => {
    setPanelCitations(messageCitations);
    setSelectedCitation(citation);
    setPanelOpen(true);
  };

  const handleSendQuestion = async (values: QuestionComposerValues) => {
    if (streaming) return;
    let targetConvId = activeConvId;

    try {
      if (!targetConvId) {
        if (!selectedScopeId) {
          toast.error("Select a collection or ready document first.");
          return;
        }
        const created = await createConvMutation.mutateAsync(
          scopeType === "collection"
            ? { collection_id: selectedScopeId }
            : { document_id: selectedScopeId }
        );
        targetConvId = created.id;
        setActiveConvId(created.id);
        router.replace(`/chat?c=${created.id}`);
      }

      const questionText = values.question;
      composerForm.reset({ question: "" });

      setStreaming({
        question: questionText,
        stage: "retrieving",
        rewrittenQuery: null,
        answerSoFar: "",
        isRefusal: false,
        citations: [],
      });

      const finalTurn = await conversationService.streamQuestion(
        targetConvId,
        {
          question: questionText,
          retrieval_mode: retrievalMode,
        },
        {
          onStatus: (stage) => {
            setStreaming((prev) => (prev ? { ...prev, stage } : prev));
          },
          onMetadata: (meta) => {
            setStreaming((prev) =>
              prev
                ? {
                    ...prev,
                    rewrittenQuery: meta.rewritten_query,
                    isRefusal: meta.is_refusal,
                  }
                : prev
            );
          },
          onDelta: (delta) => {
            setStreaming((prev) =>
              prev ? { ...prev, answerSoFar: prev.answerSoFar + delta } : prev
            );
          },
          onCitations: (citations) => {
            setStreaming((prev) => (prev ? { ...prev, citations } : prev));
          },
        }
      );

      await queryClient.invalidateQueries({
        queryKey: [...CONVERSATIONS_QUERY_KEY, "detail", targetConvId],
      });
      void queryClient.invalidateQueries({ queryKey: CONVERSATIONS_QUERY_KEY });
      void queryClient.invalidateQueries({ queryKey: DASHBOARD_QUERY_KEY });

      if (finalTurn.assistant_message.citations.length > 0) {
        setPanelCitations(finalTurn.assistant_message.citations);
        setSelectedCitation(finalTurn.assistant_message.citations[0]);
      }
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Failed to generate answer.");
    } finally {
      setStreaming(null);
    }
  };

  const scopeLabel = (() => {
    if (!activeConversation) return null;
    if (activeConversation.collection_id) {
      const col = (collectionsData?.items ?? []).find(
        (c) => c.id === activeConversation.collection_id
      );
      return col ? `Collection: ${col.name}` : "Collection scope";
    }
    if (activeConversation.document_id) {
      const doc = (readyDocsData?.items ?? []).find(
        (d) => d.id === activeConversation.document_id
      );
      return doc ? `Document: ${doc.original_filename}` : "Single document scope";
    }
    return null;
  })();

  return (
    <div className="flex h-[calc(100vh-3rem)] md:h-screen overflow-hidden">
      {/* Left History Rail */}
      <div className="hidden w-64 shrink-0 flex-col border-r border-border bg-card/60 lg:flex">
        <div className="flex items-center justify-between border-b border-border px-3.5 py-3">
          <span className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
            History
          </span>
          <Button
            size="sm"
            variant="outline"
            className="h-7 px-2 text-xs"
            onClick={() => {
              setActiveConvId(null);
              setPanelOpen(false);
              router.replace("/chat");
            }}
          >
            <Plus className="h-3.5 w-3.5" />
            New
          </Button>
        </div>

        <div className="flex-1 overflow-y-auto p-2 space-y-1">
          {convsLoading ? (
            <div className="space-y-2 p-1">
              <Skeleton className="h-9 w-full" />
              <Skeleton className="h-9 w-full" />
            </div>
          ) : (conversationsData?.items ?? []).length === 0 ? (
            <p className="px-2 py-6 text-center text-xs text-muted-foreground">
              No saved conversations yet.
            </p>
          ) : (
            conversationsData?.items.map((conv) => {
              const active = conv.id === activeConvId;
              return (
                <div
                  key={conv.id}
                  className={`group flex items-center justify-between rounded-md px-2.5 py-2 text-xs transition-colors ${
                    active
                      ? "bg-muted font-medium text-foreground"
                      : "text-muted-foreground hover:bg-muted/50 hover:text-foreground"
                  }`}
                >
                  <button
                    type="button"
                    onClick={() => {
                      setActiveConvId(conv.id);
                      router.replace(`/chat?c=${conv.id}`);
                    }}
                    className="min-w-0 flex-1 truncate text-left"
                  >
                    {conv.title}
                  </button>
                  <div className="ml-1 hidden items-center gap-0.5 group-hover:flex">
                    <button
                      type="button"
                      aria-label={`Rename ${conv.title}`}
                      onClick={() => setRenamingConv(conv)}
                      className="rounded p-1 hover:bg-background"
                    >
                      <Pencil className="h-3 w-3" />
                    </button>
                    <button
                      type="button"
                      aria-label={`Delete ${conv.title}`}
                      onClick={() => setDeletingConv(conv)}
                      className="rounded p-1 hover:bg-background hover:text-red-600"
                    >
                      <Trash2 className="h-3 w-3" />
                    </button>
                  </div>
                </div>
              );
            })
          )}
        </div>
      </div>

      {/* Center Chat Area */}
      <div className="flex min-w-0 flex-1 flex-col bg-background">
        {/* Top Scope & Retrieval Toolbar */}
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border bg-card px-4 py-2.5">
          {activeConvId && activeConversation ? (
            <div className="min-w-0">
              <h1 className="truncate text-sm font-semibold">
                {activeConversation.title}
              </h1>
              {scopeLabel ? (
                <p className="truncate text-[11px] text-muted-foreground">{scopeLabel}</p>
              ) : null}
            </div>
          ) : (
            <div className="flex flex-wrap items-center gap-2">
              <Label htmlFor="scope-type-select" className="text-xs text-muted-foreground">
                Scope:
              </Label>
              <select
                id="scope-type-select"
                value={scopeType}
                onChange={(e) => {
                  const nextType = e.target.value as "collection" | "document";
                  setScopeType(nextType);
                  setSelectedScopeId("");
                }}
                className="h-8 rounded-md border border-border bg-card px-2.5 text-xs"
              >
                <option value="collection">Collection</option>
                <option value="document">Single Document</option>
              </select>

              <select
                aria-label="Knowledge source"
                value={selectedScopeId}
                onChange={(e) => setSelectedScopeId(e.target.value)}
                className="h-8 max-w-xs rounded-md border border-border bg-card px-2.5 text-xs"
              >
                <option value="">
                  {scopeType === "collection"
                    ? "Select a collection..."
                    : "Select a ready document..."}
                </option>
                {scopeType === "collection"
                  ? (collectionsData?.items ?? []).map((col) => (
                      <option key={col.id} value={col.id}>
                        {col.name} ({col.ready_document_count} ready)
                      </option>
                    ))
                  : (readyDocsData?.items ?? []).map((doc) => (
                      <option key={doc.id} value={doc.id}>
                        {doc.original_filename}
                      </option>
                    ))}
              </select>
            </div>
          )}

          <div className="flex items-center gap-2">
            <Label htmlFor="retrieval-mode-select" className="text-xs text-muted-foreground">
              Retrieval:
            </Label>
            <select
              id="retrieval-mode-select"
              value={retrievalMode}
              onChange={(e) => setRetrievalMode(e.target.value as RetrievalMode)}
              className="h-8 rounded-md border border-border bg-card px-2.5 text-xs"
            >
              <option value="hybrid">Hybrid (RRF)</option>
              <option value="vector">Vector (pgvector)</option>
              <option value="keyword">Keyword (FTS)</option>
            </select>
          </div>
        </div>

        {/* Messages Thread */}
        <div className="flex-1 overflow-y-auto px-4 py-6 md:px-8">
          <div className="mx-auto max-w-2xl space-y-6">
            {messagesLoading && activeConvId ? (
              <div className="space-y-4">
                <Skeleton className="h-14 w-3/4 ml-auto" />
                <Skeleton className="h-24 w-full" />
              </div>
            ) : !activeConvId && !streaming ? (
              <EmptyState
                icon={MessageSquare}
                title="Ask a grounded research question"
                description="Every claim is verified against your selected documents with exact page citations—or refused if unsupported."
              />
            ) : (
              <>
                {(activeConversation?.messages ?? []).map((msg) =>
                  msg.role === "user" ? (
                    <div key={msg.id} className="flex justify-end">
                      <div className="max-w-[85%] rounded-lg bg-muted px-4 py-2.5 text-sm text-foreground">
                        {msg.content}
                      </div>
                    </div>
                  ) : (
                    <div
                      key={msg.id}
                      className="rounded-lg border border-border bg-card p-4 shadow-sm space-y-2"
                    >
                      {msg.rewritten_query &&
                      msg.rewritten_query.toLowerCase() !== msg.content.toLowerCase() ? (
                        <p className="text-[11px] text-muted-foreground">
                          Search query: <span className="italic">{msg.rewritten_query}</span>
                        </p>
                      ) : null}
                      <CitedAnswer
                        content={msg.content}
                        isRefusal={msg.is_refusal}
                        citations={msg.citations}
                        activeCitationId={panelOpen ? selectedCitation?.id : null}
                        onSelectCitation={(c) => handleOpenCitation(c, msg.citations)}
                      />
                    </div>
                  )
                )}

                {streaming ? (
                  <>
                    <div className="flex justify-end">
                      <div className="max-w-[85%] rounded-lg bg-muted px-4 py-2.5 text-sm text-foreground">
                        {streaming.question}
                      </div>
                    </div>
                    <div className="rounded-lg border border-border bg-card p-4 shadow-sm space-y-2">
                      {!streaming.answerSoFar ? (
                        <div className="flex items-center gap-2 text-xs text-muted-foreground">
                          <Loader2 className="h-3.5 w-3.5 animate-spin text-accent" />
                          Retrieving & verifying source passages...
                        </div>
                      ) : (
                        <CitedAnswer
                          content={streaming.answerSoFar}
                          isRefusal={streaming.isRefusal}
                          citations={streaming.citations}
                          activeCitationId={selectedCitation?.id}
                          onSelectCitation={(c) =>
                            handleOpenCitation(c, streaming.citations)
                          }
                        />
                      )}
                    </div>
                  </>
                ) : null}
                <div ref={messagesEndRef} />
              </>
            )}
          </div>
        </div>

        {/* Question Composer */}
        <div className="border-t border-border bg-card px-4 py-3 md:px-8">
          <form
            onSubmit={composerForm.handleSubmit(handleSendQuestion)}
            className="mx-auto flex max-w-2xl items-end gap-2"
          >
            <div className="flex-1 space-y-1">
              <Textarea
                rows={2}
                placeholder="Ask a question about your documents... (Enter to send, Shift+Enter for newline)"
                aria-label="Question input"
                disabled={Boolean(streaming)}
                className="min-h-[52px] resize-none"
                {...composerForm.register("question")}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !e.shiftKey) {
                    e.preventDefault();
                    void composerForm.handleSubmit(handleSendQuestion)();
                  }
                }}
              />
              {composerForm.formState.errors.question ? (
                <p role="alert" className="text-xs text-red-600">
                  {composerForm.formState.errors.question.message}
                </p>
              ) : null}
            </div>
            <Button
              type="submit"
              variant="accent"
              disabled={Boolean(streaming)}
              aria-label="Send question"
            >
              {streaming ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <Send className="h-4 w-4" />
              )}
              Send
            </Button>
          </form>
        </div>
      </div>

      {/* Right Citation Panel + Original Document Viewer */}
      {panelOpen ? (
        <CitationPanel
          citations={panelCitations}
          selectedCitation={selectedCitation}
          onSelectCitation={(c) => setSelectedCitation(c)}
          onClose={() => setPanelOpen(false)}
        />
      ) : null}

      {/* Rename Conversation Dialog */}
      <Dialog
        open={Boolean(renamingConv)}
        onOpenChange={(open) => {
          if (!open) setRenamingConv(null);
        }}
      >
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Rename conversation</DialogTitle>
          </DialogHeader>
          <form
            className="mt-3 space-y-4"
            onSubmit={renameForm.handleSubmit((vals) => {
              if (!renamingConv) return;
              renameMutation.mutate(
                { conversationId: renamingConv.id, title: vals.title },
                { onSuccess: () => setRenamingConv(null) }
              );
            })}
          >
            <div className="space-y-1.5">
              <Label htmlFor="conv-rename-input">Title</Label>
              <Input id="conv-rename-input" {...renameForm.register("title")} />
              {renameForm.formState.errors.title ? (
                <p role="alert" className="text-xs text-red-600">
                  {renameForm.formState.errors.title.message}
                </p>
              ) : null}
            </div>
            <DialogFooter>
              <Button variant="outline" onClick={() => setRenamingConv(null)}>
                Cancel
              </Button>
              <Button type="submit" disabled={renameMutation.isPending}>
                Save
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      {/* Delete Conversation Confirmation */}
      <ConfirmDialog
        open={Boolean(deletingConv)}
        onOpenChange={(open) => {
          if (!open) setDeletingConv(null);
        }}
        title="Delete conversation?"
        description={
          deletingConv
            ? `"${deletingConv.title}" and its message history will be permanently deleted.`
            : ""
        }
        isPending={deleteMutation.isPending}
        onConfirm={() => {
          if (!deletingConv) return;
          const targetId = deletingConv.id;
          deleteMutation.mutate(targetId, {
            onSuccess: () => {
              setDeletingConv(null);
              if (activeConvId === targetId) {
                setActiveConvId(null);
                setPanelOpen(false);
                router.replace("/chat");
              }
            },
          });
        }}
      />
    </div>
  );
}
