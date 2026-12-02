"use client";

import { useQuery } from "@tanstack/react-query";
import { dashboardService } from "@/services/dashboard-service";

export const DASHBOARD_QUERY_KEY = ["dashboard", "summary"] as const;

export function useDashboardSummary() {
  return useQuery({
    queryKey: DASHBOARD_QUERY_KEY,
    queryFn: () => dashboardService.getSummary(),
    refetchInterval: (query) => {
      const inProgress = query.state.data?.counts.documents_in_progress ?? 0;
      return inProgress > 0 ? 2500 : false;
    },
  });
}
