"use client";

import { FileUp, X } from "lucide-react";
import { type DragEvent, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { formatBytes } from "@/lib/format";
import { cn } from "@/lib/utils";
import { MAX_UPLOAD_SIZE_MB, validateSelectedFiles } from "@/lib/validations/schemas";
import type { CollectionSummary } from "@/types/api";

interface UploadDropzoneProps {
  collections: CollectionSummary[];
  isUploading: boolean;
  onUpload: (files: File[], collectionId?: string) => Promise<void>;
}

export function UploadDropzone({
  collections,
  isUploading,
  onUpload,
}: UploadDropzoneProps) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [selectedFiles, setSelectedFiles] = useState<File[]>([]);
  const [collectionId, setCollectionId] = useState<string>("");
  const [isDragging, setIsDragging] = useState(false);
  const [validationError, setValidationError] = useState<string | null>(null);

  const handleIncomingFiles = (fileList: FileList | null) => {
    if (!fileList || fileList.length === 0) return;
    const incoming = Array.from(fileList);
    const combined = [...selectedFiles, ...incoming];
    const error = validateSelectedFiles(combined);
    if (error) {
      setValidationError(error);
      return;
    }
    setValidationError(null);
    setSelectedFiles(combined);
  };

  const handleDrop = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setIsDragging(false);
    handleIncomingFiles(e.dataTransfer.files);
  };

  const removeFileAt = (idx: number) => {
    const next = selectedFiles.filter((_, i) => i !== idx);
    setSelectedFiles(next);
    setValidationError(null);
  };

  const submitUpload = async () => {
    const error = validateSelectedFiles(selectedFiles);
    if (error) {
      setValidationError(error);
      return;
    }
    setValidationError(null);
    await onUpload(selectedFiles, collectionId || undefined);
    setSelectedFiles([]);
    if (inputRef.current) {
      inputRef.current.value = "";
    }
  };

  return (
    <div className="space-y-4 rounded-3xl border border-border/75 bg-background/45 p-5">
      <div
        role="button"
        tabIndex={0}
        aria-label="Drop PDF or TXT files here, or press Enter to browse"
        onClick={() => inputRef.current?.click()}
        onKeyDown={(e) => {
          if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            inputRef.current?.click();
          }
        }}
        onDragOver={(e) => {
          e.preventDefault();
          setIsDragging(true);
        }}
        onDragLeave={() => setIsDragging(false)}
        onDrop={handleDrop}
        className={cn(
          "flex cursor-pointer flex-col items-center justify-center rounded-2xl border-2 border-dashed px-6 py-8 text-center transition-all focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
          isDragging
            ? "border-accent bg-accent/8 scale-[1.005]"
            : "border-border/85 bg-card/70 hover:border-accent/45 hover:bg-card"
        )}
      >
        <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-2xl bg-accent/10 text-accent">
          <FileUp className="h-6 w-6" aria-hidden="true" />
        </div>
        <p className="text-sm font-semibold text-foreground">
          Drop PDF or TXT sources here, or{" "}
          <span className="text-accent underline underline-offset-2">browse files</span>
        </p>
        <p className="mt-1 text-xs text-muted-foreground">
          Multi-file upload · Up to {MAX_UPLOAD_SIZE_MB} MB per file · Page-preserving indexing
        </p>
        <input
          ref={inputRef}
          type="file"
          multiple
          accept=".pdf,.txt,application/pdf,text/plain"
          aria-label="Select PDF or TXT files"
          className="hidden"
          onChange={(e) => handleIncomingFiles(e.target.files)}
        />
      </div>

      {validationError ? (
        <p role="alert" className="text-xs font-medium text-red-600 dark:text-red-400">
          {validationError}
        </p>
      ) : null}

      {selectedFiles.length > 0 ? (
        <div className="space-y-3.5 pt-1">
          <ul className="divide-y divide-border/70 rounded-2xl border border-border/80 bg-card">
            {selectedFiles.map((file, idx) => (
              <li
                key={`${file.name}-${idx}`}
                className="flex items-center justify-between px-4 py-2.5 text-xs"
              >
                <span className="truncate font-semibold">
                  {file.name}{" "}
                  <span className="font-normal text-muted-foreground">
                    ({formatBytes(file.size)})
                  </span>
                </span>
                <button
                  type="button"
                  onClick={() => removeFileAt(idx)}
                  aria-label={`Remove ${file.name}`}
                  className="rounded-full p-1 text-muted-foreground hover:bg-muted hover:text-foreground"
                >
                  <X className="h-3.5 w-3.5" />
                </button>
              </li>
            ))}
          </ul>

          <div className="flex flex-wrap items-end justify-between gap-3">
            <div className="space-y-1.5">
              <Label htmlFor="upload-collection-select" className="text-xs">
                Add to collection (optional)
              </Label>
              <select
                id="upload-collection-select"
                value={collectionId}
                onChange={(e) => setCollectionId(e.target.value)}
                className="flex h-9 rounded-full border border-border/85 bg-card px-3.5 text-xs font-medium text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              >
                <option value="">None (Documents library only)</option>
                {collections.map((col) => (
                  <option key={col.id} value={col.id}>
                    {col.name}
                  </option>
                ))}
              </select>
            </div>

            <Button
              variant="accent"
              size="sm"
              disabled={isUploading}
              onClick={() => void submitUpload()}
            >
              {isUploading
                ? "Uploading..."
                : `Upload ${selectedFiles.length} ${
                    selectedFiles.length === 1 ? "file" : "files"
                  }`}
            </Button>
          </div>
        </div>
      ) : null}
    </div>
  );
}
