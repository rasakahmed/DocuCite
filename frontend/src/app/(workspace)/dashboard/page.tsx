"use client";

import {
  AlertCircle,
  ArrowRight,
  FileText,
  FolderKanban,
  Layers,
  Loader2,
  MessageSquare,
  Sparkles,
  Upload,
} from "lucide-react";
import Link from "next/link";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty-state";
import { Skeleton } from "@/components/ui/skeleton";
import { DocumentStatusBadge } from "@/components/ui/status-badge";
import { useDashboardSummary } from "@/hooks/use-dashboard";
import { formatBytes, formatShortDate } from "@/lib/format";

export default function DashboardPage() {
  const { data, isLoading, isError, error, refetch } = useDashboardSummary();

  return (
    <div className="mx-auto max-w-5xl space-y-7 px-6 py-8">
      {/* Studio Welcome Header */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="space-y-1">
          <div className="inline-flex items-center gap-1.5 rounded-full bg-accent/10 px-3 py-0.5 text-[11px] font-semibold text-accent">
            <Sparkles className="h-3 w-3" aria-hidden="true" />
            Research Overview
          </div>
          <h1 className="text-2xl font-bold tracking-tight">Dashboard</h1>
          <p className="text-sm text-muted-foreground">
            Overview of your indexed documents, collections, and verified research sessions.
          </p>
        </div>
        <div className="flex items-center gap-2.5">
          <Link href="/documents">
            <Button variant="outline" size="sm">
              <Upload className="h-3.5 w-3.5" />
              Upload documents
            </Button>
          </Link>
          <Link href="/chat">
            <Button variant="accent" size="sm">
              <MessageSquare className="h-3.5 w-3.5" />
              New chat
            </Button>
          </Link>
        </div>
      </div>

      {isError ? (
        <div
          role="alert"
          className="flex items-center justify-between rounded-2xl border border-red-200 bg-red-50 p-4 text-sm text-red-900 dark:border-red-500/30 dark:bg-red-500/12 dark:text-red-300"
        >
          <span className="flex items-center gap-2">
            <AlertCircle className="h-4 w-4 text-red-600 dark:text-red-400" />
            {error instanceof Error ? error.message : "Failed to load dashboard."}
          </span>
          <Button size="sm" variant="outline" onClick={() => void refetch()}>
            Retry
          </Button>
        </div>
      ) : null}

      {/* NotebookLM Bento Stat Cards */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {isLoading ? (
          Array.from({ length: 4 }).map((_, idx) => (
            <Card key={idx} className="bg-background/50">
              <CardHeader className="pb-2">
                <Skeleton className="h-3.5 w-24 rounded-full" />
              </CardHeader>
              <CardContent>
                <Skeleton className="h-7 w-14 rounded-lg" />
                <Skeleton className="mt-2 h-3 w-28 rounded-full" />
              </CardContent>
            </Card>
          ))
        ) : data ? (
          <>
            <Card className="bg-background/45 transition-colors hover:bg-background/80">
              <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
                <CardDescription className="text-xs font-semibold">Documents</CardDescription>
                <div className="flex h-8 w-8 items-center justify-center rounded-xl bg-indigo-500/12 text-indigo-600 dark:text-indigo-400">
                  <FileText className="h-4 w-4" />
                </div>
              </CardHeader>
              <CardContent>
                <div className="font-mono text-2xl font-bold">{data.counts.documents_total}</div>
                <p className="mt-1 text-xs text-muted-foreground">
                  {data.counts.documents_ready} ready
                  {data.counts.documents_failed > 0
                    ? ` · ${data.counts.documents_failed} failed`
                    : ""}
                </p>
              </CardContent>
            </Card>

            <Card className="bg-background/45 transition-colors hover:bg-background/80">
              <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
                <CardDescription className="text-xs font-semibold">Indexed Chunks</CardDescription>
                <div className="flex h-8 w-8 items-center justify-center rounded-xl bg-violet-500/12 text-violet-600 dark:text-violet-400">
                  <Layers className="h-4 w-4" />
                </div>
              </CardHeader>
              <CardContent>
                <div className="font-mono text-2xl font-bold">{data.counts.chunks_total}</div>
                <p className="mt-1 text-xs text-muted-foreground">
                  pgvector + full-text indexed
                </p>
              </CardContent>
            </Card>

            <Card className="bg-background/45 transition-colors hover:bg-background/80">
              <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
                <CardDescription className="text-xs font-semibold">Collections</CardDescription>
                <div className="flex h-8 w-8 items-center justify-center rounded-xl bg-emerald-500/12 text-emerald-600 dark:text-emerald-400">
                  <FolderKanban className="h-4 w-4" />
                </div>
              </CardHeader>
              <CardContent>
                <div className="font-mono text-2xl font-bold">{data.counts.collections_total}</div>
                <p className="mt-1 text-xs text-muted-foreground">
                  Independent notebooks
                </p>
              </CardContent>
            </Card>

            <Card className="bg-background/45 transition-colors hover:bg-background/80">
              <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
                <CardDescription className="text-xs font-semibold">Conversations</CardDescription>
                <div className="flex h-8 w-8 items-center justify-center rounded-xl bg-amber-500/12 text-amber-600 dark:text-amber-400">
                  <MessageSquare className="h-4 w-4" />
                </div>
              </CardHeader>
              <CardContent>
                <div className="font-mono text-2xl font-bold">
                  {data.counts.conversations_total}
                </div>
                <p className="mt-1 text-xs text-muted-foreground">
                  Persistent cited sessions
                </p>
              </CardContent>
            </Card>
          </>
        ) : null}
      </div>

      {/* Active Ingestion Jobs Banner */}
      {data && data.active_documents.length > 0 ? (
        <Card className="border-blue-200/90 bg-blue-50/60 dark:border-blue-500/30 dark:bg-blue-500/10">
          <CardHeader className="pb-2">
            <CardTitle className="flex items-center gap-2 text-sm text-blue-950 dark:text-blue-200">
              <Loader2 className="h-4 w-4 animate-spin text-blue-600 dark:text-blue-400" />
              Processing {data.active_documents.length}{" "}
              {data.active_documents.length === 1 ? "document" : "documents"} in background
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-1.5">
            {data.active_documents.map((doc) => (
              <div
                key={doc.id}
                className="flex items-center justify-between text-xs text-blue-900 dark:text-blue-200"
              >
                <span className="truncate font-medium">{doc.original_filename}</span>
                <span className="font-mono text-blue-700 dark:text-blue-300">
                  Stage: {doc.latest_job?.stage ?? doc.status}
                </span>
              </div>
            ))}
          </CardContent>
        </Card>
      ) : null}

      {/* Recent Documents & Conversations */}
      <div className="grid gap-6 lg:grid-cols-2">
        <Card className="bg-background/40">
          <CardHeader className="flex flex-row items-center justify-between space-y-0">
            <div>
              <CardTitle>Recent Sources</CardTitle>
              <CardDescription>Latest uploaded PDF and TXT documents</CardDescription>
            </div>
            <Link
              href="/documents"
              className="inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-xs font-semibold text-accent hover:bg-accent/10"
            >
              View all <ArrowRight className="h-3 w-3" />
            </Link>
          </CardHeader>
          <CardContent>
            {isLoading ? (
              <div className="space-y-3">
                <Skeleton className="h-11 w-full rounded-xl" />
                <Skeleton className="h-11 w-full rounded-xl" />
              </div>
            ) : data && data.recent_documents.length === 0 ? (
              <EmptyState
                icon={FileText}
                title="No documents yet"
                description="Upload PDF or TXT files to chunk and index them for grounded Q&A."
                action={
                  <Link href="/documents">
                    <Button size="sm" variant="outline">
                      Upload documents
                    </Button>
                  </Link>
                }
              />
            ) : (
              <ul className="space-y-2">
                {data?.recent_documents.map((doc) => (
                  <li
                    key={doc.id}
                    className="flex items-center justify-between gap-3 rounded-2xl border border-border/60 bg-card px-3.5 py-2.5 transition-colors hover:border-border"
                  >
                    <div className="min-w-0">
                      <p className="truncate text-sm font-semibold">{doc.original_filename}</p>
                      <p className="text-xs text-muted-foreground">
                        {formatBytes(doc.file_size_bytes)}
                        {doc.page_count ? ` · ${doc.page_count}p` : ""} ·{" "}
                        {formatShortDate(doc.created_at)}
                      </p>
                    </div>
                    <DocumentStatusBadge status={doc.status} />
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>

        <Card className="bg-background/40">
          <CardHeader className="flex flex-row items-center justify-between space-y-0">
            <div>
              <CardTitle>Recent Notebook Sessions</CardTitle>
              <CardDescription>Continue previous cited conversations</CardDescription>
            </div>
            <Link
              href="/chat"
              className="inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-xs font-semibold text-accent hover:bg-accent/10"
            >
              Open chat <ArrowRight className="h-3 w-3" />
            </Link>
          </CardHeader>
          <CardContent>
            {isLoading ? (
              <div className="space-y-3">
                <Skeleton className="h-11 w-full rounded-xl" />
                <Skeleton className="h-11 w-full rounded-xl" />
              </div>
            ) : data && data.recent_conversations.length === 0 ? (
              <EmptyState
                icon={MessageSquare}
                title="No conversations yet"
                description="Start a conversation over a collection or single document."
                action={
                  <Link href="/chat">
                    <Button size="sm" variant="outline">
                      Start chatting
                    </Button>
                  </Link>
                }
              />
            ) : (
              <ul className="space-y-2">
                {data?.recent_conversations.map((conv) => (
                  <li key={conv.id}>
                    <Link
                      href={`/chat?c=${conv.id}`}
                      className="flex items-center justify-between gap-3 rounded-2xl border border-border/60 bg-card px-3.5 py-2.5 transition-all hover:border-accent/40 hover:bg-accent/5"
                    >
                      <div className="min-w-0">
                        <p className="truncate text-sm font-semibold">{conv.title}</p>
                        <p className="text-xs text-muted-foreground">
                          {conv.message_count} messages · {formatShortDate(conv.updated_at)}
                        </p>
                      </div>
                      <ArrowRight className="h-4 w-4 shrink-0 text-muted-foreground" />
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
