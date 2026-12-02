"use client";

import { AlertCircle, CheckCircle2, Database, RefreshCw } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { useBackendReadiness } from "@/hooks/use-backend-health";

export function SystemStatusCard() {
  const { data, isLoading, isError, error, refetch, isFetching } = useBackendReadiness();

  return (
    <Card>
      <CardHeader className="flex flex-row items-start justify-between gap-4 space-y-0">
        <div className="space-y-1">
          <CardTitle className="flex items-center gap-2">
            <Database className="h-4 w-4 text-muted-foreground" aria-hidden="true" />
            Infrastructure Readiness
          </CardTitle>
          <CardDescription>
            Live probe against FastAPI, PostgreSQL, and pgvector extension.
          </CardDescription>
        </div>
        <Button
          variant="outline"
          size="sm"
          onClick={() => void refetch()}
          disabled={isFetching}
          aria-label="Refresh infrastructure status"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${isFetching ? "animate-spin" : ""}`} />
          Refresh
        </Button>
      </CardHeader>

      <CardContent>
        {isLoading ? (
          <div className="space-y-2" data-testid="status-loading">
            <Skeleton className="h-5 w-44" />
            <Skeleton className="h-4 w-64" />
          </div>
        ) : isError ? (
          <div
            role="alert"
            className="flex items-start gap-3 rounded-md border border-red-200 bg-red-50/70 p-3 text-sm text-red-900"
          >
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-red-600" aria-hidden="true" />
            <div className="space-y-1">
              <p className="font-medium">Backend readiness check failed</p>
              <p className="text-xs text-red-800">
                {error instanceof Error
                  ? error.message
                  : "Unable to connect to FastAPI /api/v1/health/ready."}
              </p>
            </div>
          </div>
        ) : data ? (
          <div className="flex flex-wrap items-center gap-3 text-sm">
            <Badge variant="success" className="gap-1.5">
              <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
              {data.status.toUpperCase()}
            </Badge>
            <span className="text-muted-foreground">
              Service: <strong className="font-medium text-foreground">{data.service}</strong>
            </span>
            <span className="text-muted-foreground">
              PostgreSQL: <strong className="font-medium text-foreground">{data.database}</strong>
            </span>
            <span className="text-muted-foreground">
              pgvector:{" "}
              <strong className="font-mono text-xs font-medium text-foreground">
                v{data.pgvector_version}
              </strong>
            </span>
          </div>
        ) : null}
      </CardContent>
    </Card>
  );
}
