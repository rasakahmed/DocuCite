import { AlertCircle, CheckCircle2, Clock, Loader2 } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import type { DocumentStatus } from "@/types/api";

export function DocumentStatusBadge({ status }: { status: DocumentStatus }) {
  if (status === "ready") {
    return (
      <Badge variant="success" className="gap-1">
        <CheckCircle2 className="h-3 w-3" aria-hidden="true" />
        Ready
      </Badge>
    );
  }
  if (status === "processing") {
    return (
      <Badge
        variant="secondary"
        className="gap-1 border-blue-200/90 bg-blue-50 text-blue-800 dark:border-blue-500/30 dark:bg-blue-500/12 dark:text-blue-300"
      >
        <Loader2 className="h-3 w-3 animate-spin" aria-hidden="true" />
        Processing
      </Badge>
    );
  }
  if (status === "queued") {
    return (
      <Badge variant="outline" className="gap-1">
        <Clock className="h-3 w-3" aria-hidden="true" />
        Queued
      </Badge>
    );
  }
  return (
    <Badge variant="destructive" className="gap-1">
      <AlertCircle className="h-3 w-3" aria-hidden="true" />
      Failed
    </Badge>
  );
}
