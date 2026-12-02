"use client";

import { useQuery } from "@tanstack/react-query";
import { healthService } from "@/services/health-service";

export function useBackendReadiness() {
  return useQuery({
    queryKey: ["health", "readiness"],
    queryFn: () => healthService.getReadiness(),
    refetchOnWindowFocus: false,
  });
}
