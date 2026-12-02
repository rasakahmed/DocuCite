"use client";

import {
  AlertCircle,
  ArrowRight,
  FileText,
  FolderKanban,
  Layers,
  Loader2,
  MessageSquare,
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
    <div className="mx-auto max-w-5xl space-y-6 px-6 py-7">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Dashboard</h1>
          <p className="text-sm text-muted-foreground">
            Overview of your indexed documents, collections, and research sessions.
          </p>
        </div>
        <div className="flex items-center gap-2">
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
          className="flex items-center justify-between rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-900"
        >
          <span className="flex items-center gap-2">
            <AlertCircle className="h-4 w-4 text-red-600" />
            {error instanceof Error ? error.message : "Failed to load dashboard."}
          </span>
          <Button size="sm" variant="outline" onClick={() => void refetch()}>
            Retry
          </Button>
        </div>
      ) : null}

      {/* Stat Cards */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {isLoading ? (
          Array.from({ length: 4 }).map((_, idx) => (
            <Card key={idx}>
              <CardHeader className="pb-2">
                <Skeleton className="h-3.5 w-24" />
              </CardHeader>
              <CardContent>
                <Skeleton className="h-7 w-14" />
                <Skeleton className="mt-2 h-3 w-28" />
              </CardContent>
            </Card>
          ))
        ) : data ? (
          <>
            <Card>
              <CardHeader className="flex flex-row items-center justify-between pb-2 space-y-0">
                <CardDescription className="text-xs font-medium">Documents</CardDescription>
                <FileText className="h-4 w-4 text-muted-foreground" />
              </CardHeader>
              <CardContent>
                <div className="text-2xl font-semibold">{data.counts.documents_total}</div>
                <p className="mt-1 text-xs text-muted-foreground">
                  {data.counts.documents_ready} ready
                  {data.counts.documents_failed > 0
                    ? ` · ${data.counts.documents_failed} failed`
                    : ""}
                </p>
              </CardContent>
            </Card>

            <Card>
              <CardHeader className="flex flex-row items-center justify-between pb-2 space-y-0">
                <CardDescription className="text-xs font-medium">Indexed Chunks</CardDescription>
                <Layers className="h-4 w-4 text-muted-foreground" />
              </CardHeader>
              <CardContent>
                <div className="text-2xl font-semibold">{data.counts.chunks_total}</div>
                <p className="mt-1 text-xs text-muted-foreground">
                  pgvector + full-text indexed
                </p>
              </CardContent>
            </Card>

            <Card>
              <CardHeader className="flex flex-row items-center justify-between pb-2 space-y-0">
                <CardDescription className="text-xs font-medium">Collections</CardDescription>
                <FolderKanban className="h-4 w-4 text-muted-foreground" />
              </CardHeader>
              <CardContent>
                <div className="text-2xl font-semibold">{data.counts.collections_total}</div>
                <p className="mt-1 text-xs text-muted-foreground">
                  Independent knowledge bases
                </p>
              </CardContent>
            </Card>

            <Card>
              <CardHeader className="flex flex-row items-center justify-between pb-2 space-y-0">
                <CardDescription className="text-xs font-medium">Conversations</CardDescription>
                <MessageSquare className="h-4 w-4 text-muted-foreground" />
              </CardHeader>
              <CardContent>
                <div className="text-2xl font-semibold">{data.counts.conversations_total}</div>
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
        <Card className="border-blue-200 bg-blue-50/40">
          <CardHeader className="pb-2">
            <CardTitle className="flex items-center gap-2 text-sm text-blue-950">
              <Loader2 className="h-4 w-4 animate-spin text-blue-600" />
              Processing {data.active_documents.length}{" "}
              {data.active_documents.length === 1 ? "document" : "documents"} in background
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-1.5">
            {data.active_documents.map((doc) => (
              <div
                key={doc.id}
                className="flex items-center justify-between text-xs text-blue-900"
              >
                <span className="truncate font-medium">{doc.original_filename}</span>
                <span className="text-blue-700">
                  Stage: {doc.latest_job?.stage ?? doc.status}
                </span>
              </div>
            ))}
          </CardContent>
        </Card>
      ) : null}

      {/* Recent Documents & Conversations */}
      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0">
            <div>
              <CardTitle>Recent Documents</CardTitle>
              <CardDescription>Latest uploaded PDF and TXT sources</CardDescription>
            </div>
            <Link
              href="/documents"
              className="inline-flex items-center gap-1 text-xs font-medium text-muted-foreground hover:text-foreground"
            >
              View all <ArrowRight className="h-3 w-3" />
            </Link>
          </CardHeader>
          <CardContent>
            {isLoading ? (
              <div className="space-y-3">
                <Skeleton className="h-10 w-full" />
                <Skeleton className="h-10 w-full" />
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
              <ul className="divide-y divide-border">
                {data?.recent_documents.map((doc) => (
                  <li
                    key={doc.id}
                    className="flex items-center justify-between gap-3 py-2.5 first:pt-0 last:pb-0"
                  >
                    <div className="min-w-0">
                      <p className="truncate text-sm font-medium">{doc.original_filename}</p>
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

        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0">
            <div>
              <CardTitle>Recent Conversations</CardTitle>
              <CardDescription>Continue previous research sessions</CardDescription>
            </div>
            <Link
              href="/chat"
              className="inline-flex items-center gap-1 text-xs font-medium text-muted-foreground hover:text-foreground"
            >
              Open chat <ArrowRight className="h-3 w-3" />
            </Link>
          </CardHeader>
          <CardContent>
            {isLoading ? (
              <div className="space-y-3">
                <Skeleton className="h-10 w-full" />
                <Skeleton className="h-10 w-full" />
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
              <ul className="divide-y divide-border">
                {data?.recent_conversations.map((conv) => (
                  <li key={conv.id} className="py-2.5 first:pt-0 last:pb-0">
                    <Link
                      href={`/chat?c=${conv.id}`}
                      className="flex items-center justify-between gap-3 rounded-md transition-colors hover:bg-muted/50"
                    >
                      <div className="min-w-0">
                        <p className="truncate text-sm font-medium">{conv.title}</p>
                        <p className="text-xs text-muted-foreground">
                          {conv.message_count} messages · {formatShortDate(conv.updated_at)}
                        </p>
                      </div>
                      <ArrowRight className="h-3.5 w-3.5 shrink-0 text-muted-foreground" />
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
