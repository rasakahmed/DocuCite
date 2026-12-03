"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import {
  FolderKanban,
  FolderPlus,
  MessageSquare,
  Pencil,
  Plus,
  Trash2,
  X,
} from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { useForm } from "react-hook-form";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { EmptyState } from "@/components/ui/empty-state";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { DocumentStatusBadge } from "@/components/ui/status-badge";
import { Textarea } from "@/components/ui/textarea";
import {
  useAddDocumentsToCollection,
  useCollectionDetail,
  useCollections,
  useCreateCollection,
  useDeleteCollection,
  useRemoveDocumentFromCollection,
  useUpdateCollection,
} from "@/hooks/use-collections";
import { useDocuments } from "@/hooks/use-documents";
import { formatBytes } from "@/lib/format";
import {
  type CollectionFormValues,
  collectionFormSchema,
} from "@/lib/validations/schemas";
import type { CollectionSummary } from "@/types/api";

export default function CollectionsPage() {
  const { data: listData, isLoading } = useCollections();
  const { data: allDocsData } = useDocuments();

  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [createOpen, setCreateOpen] = useState(false);
  const [editingCol, setEditingCol] = useState<CollectionSummary | null>(null);
  const [deletingCol, setDeletingCol] = useState<CollectionSummary | null>(null);
  const [addDocsOpen, setAddDocsOpen] = useState(false);
  const [checkedDocIds, setCheckedDocIds] = useState<string[]>([]);

  useEffect(() => {
    const items = listData?.items ?? [];
    if (!selectedId && items.length > 0) {
      setSelectedId(items[0].id);
    } else if (selectedId && !items.some((c) => c.id === selectedId)) {
      setSelectedId(items[0]?.id ?? null);
    }
  }, [listData, selectedId]);

  const { data: detail, isLoading: detailLoading } = useCollectionDetail(selectedId);

  const createMutation = useCreateCollection();
  const updateMutation = useUpdateCollection();
  const deleteMutation = useDeleteCollection();
  const addDocsMutation = useAddDocumentsToCollection();
  const removeDocMutation = useRemoveDocumentFromCollection();

  const createForm = useForm<CollectionFormValues>({
    resolver: zodResolver(collectionFormSchema),
    defaultValues: { name: "", description: "" },
  });

  const editForm = useForm<CollectionFormValues>({
    resolver: zodResolver(collectionFormSchema),
    defaultValues: { name: "", description: "" },
  });

  useEffect(() => {
    if (editingCol) {
      editForm.reset({
        name: editingCol.name,
        description: editingCol.description ?? "",
      });
    }
  }, [editingCol, editForm]);

  const memberIds = new Set((detail?.documents ?? []).map((d) => d.id));
  const availableDocs = (allDocsData?.items ?? []).filter((d) => !memberIds.has(d.id));

  return (
    <div className="mx-auto max-w-5xl space-y-6 px-6 py-8">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="space-y-1">
          <h1 className="text-2xl font-bold tracking-tight">Collections</h1>
          <p className="text-sm text-muted-foreground">
            Group sources into independent notebooks for multi-document research and synthesis.
          </p>
        </div>
        <Button
          variant="accent"
          size="sm"
          onClick={() => {
            createForm.reset({ name: "", description: "" });
            setCreateOpen(true);
          }}
        >
          <FolderPlus className="h-3.5 w-3.5" />
          New collection
        </Button>
      </div>

      {isLoading ? (
        <div className="grid gap-6 md:grid-cols-3">
          <Skeleton className="h-48 rounded-2xl" />
          <Skeleton className="h-64 rounded-2xl md:col-span-2" />
        </div>
      ) : !listData || listData.items.length === 0 ? (
        <EmptyState
          icon={FolderKanban}
          title="No collections created yet"
          description="Create a collection to organize documents by course, project, or paper topic."
          action={
            <Button size="sm" variant="accent" onClick={() => setCreateOpen(true)}>
              Create your first collection
            </Button>
          }
        />
      ) : (
        <div className="grid gap-6 md:grid-cols-3">
          {/* Left Collections List */}
          <div className="space-y-2.5">
            {listData.items.map((col) => {
              const active = col.id === selectedId;
              return (
                <button
                  key={col.id}
                  type="button"
                  onClick={() => setSelectedId(col.id)}
                  className={`w-full rounded-2xl border p-4 text-left transition-all ${
                    active
                      ? "border-accent/55 bg-accent/8 shadow-xs"
                      : "border-border/75 bg-background/45 hover:border-border hover:bg-card"
                  }`}
                >
                  <p className="truncate text-sm font-semibold">{col.name}</p>
                  {col.description ? (
                    <p className="mt-0.5 line-clamp-1 text-xs text-muted-foreground">
                      {col.description}
                    </p>
                  ) : null}
                  <p className="mt-2.5 font-mono text-[11px] text-muted-foreground">
                    {col.ready_document_count}/{col.document_count} ready sources
                  </p>
                </button>
              );
            })}
          </div>

          {/* Right Selected Collection Workspace */}
          <Card className="bg-background/40 md:col-span-2">
            {detailLoading || !detail ? (
              <CardContent className="space-y-3 p-6">
                <Skeleton className="h-6 w-48" />
                <Skeleton className="h-4 w-72" />
                <Skeleton className="h-24 w-full" />
              </CardContent>
            ) : (
              <>
                <CardHeader className="flex flex-wrap items-start justify-between gap-3 sm:flex-row space-y-0">
                  <div className="space-y-1">
                    <CardTitle>{detail.name}</CardTitle>
                    <CardDescription>
                      {detail.description || "No description provided."}
                    </CardDescription>
                  </div>
                  <div className="flex flex-wrap items-center gap-1.5">
                    <Link href={`/chat?collection=${detail.id}`}>
                      <Button
                        size="sm"
                        variant="accent"
                        disabled={detail.ready_document_count === 0}
                        title={
                          detail.ready_document_count === 0
                            ? "Add at least one ready document to chat"
                            : "Ask questions across this collection"
                        }
                      >
                        <MessageSquare className="h-3.5 w-3.5" />
                        Chat
                      </Button>
                    </Link>
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => {
                        setCheckedDocIds([]);
                        setAddDocsOpen(true);
                      }}
                    >
                      <Plus className="h-3.5 w-3.5" />
                      Add docs
                    </Button>
                    <Button
                      size="icon"
                      variant="ghost"
                      aria-label="Edit collection"
                      onClick={() => setEditingCol(detail)}
                    >
                      <Pencil className="h-4 w-4 text-muted-foreground" />
                    </Button>
                    <Button
                      size="icon"
                      variant="ghost"
                      aria-label="Delete collection"
                      onClick={() => setDeletingCol(detail)}
                    >
                      <Trash2 className="h-4 w-4 text-muted-foreground hover:text-red-600" />
                    </Button>
                  </div>
                </CardHeader>

                <CardContent>
                  {detail.documents.length === 0 ? (
                    <EmptyState
                      icon={FolderKanban}
                      title="Collection is empty"
                      description="Attach existing documents from your library or upload directly into this collection."
                      action={
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => {
                            setCheckedDocIds([]);
                            setAddDocsOpen(true);
                          }}
                        >
                          Attach documents
                        </Button>
                      }
                    />
                  ) : (
                    <ul className="divide-y divide-border">
                      {detail.documents.map((doc) => (
                        <li
                          key={doc.id}
                          className="flex items-center justify-between gap-3 py-3 first:pt-0 last:pb-0"
                        >
                          <div className="min-w-0">
                            <p className="truncate text-sm font-medium">
                              {doc.original_filename}
                            </p>
                            <p className="text-xs text-muted-foreground">
                              {formatBytes(doc.file_size_bytes)}
                              {doc.page_count ? ` · ${doc.page_count}p` : ""}
                            </p>
                          </div>
                          <div className="flex items-center gap-2">
                            <DocumentStatusBadge status={doc.status} />
                            <Button
                              variant="ghost"
                              size="icon"
                              aria-label={`Remove ${doc.original_filename} from collection`}
                              disabled={removeDocMutation.isPending}
                              onClick={() =>
                                removeDocMutation.mutate({
                                  collectionId: detail.id,
                                  documentId: doc.id,
                                })
                              }
                            >
                              <X className="h-4 w-4 text-muted-foreground" />
                            </Button>
                          </div>
                        </li>
                      ))}
                    </ul>
                  )}
                </CardContent>
              </>
            )}
          </Card>
        </div>
      )}

      {/* Create Collection Dialog */}
      <Dialog open={createOpen} onOpenChange={setCreateOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Create collection</DialogTitle>
            <DialogDescription>
              A collection forms an independent knowledge base for grounded chat.
            </DialogDescription>
          </DialogHeader>
          <form
            className="mt-3 space-y-4"
            onSubmit={createForm.handleSubmit((vals) => {
              createMutation.mutate(
                { name: vals.name, description: vals.description || null },
                {
                  onSuccess: (created) => {
                    setSelectedId(created.id);
                    setCreateOpen(false);
                  },
                }
              );
            })}
          >
            <div className="space-y-1.5">
              <Label htmlFor="col-create-name">Name</Label>
              <Input
                id="col-create-name"
                placeholder="e.g. Distributed Systems Papers"
                {...createForm.register("name")}
              />
              {createForm.formState.errors.name ? (
                <p role="alert" className="text-xs text-red-600">
                  {createForm.formState.errors.name.message}
                </p>
              ) : null}
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="col-create-desc">Description (optional)</Label>
              <Textarea
                id="col-create-desc"
                placeholder="Notes on what belongs in this collection..."
                {...createForm.register("description")}
              />
            </div>
            <DialogFooter>
              <Button
                variant="outline"
                onClick={() => setCreateOpen(false)}
                disabled={createMutation.isPending}
              >
                Cancel
              </Button>
              <Button type="submit" disabled={createMutation.isPending}>
                {createMutation.isPending ? "Creating..." : "Create"}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      {/* Edit / Rename Collection Dialog */}
      <Dialog
        open={Boolean(editingCol)}
        onOpenChange={(open) => {
          if (!open) setEditingCol(null);
        }}
      >
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Edit collection</DialogTitle>
            <DialogDescription>Update collection name or description.</DialogDescription>
          </DialogHeader>
          <form
            className="mt-3 space-y-4"
            onSubmit={editForm.handleSubmit((vals) => {
              if (!editingCol) return;
              updateMutation.mutate(
                {
                  collectionId: editingCol.id,
                  payload: { name: vals.name, description: vals.description || null },
                },
                { onSuccess: () => setEditingCol(null) }
              );
            })}
          >
            <div className="space-y-1.5">
              <Label htmlFor="col-edit-name">Name</Label>
              <Input id="col-edit-name" {...editForm.register("name")} />
              {editForm.formState.errors.name ? (
                <p role="alert" className="text-xs text-red-600">
                  {editForm.formState.errors.name.message}
                </p>
              ) : null}
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="col-edit-desc">Description</Label>
              <Textarea id="col-edit-desc" {...editForm.register("description")} />
            </div>
            <DialogFooter>
              <Button variant="outline" onClick={() => setEditingCol(null)}>
                Cancel
              </Button>
              <Button type="submit" disabled={updateMutation.isPending}>
                Save changes
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      {/* Add Documents Dialog */}
      <Dialog open={addDocsOpen} onOpenChange={setAddDocsOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Add documents to collection</DialogTitle>
            <DialogDescription>
              Select documents from your library to include in {detail?.name}.
            </DialogDescription>
          </DialogHeader>
          <div className="mt-3 max-h-64 space-y-2 overflow-y-auto">
            {availableDocs.length === 0 ? (
              <p className="py-4 text-center text-xs text-muted-foreground">
                All uploaded documents are already in this collection (or upload new ones on
                the Documents page).
              </p>
            ) : (
              availableDocs.map((doc) => {
                const checked = checkedDocIds.includes(doc.id);
                return (
                  <label
                    key={doc.id}
                    className="flex cursor-pointer items-center justify-between gap-3 rounded-md border border-border p-2.5 text-xs hover:bg-muted/40"
                  >
                    <span className="flex min-w-0 items-center gap-2.5">
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={(e) => {
                          setCheckedDocIds((prev) =>
                            e.target.checked
                              ? [...prev, doc.id]
                              : prev.filter((id) => id !== doc.id)
                          );
                        }}
                      />
                      <span className="truncate font-medium">{doc.original_filename}</span>
                    </span>
                    <DocumentStatusBadge status={doc.status} />
                  </label>
                );
              })
            )}
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setAddDocsOpen(false)}>
              Cancel
            </Button>
            <Button
              disabled={checkedDocIds.length === 0 || addDocsMutation.isPending || !detail}
              onClick={() => {
                if (!detail) return;
                addDocsMutation.mutate(
                  { collectionId: detail.id, documentIds: checkedDocIds },
                  { onSuccess: () => setAddDocsOpen(false) }
                );
              }}
            >
              Add {checkedDocIds.length > 0 ? `(${checkedDocIds.length})` : ""}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* Delete Collection Confirmation */}
      <ConfirmDialog
        open={Boolean(deletingCol)}
        onOpenChange={(open) => {
          if (!open) setDeletingCol(null);
        }}
        title="Delete collection?"
        description={
          deletingCol
            ? `"${deletingCol.name}" and its conversations will be deleted. Your underlying uploaded documents will remain in your Documents library.`
            : ""
        }
        isPending={deleteMutation.isPending}
        onConfirm={() => {
          if (!deletingCol) return;
          deleteMutation.mutate(deletingCol.id, {
            onSuccess: () => setDeletingCol(null),
          });
        }}
      />
    </div>
  );
}
