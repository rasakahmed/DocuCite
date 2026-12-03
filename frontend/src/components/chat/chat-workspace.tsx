"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useQueryClient } from "@tanstack/react-query";
import {
  ArrowUp,
  BookOpenCheck,
  Loader2,
  Pencil,
  Plus,
  Sparkles,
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

const STARTER_PROMPTS = [
  "Summarize the main architecture and core conclusions across these sources.",
  "What mandatory security requirements or protocol constraints are specified?",
  "Compare the key methods, metrics, or definitions with page citations.",
] as const;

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
    <div className="flex h-[calc(100vh-3.5rem)] overflow-hidden md:h-screen md:gap-3 md:p-3">
      {/* Pane 1: Floating Notebook History Studio Card */}
      <div className="hidden w-64 shrink-0 flex-col overflow-hidden rounded-3xl border border-border/75 bg-card shadow-[0_1px_3px_rgba(15,23,42,0.04)] dark:shadow-none xl:flex">
        <div className="flex items-center justify-between border-b border-border/70 px-4 py-3.5">
          <span className="text-xs font-bold uppercase tracking-wider text-muted-foreground">
            Notebooks
          </span>
          <Button
            size="sm"
            variant="outline"
            className="h-7 px-2.5 text-xs"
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

        <div className="flex-1 space-y-1 overflow-y-auto p-2.5">
          {convsLoading ? (
            <div className="space-y-2 p-1">
              <Skeleton className="h-10 w-full rounded-2xl" />
              <Skeleton className="h-10 w-full rounded-2xl" />
            </div>
          ) : (conversationsData?.items ?? []).length === 0 ? (
            <p className="px-3 py-8 text-center text-xs leading-relaxed text-muted-foreground">
              No saved notebook sessions yet.
            </p>
          ) : (
            conversationsData?.items.map((conv) => {
              const active = conv.id === activeConvId;
              return (
                <div
                  key={conv.id}
                  className={`group flex items-center justify-between rounded-2xl px-3 py-2.5 text-xs transition-all ${
                    active
                      ? "bg-accent/12 font-semibold text-foreground"
                      : "text-muted-foreground hover:bg-muted/60 hover:text-foreground"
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
                      className="rounded-full p-1 hover:bg-background"
                    >
                      <Pencil className="h-3 w-3" />
                    </button>
                    <button
                      type="button"
                      aria-label={`Delete ${conv.title}`}
                      onClick={() => setDeletingConv(conv)}
                      className="rounded-full p-1 hover:bg-background hover:text-red-500"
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

      {/* Pane 2: Floating Center Grounded Notebook Chat Studio */}
      <div className="flex min-w-0 flex-1 flex-col overflow-hidden bg-card md:rounded-3xl md:border md:border-border/75 shadow-[0_1px_3px_rgba(15,23,42,0.04)] dark:shadow-none">
        {/* Frosted Studio Top Toolbar */}
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border/70 bg-card/90 px-5 py-3 backdrop-blur-md">
          {activeConvId && activeConversation ? (
            <div className="min-w-0">
              <h1 className="truncate text-sm font-bold tracking-tight">
                {activeConversation.title}
              </h1>
              {scopeLabel ? (
                <p className="truncate text-[11px] font-medium text-accent">{scopeLabel}</p>
              ) : null}
            </div>
          ) : (
            <div className="flex flex-wrap items-center gap-2">
              <Label htmlFor="scope-type-select" className="text-xs font-medium text-muted-foreground">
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
                className="h-8 rounded-full border border-border/85 bg-muted/45 px-3 text-xs font-medium text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              >
                <option value="collection">Collection</option>
                <option value="document">Single Document</option>
              </select>

              <select
                aria-label="Knowledge source"
                value={selectedScopeId}
                onChange={(e) => setSelectedScopeId(e.target.value)}
                className="h-8 max-w-xs rounded-full border border-border/85 bg-muted/45 px-3 text-xs font-medium text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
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
            <Label htmlFor="retrieval-mode-select" className="text-xs font-medium text-muted-foreground">
              Retrieval:
            </Label>
            <select
              id="retrieval-mode-select"
              value={retrievalMode}
              onChange={(e) => setRetrievalMode(e.target.value as RetrievalMode)}
              className="h-8 rounded-full border border-border/85 bg-muted/45 px-3 text-xs font-medium text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            >
              <option value="hybrid">Hybrid (RRF)</option>
              <option value="vector">Vector (pgvector)</option>
              <option value="keyword">Keyword (FTS)</option>
            </select>

            {panelCitations.length > 0 && !panelOpen ? (
              <Button
                variant="outline"
                size="sm"
                className="h-8 gap-1.5 text-xs"
                onClick={() => setPanelOpen(true)}
              >
                <BookOpenCheck className="h-3.5 w-3.5 text-accent" />
                Sources ({panelCitations.length})
              </Button>
            ) : null}
          </div>
        </div>

        {/* Messages Thread / Notebook Guide */}
        <div className="flex-1 overflow-y-auto px-4 py-6 md:px-8">
          <div className="mx-auto max-w-2xl space-y-6">
            {messagesLoading && activeConvId ? (
              <div className="space-y-4">
                <Skeleton className="ml-auto h-14 w-3/4 rounded-3xl" />
                <Skeleton className="h-28 w-full rounded-2xl" />
              </div>
            ) : !activeConvId && !streaming ? (
              <div className="my-6 rounded-3xl border border-border/75 bg-background/55 p-7">
                <div className="mb-4 inline-flex items-center gap-2 rounded-full bg-accent/12 px-3 py-1 text-xs font-semibold text-accent">
                  <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
                  Notebook Guide
                </div>
                <h2 className="text-xl font-bold tracking-tight text-foreground">
                  Ask a grounded question across your sources
                </h2>
                <p className="mt-1.5 text-sm leading-relaxed text-muted-foreground">
                  Answers are synthesized strictly from retrieved document passages, verified
                  against exact page numbers and quotes—or refused when evidence is absent.
                </p>

                <div className="mt-6 space-y-2">
                  <p className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                    Suggested research prompts
                  </p>
                  <div className="grid gap-2">
                    {STARTER_PROMPTS.map((prompt) => (
                      <button
                        key={prompt}
                        type="button"
                        onClick={() => {
                          composerForm.setValue("question", prompt, {
                            shouldValidate: true,
                          });
                        }}
                        className="flex items-center justify-between gap-3 rounded-2xl border border-border/80 bg-card px-4 py-3 text-left text-xs font-medium text-foreground transition-all hover:border-accent/50 hover:bg-accent/5"
                      >
                        <span>{prompt}</span>
                        <ArrowUp className="h-3.5 w-3.5 shrink-0 rotate-45 text-accent" />
                      </button>
                    ))}
                  </div>
                </div>
              </div>
            ) : (
              <>
                {(activeConversation?.messages ?? []).map((msg) =>
                  msg.role === "user" ? (
                    <div key={msg.id} className="flex justify-end">
                      <div className="max-w-[85%] rounded-3xl rounded-br-md border border-accent/20 bg-accent/10 px-4 py-3 text-sm leading-relaxed text-foreground">
                        {msg.content}
                      </div>
                    </div>
                  ) : (
                    <div
                      key={msg.id}
                      className="space-y-3 rounded-3xl border border-border/75 bg-background/45 p-5"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="inline-flex items-center gap-1.5 text-[11px] font-semibold text-accent">
                          <Sparkles className="h-3 w-3" aria-hidden="true" />
                          DocuCite Grounded Note
                        </span>
                        {msg.rewritten_query &&
                        msg.rewritten_query.toLowerCase() !== msg.content.toLowerCase() ? (
                          <span className="truncate max-w-xs text-[11px] text-muted-foreground">
                            Query: <span className="italic">{msg.rewritten_query}</span>
                          </span>
                        ) : null}
                      </div>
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
                      <div className="max-w-[85%] rounded-3xl rounded-br-md border border-accent/20 bg-accent/10 px-4 py-3 text-sm leading-relaxed text-foreground">
                        {streaming.question}
                      </div>
                    </div>
                    <div className="space-y-3 rounded-3xl border border-border/75 bg-background/45 p-5">
                      {!streaming.answerSoFar ? (
                        <div className="flex items-center gap-2.5 text-xs font-medium text-muted-foreground">
                          <Loader2 className="h-4 w-4 animate-spin text-accent" />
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

        {/* NotebookLM Floating Pill Composer */}
        <div className="bg-card/85 px-4 pb-4 pt-2 md:px-8">
          <form
            onSubmit={composerForm.handleSubmit(handleSendQuestion)}
            className="mx-auto max-w-2xl"
          >
            <div className="flex items-end gap-2 rounded-3xl border border-border/85 bg-background/65 p-2 pl-4 shadow-xs transition-all focus-within:border-accent/55 focus-within:bg-card focus-within:ring-2 focus-within:ring-accent/20">
              <Textarea
                rows={1}
                placeholder="Ask a question about your documents... (Enter to send)"
                aria-label="Question input"
                disabled={Boolean(streaming)}
                className="min-h-[40px] max-h-36 flex-1 resize-none border-0 bg-transparent px-0 py-2 shadow-none focus-visible:bg-transparent focus-visible:ring-0"
                {...composerForm.register("question")}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !e.shiftKey) {
                    e.preventDefault();
                    void composerForm.handleSubmit(handleSendQuestion)();
                  }
                }}
              />
              <Button
                type="submit"
                variant="accent"
                size="sm"
                className="h-9 shrink-0 px-4"
                disabled={Boolean(streaming)}
                aria-label="Send question"
              >
                {streaming ? (
                  <Loader2 className="h-4 w-4 animate-spin" />
                ) : (
                  <ArrowUp className="h-4 w-4" />
                )}
                Send
              </Button>
            </div>
            {composerForm.formState.errors.question ? (
              <p role="alert" className="mt-1.5 pl-3 text-xs text-red-600 dark:text-red-400">
                {composerForm.formState.errors.question.message}
              </p>
            ) : null}
          </form>
        </div>
      </div>

      {/* Pane 3: Right Floating Citation Source Studio + PDF Viewer */}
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
                <p role="alert" className="text-xs text-red-600 dark:text-red-400">
                  {renameForm.formState.errors.title.message}
                </p>
              ) : null}
            </div>
            <DialogFooter>
              <Button variant="outline" onClick={() => setRenamingConv(null)}>
                Cancel
              </Button>
              <Button type="submit" variant="accent" disabled={renameMutation.isPending}>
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
            ? `"${deletingConv.title}" and all its messages will be permanently deleted.`
            : ""
        }
        isPending={deleteMutation.isPending}
        onConfirm={() => {
          if (!deletingConv) return;
          deleteMutation.mutate(deletingConv.id, {
            onSuccess: () => {
              if (activeConvId === deletingConv.id) {
                setActiveConvId(null);
                setPanelOpen(false);
                router.replace("/chat");
              }
              setDeletingConv(null);
            },
          });
        }}
      />
    </div>
  );
}
