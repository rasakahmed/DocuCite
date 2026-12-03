"use client";

import {
  FileText,
  FolderKanban,
  LayoutDashboard,
  LogOut,
  Menu,
  MessageSquare,
  Plus,
  Sparkles,
  X,
} from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { type ReactNode, useEffect, useState } from "react";
import { ThemeToggle } from "@/components/theme/theme-toggle";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { useCurrentUser, useLogout } from "@/hooks/use-auth";
import { ApiClientError } from "@/lib/api-client";
import { cn } from "@/lib/utils";

const NAV_ITEMS = [
  { href: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { href: "/documents", label: "Documents", icon: FileText },
  { href: "/collections", label: "Collections", icon: FolderKanban },
  { href: "/chat", label: "Chat", icon: MessageSquare },
] as const;

export function AppShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const [mobileOpen, setMobileOpen] = useState(false);
  const { data: user, isLoading, error } = useCurrentUser();
  const logout = useLogout();

  useEffect(() => {
    if (error instanceof ApiClientError && error.status === 401) {
      router.replace("/login");
    }
  }, [error, router]);

  useEffect(() => {
    setMobileOpen(false);
  }, [pathname]);

  const userInitials = user?.full_name
    ? user.full_name
        .split(" ")
        .map((n) => n[0])
        .join("")
        .slice(0, 2)
        .toUpperCase()
    : "DC";

  const sidebarContent = (
    <div className="flex h-full flex-col justify-between">
      <div className="space-y-5">
        {/* Brand Header */}
        <div className="flex items-center justify-between px-2 pt-1">
          <Link href="/dashboard" className="flex items-center gap-2.5 group">
            <div className="flex h-9 w-9 items-center justify-center rounded-2xl bg-accent text-accent-foreground shadow-sm shadow-accent/25 transition-transform group-hover:scale-105">
              <Sparkles className="h-4 w-4" aria-hidden="true" />
            </div>
            <div>
              <span className="text-sm font-bold tracking-tight text-foreground">
                DocuCite
              </span>
              <p className="text-[11px] font-medium text-muted-foreground">
                Research Studio
              </p>
            </div>
          </Link>
          <button
            type="button"
            onClick={() => setMobileOpen(false)}
            aria-label="Close navigation menu"
            className="rounded-full p-1.5 text-muted-foreground hover:bg-muted md:hidden"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* NotebookLM-style Primary Action Pill */}
        <div className="px-1">
          <Link
            href="/chat"
            className="flex w-full items-center justify-center gap-2 rounded-full border border-accent/25 bg-accent/10 px-4 py-2 text-xs font-semibold text-accent transition-all hover:bg-accent hover:text-accent-foreground hover:shadow-sm"
          >
            <Plus className="h-3.5 w-3.5" aria-hidden="true" />
            New Notebook Session
          </Link>
        </div>

        {/* Navigation Pills */}
        <nav aria-label="Primary" className="space-y-1 px-1">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active =
              pathname === item.href || pathname.startsWith(`${item.href}/`);
            return (
              <Link
                key={item.href}
                href={item.href}
                className={cn(
                  "flex items-center gap-3 rounded-full px-3.5 py-2.5 text-sm font-medium transition-all",
                  active
                    ? "bg-muted text-foreground font-semibold shadow-2xs"
                    : "text-muted-foreground hover:bg-muted/55 hover:text-foreground"
                )}
              >
                <Icon
                  className={cn(
                    "h-4 w-4 shrink-0 transition-colors",
                    active ? "text-accent" : "text-muted-foreground"
                  )}
                  aria-hidden="true"
                />
                {item.label}
              </Link>
            );
          })}
        </nav>
      </div>

      {/* Theme Switcher + User Card */}
      <div className="space-y-3 border-t border-border/70 px-1 pt-3.5">
        <ThemeToggle variant="segmented" />

        {isLoading ? (
          <div className="space-y-1.5 px-2">
            <Skeleton className="h-4 w-28 rounded-full" />
            <Skeleton className="h-3 w-36 rounded-full" />
          </div>
        ) : user ? (
          <div className="flex items-center justify-between gap-2 rounded-2xl bg-muted/45 p-2">
            <div className="flex min-w-0 items-center gap-2.5">
              <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-accent/15 text-xs font-bold text-accent">
                {userInitials}
              </div>
              <div className="min-w-0">
                <p className="truncate text-xs font-semibold text-foreground">
                  {user.full_name}
                </p>
                <p className="truncate text-[11px] text-muted-foreground">{user.email}</p>
              </div>
            </div>
            <Button
              variant="ghost"
              size="icon"
              aria-label="Sign out"
              title="Sign out"
              className="h-8 w-8 shrink-0"
              disabled={logout.isPending}
              onClick={() => logout.mutate()}
            >
              <LogOut className="h-3.5 w-3.5 text-muted-foreground" />
            </Button>
          </div>
        ) : null}
      </div>
    </div>
  );

  const isChatRoute = pathname === "/chat" || pathname.startsWith("/chat/");

  return (
    <div className="flex min-h-screen bg-background">
      {/* Desktop Floating Studio Sidebar */}
      <aside className="hidden w-64 shrink-0 p-3 pr-0 md:block">
        <div className="sticky top-3 h-[calc(100vh-1.5rem)] rounded-3xl border border-border/75 bg-card p-3.5 shadow-[0_1px_3px_rgba(15,23,42,0.04)] dark:shadow-none">
          {sidebarContent}
        </div>
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen ? (
        <div className="fixed inset-0 z-40 flex md:hidden">
          <div
            className="fixed inset-0 bg-black/50 backdrop-blur-xs"
            onClick={() => setMobileOpen(false)}
            aria-hidden="true"
          />
          <aside className="relative z-50 m-2 w-64 rounded-3xl border border-border bg-card p-3.5 shadow-2xl">
            {sidebarContent}
          </aside>
        </div>
      ) : null}

      <div className="flex min-w-0 flex-1 flex-col">
        {/* Mobile Header */}
        <header className="flex h-14 items-center justify-between border-b border-border/70 bg-card/85 px-4 backdrop-blur-md md:hidden">
          <button
            type="button"
            onClick={() => setMobileOpen(true)}
            aria-label="Open navigation menu"
            className="rounded-full p-2 text-foreground hover:bg-muted"
          >
            <Menu className="h-4 w-4" />
          </button>
          <div className="flex items-center gap-2">
            <Sparkles className="h-4 w-4 text-accent" />
            <span className="text-sm font-bold">DocuCite</span>
          </div>
          <ThemeToggle variant="icon" className="h-8 w-8" />
        </header>

        {/* Main Studio Surface */}
        <main className={cn("flex-1", !isChatRoute && "md:p-3")}>
          {isChatRoute ? (
            children
          ) : (
            <div className="min-h-[calc(100vh-1.5rem)] rounded-none md:rounded-3xl md:border md:border-border/75 md:bg-card/85 md:shadow-[0_1px_3px_rgba(15,23,42,0.04)] dark:md:bg-card/95 dark:md:shadow-none">
              {children}
            </div>
          )}
        </main>
      </div>
    </div>
  );
}
