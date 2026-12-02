import { apiFetch } from "@/lib/api-client";
import type { DashboardSummary } from "@/types/api";

export const dashboardService = {
  getSummary: () => apiFetch<DashboardSummary>("/dashboard/summary"),
};
