"use client";

import { AlertTriangle } from "lucide-react";
import { Button } from "@/components/ui/button";

export default function WorkspaceError({
  error,
  reset,
}: {
  error: Error;
  reset: () => void;
}) {
  return (
    <div className="flex min-h-[60vh] items-center justify-center p-8">
      <div className="max-w-md space-y-3 rounded-lg border border-border bg-card p-6 text-center">
        <AlertTriangle className="mx-auto h-5 w-5 text-red-600" aria-hidden="true" />
        <h2 className="text-sm font-semibold">Workspace view encountered an error</h2>
        <p className="text-xs text-muted-foreground">{error.message}</p>
        <Button size="sm" variant="outline" onClick={reset}>
          Reload section
        </Button>
      </div>
    </div>
  );
}
