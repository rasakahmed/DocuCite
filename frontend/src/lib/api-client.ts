import { env } from "@/lib/env";
import type { ApiErrorEnvelope } from "@/types/health";

export class ApiClientError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details?: unknown;

  constructor(message: string, status: number, code = "API_ERROR", details?: unknown) {
    super(message);
    this.name = "ApiClientError";
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

export async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const normalizedPath = path.startsWith("/") ? path : `/${path}`;
  const response = await fetch(`${env.apiBaseUrl}${normalizedPath}`, {
    ...init,
    headers: {
      Accept: "application/json",
      ...(init?.body ? { "Content-Type": "application/json" } : {}),
      ...init?.headers,
    },
  });

  if (!response.ok) {
    let parsed: ApiErrorEnvelope | null = null;
    try {
      parsed = (await response.json()) as ApiErrorEnvelope;
    } catch {
      // Non-JSON upstream error fallback
    }
    throw new ApiClientError(
      parsed?.error?.message ?? `Request failed with status ${response.status}`,
      response.status,
      parsed?.error?.code ?? `HTTP_${response.status}`,
      parsed?.error?.details
    );
  }

  return (await response.json()) as T;
}
