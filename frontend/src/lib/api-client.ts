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

export function buildApiUrl(path: string): string {
  const normalizedPath = path.startsWith("/") ? path : `/${path}`;
  return `${env.apiBaseUrl}${normalizedPath}`;
}

async function throwApiError(response: Response): Promise<never> {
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

export async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const isFormData = typeof FormData !== "undefined" && init?.body instanceof FormData;
  const response = await fetch(buildApiUrl(path), {
    ...init,
    credentials: "include",
    headers: {
      Accept: "application/json",
      ...(init?.body && !isFormData ? { "Content-Type": "application/json" } : {}),
      ...init?.headers,
    },
  });

  if (!response.ok) {
    await throwApiError(response);
  }

  if (response.status === 204) {
    return undefined as T;
  }

  return (await response.json()) as T;
}

export async function apiFetchText(path: string, init?: RequestInit): Promise<string> {
  const response = await fetch(buildApiUrl(path), {
    ...init,
    credentials: "include",
  });
  if (!response.ok) {
    await throwApiError(response);
  }
  return await response.text();
}

export interface SseEventMessage {
  event: string;
  data: unknown;
}

export async function streamSseEvents(
  path: string,
  body: unknown,
  onEvent: (msg: SseEventMessage) => void,
  signal?: AbortSignal
): Promise<void> {
  const response = await fetch(buildApiUrl(path), {
    method: "POST",
    credentials: "include",
    headers: {
      "Content-Type": "application/json",
      Accept: "text/event-stream",
    },
    body: JSON.stringify(body),
    signal,
  });

  if (!response.ok) {
    await throwApiError(response);
  }
  if (!response.body) {
    throw new ApiClientError("Streaming response body was empty.", 500, "STREAM_EMPTY");
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  const processBlock = (rawBlock: string) => {
    const trimmed = rawBlock.trim();
    if (!trimmed) return;
    let eventName = "message";
    const dataLines: string[] = [];

    for (const line of trimmed.split(/\r?\n/)) {
      if (line.startsWith("event:")) {
        eventName = line.slice("event:".length).trim();
      } else if (line.startsWith("data:")) {
        dataLines.push(line.slice("data:".length).trimStart());
      }
    }

    const joined = dataLines.join("\n");
    if (!joined) return;
    let parsed: unknown = joined;
    try {
      parsed = JSON.parse(joined);
    } catch {
      // Keep raw string if not JSON
    }
    onEvent({ event: eventName, data: parsed });
  };

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    let boundaryIndex = buffer.indexOf("\n\n");
    while (boundaryIndex !== -1) {
      const block = buffer.slice(0, boundaryIndex);
      buffer = buffer.slice(boundaryIndex + 2);
      processBlock(block);
      boundaryIndex = buffer.indexOf("\n\n");
    }
  }

  buffer += decoder.decode();
  if (buffer.trim()) {
    processBlock(buffer);
  }
}
