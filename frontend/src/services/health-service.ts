import { apiFetch } from "@/lib/api-client";
import type { LivenessResponse, ReadinessResponse } from "@/types/health";

export const healthService = {
  getLiveness: () => apiFetch<LivenessResponse>("/health"),
  getReadiness: () => apiFetch<ReadinessResponse>("/health/ready"),
};
