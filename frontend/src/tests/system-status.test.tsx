import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { SystemStatusCard } from "@/components/layout/system-status-card";
import { parsePublicEnv } from "@/lib/env";
import { healthService } from "@/services/health-service";

function renderWithQueryClient(ui: ReactNode) {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: {
        retry: false,
      },
    },
  });
  return render(<QueryClientProvider client={queryClient}>{ui}</QueryClientProvider>);
}

describe("parsePublicEnv", () => {
  it("applies safe same-origin proxy defaults when optional env vars are omitted", () => {
    const parsed = parsePublicEnv({});
    expect(parsed.appName).toBe("DocuCite");
    expect(parsed.apiBaseUrl).toBe("/api/v1");
  });

  it("accepts full HTTPS API base URLs and rejects malformed strings", () => {
    const valid = parsePublicEnv({
      NEXT_PUBLIC_API_BASE_URL: "https://api.docucite.example.com/api/v1",
    });
    expect(valid.apiBaseUrl).toBe("https://api.docucite.example.com/api/v1");

    expect(() =>
      parsePublicEnv({
        NEXT_PUBLIC_API_BASE_URL: "not-a-valid-url",
      })
    ).toThrow();
  });
});

describe("SystemStatusCard", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("renders connected PostgreSQL and pgvector details when ready", async () => {
    vi.spyOn(healthService, "getReadiness").mockResolvedValue({
      status: "ready",
      service: "DocuCite",
      database: "connected",
      pgvector_version: "0.8.0",
    });

    renderWithQueryClient(<SystemStatusCard />);
    expect(screen.getByTestId("status-loading")).toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getByText("READY")).toBeInTheDocument();
    });
    expect(screen.getByText("v0.8.0")).toBeInTheDocument();
  });

  it("renders accessible error alert when backend readiness fails", async () => {
    vi.spyOn(healthService, "getReadiness").mockRejectedValue(
      new Error("Database connection is unavailable.")
    );

    renderWithQueryClient(<SystemStatusCard />);

    await waitFor(() => {
      expect(screen.getByRole("alert")).toBeInTheDocument();
    });
    expect(screen.getByText("Database connection is unavailable.")).toBeInTheDocument();
  });
});
