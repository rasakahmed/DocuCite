import { BookOpen, FileText, FolderKanban, LayoutDashboard, MessageSquare } from "lucide-react";
import { SystemStatusCard } from "@/components/layout/system-status-card";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

const PLANNED_NAV_ITEMS = [
  { label: "Dashboard", icon: LayoutDashboard, phase: "Phase 5" },
  { label: "Documents", icon: FileText, phase: "Phase 2 & 5" },
  { label: "Collections", icon: FolderKanban, phase: "Phase 2 & 5" },
  { label: "Research Chat", icon: MessageSquare, phase: "Phase 4 & 5" },
];

export default function HomePage() {
  return (
    <div className="flex min-h-screen bg-background">
      {/* Left Navigation Shell */}
      <aside
        aria-label="Workspace navigation"
        className="hidden w-60 shrink-0 flex-col border-r border-border bg-card px-3 py-5 md:flex"
      >
        <div className="flex items-center gap-2.5 px-2.5 pb-6">
          <div className="flex h-7 w-7 items-center justify-center rounded-md bg-primary text-primary-foreground">
            <BookOpen className="h-4 w-4" aria-hidden="true" />
          </div>
          <div>
            <span className="text-sm font-semibold tracking-tight">DocuCite</span>
            <p className="text-[11px] text-muted-foreground">Verified RAG Workspace</p>
          </div>
        </div>

        <nav className="space-y-1">
          {PLANNED_NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            return (
              <div
                key={item.label}
                className="flex items-center justify-between rounded-md px-2.5 py-2 text-sm text-muted-foreground"
              >
                <span className="flex items-center gap-2.5">
                  <Icon className="h-4 w-4" aria-hidden="true" />
                  {item.label}
                </span>
                <Badge variant="outline" className="text-[10px]">
                  {item.phase}
                </Badge>
              </div>
            );
          })}
        </nav>
      </aside>

      {/* Main Content */}
      <main className="flex-1 px-6 py-8 md:px-10">
        <div className="mx-auto max-w-3xl space-y-6">
          <header className="space-y-1.5 border-b border-border pb-5">
            <div className="flex items-center gap-2">
              <Badge variant="secondary">Phase 1 Foundation</Badge>
            </div>
            <h1 className="text-2xl font-semibold tracking-tight">
              DocuCite Document Research Platform
            </h1>
            <p className="text-sm text-muted-foreground">
              Grounded answers strictly from your uploaded documents, backed by hybrid retrieval
              (pgvector + PostgreSQL FTS + Reciprocal Rank Fusion) and deterministic page-level
              citation verification.
            </p>
          </header>

          <SystemStatusCard />

          <Card>
            <CardHeader>
              <CardTitle>Foundation Milestones Ready</CardTitle>
              <CardDescription>
                Core infrastructure initialized before building authentication and document ingestion
                in Phase 2.
              </CardDescription>
            </CardHeader>
            <CardContent>
              <ul className="space-y-2 text-sm text-muted-foreground">
                <li>
                  • Modular FastAPI backend with centralized Pydantic v2 settings and structured
                  error handling
                </li>
                <li>
                  • PostgreSQL + pgvector schema managed via Alembic (HNSW cosine index + generated
                  GIN tsvector index)
                </li>
                <li>
                  • Next.js App Router workspace with TypeScript, Tailwind CSS, shadcn/ui
                  primitives, and TanStack Query
                </li>
              </ul>
            </CardContent>
          </Card>
        </div>
      </main>
    </div>
  );
}
