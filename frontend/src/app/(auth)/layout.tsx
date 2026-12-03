import { BookOpenCheck, CheckCircle2, Layers, ShieldCheck, Sparkles } from "lucide-react";
import type { ReactNode } from "react";
import { ThemeToggle } from "@/components/theme/theme-toggle";

export default function AuthLayout({ children }: { children: ReactNode }) {
  return (
    <div className="relative flex min-h-screen flex-col bg-background lg:grid lg:grid-cols-12">
      {/* Top-right Theme Toggle */}
      <div className="absolute right-5 top-5 z-20">
        <ThemeToggle variant="icon" />
      </div>

      {/* Left NotebookLM Studio Brand Showcase */}
      <div className="hidden lg:col-span-6 lg:flex lg:flex-col lg:justify-between lg:p-6">
        <div className="relative flex h-full flex-col justify-between overflow-hidden rounded-3xl border border-border/80 bg-card p-10 shadow-sm">
          <div
            aria-hidden="true"
            className="pointer-events-none absolute -right-24 -top-24 h-80 w-80 rounded-full bg-accent/12 blur-3xl"
          />
          <div
            aria-hidden="true"
            className="pointer-events-none absolute -bottom-28 -left-20 h-72 w-72 rounded-full bg-indigo-500/10 blur-3xl"
          />

          <div className="relative flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-2xl bg-accent text-accent-foreground shadow-sm shadow-accent/25">
              <Sparkles className="h-5 w-5" aria-hidden="true" />
            </div>
            <div>
              <span className="text-lg font-bold tracking-tight">DocuCite</span>
              <p className="text-xs text-muted-foreground">Grounded Research Studio</p>
            </div>
          </div>

          <div className="relative my-auto max-w-md space-y-6 py-10">
            <div className="inline-flex items-center gap-2 rounded-full border border-accent/25 bg-accent/8 px-3.5 py-1 text-xs font-medium text-accent">
              <BookOpenCheck className="h-3.5 w-3.5" />
              Zero-Hallucination Document Intelligence
            </div>
            <h1 className="text-3xl font-bold leading-tight tracking-tight text-foreground">
              Research your papers and specs with{" "}
              <span className="text-accent">verified page citations.</span>
            </h1>
            <p className="text-sm leading-relaxed text-muted-foreground">
              Upload PDFs and notes into private collections, query across sources with
              hybrid vector + keyword search, and inspect every answer side-by-side with
              its exact source page.
            </p>

            <div className="space-y-3 pt-2">
              <div className="flex items-start gap-3 rounded-2xl border border-border/70 bg-muted/35 p-3.5">
                <Layers className="mt-0.5 h-4 w-4 shrink-0 text-accent" />
                <div className="text-xs">
                  <p className="font-semibold text-foreground">
                    Hybrid Retrieval (pgvector + FTS + RRF)
                  </p>
                  <p className="mt-0.5 text-muted-foreground">
                    Fuses dense semantic vectors with exact keyword ranks in PostgreSQL.
                  </p>
                </div>
              </div>
              <div className="flex items-start gap-3 rounded-2xl border border-border/70 bg-muted/35 p-3.5">
                <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-500" />
                <div className="text-xs">
                  <p className="font-semibold text-foreground">
                    4-Check Database Citation Verification
                  </p>
                  <p className="mt-0.5 text-muted-foreground">
                    Every inline [1] citation is verified against stored chunks and quotes.
                  </p>
                </div>
              </div>
              <div className="flex items-start gap-3 rounded-2xl border border-border/70 bg-muted/35 p-3.5">
                <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-amber-500" />
                <div className="text-xs">
                  <p className="font-semibold text-foreground">
                    Deterministic Evidence-Sufficiency Refusal
                  </p>
                  <p className="mt-0.5 text-muted-foreground">
                    Refuses cleanly whenever your documents do not support an answer.
                  </p>
                </div>
              </div>
            </div>
          </div>

          <p className="relative text-xs text-muted-foreground">
            Private per-user collections · CPU-friendly local embeddings · Open source
          </p>
        </div>
      </div>

      {/* Right Auth Form Column */}
      <div className="flex flex-1 flex-col items-center justify-center px-4 py-12 lg:col-span-6">
        <div className="mb-6 flex items-center gap-2.5 lg:hidden">
          <div className="flex h-9 w-9 items-center justify-center rounded-2xl bg-accent text-accent-foreground shadow-sm">
            <Sparkles className="h-4 w-4" aria-hidden="true" />
          </div>
          <span className="text-base font-bold tracking-tight">DocuCite</span>
        </div>
        {children}
      </div>
    </div>
  );
}
