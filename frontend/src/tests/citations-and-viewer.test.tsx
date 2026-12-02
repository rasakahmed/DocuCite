import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { CitationPanel } from "@/components/chat/citation-panel";
import { CitedAnswer } from "@/components/chat/cited-answer";
import { streamSseEvents } from "@/lib/api-client";
import { documentService } from "@/services/document-service";
import type { CitationItem } from "@/types/api";

function renderWithQuery(ui: ReactNode) {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>);
}

const SAMPLE_CITATIONS: CitationItem[] = [
  {
    id: "cit-1",
    citation_index: 1,
    document_id: "doc-1",
    chunk_id: "chk-1",
    document_name: "architecture_notes.txt",
    page_number: 1,
    supporting_quote: "Hybrid retrieval merges dense vectors with full-text search.",
    char_start: 0,
    char_end: 60,
    verification_status: "verified",
  },
  {
    id: "cit-2",
    citation_index: 2,
    document_id: "doc-1",
    chunk_id: "chk-2",
    document_name: "architecture_notes.txt",
    page_number: 2,
    supporting_quote: "Reciprocal Rank Fusion uses smoothing constant k=60.",
    char_start: 10,
    char_end: 62,
    verification_status: "verified",
  },
];

describe("CitedAnswer and CitationPanel viewer integration", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("renders clickable inline [n] markers and opens cited page with highlighted quote", async () => {
    const user = userEvent.setup();
    const onSelect = vi.fn();

    vi.spyOn(documentService, "fetchTextContent").mockResolvedValue(
      "Page 1 intro: Hybrid retrieval merges dense vectors with full-text search.\fPage 2 detail: Reciprocal Rank Fusion uses smoothing constant k=60. End of page."
    );

    renderWithQuery(
      <>
        <CitedAnswer
          content="DocuCite uses hybrid search [1] and fuses rankings with RRF [2]."
          isRefusal={false}
          citations={SAMPLE_CITATIONS}
          activeCitationId="cit-2"
          onSelectCitation={onSelect}
        />
        <CitationPanel
          citations={SAMPLE_CITATIONS}
          selectedCitation={SAMPLE_CITATIONS[1]}
          onSelectCitation={onSelect}
          onClose={() => undefined}
        />
      </>
    );

    // Click inline [1] marker button
    await user.click(
      screen.getByRole("button", {
        name: "Citation 1: architecture_notes.txt page 1",
      })
    );
    expect(onSelect).toHaveBeenCalledWith(SAMPLE_CITATIONS[0]);

    // Verify CitationPanel shows Page 2 indicator and highlighted supporting quote
    expect(screen.getByTestId("verified-quote-excerpt")).toHaveTextContent(
      "Reciprocal Rank Fusion uses smoothing constant k=60."
    );
    await waitFor(() => {
      expect(screen.getByTestId("viewer-page-indicator")).toHaveTextContent("Page 2");
    });
    const highlighted = document.querySelector("mark");
    expect(highlighted?.textContent).toBe(
      "Reciprocal Rank Fusion uses smoothing constant k=60."
    );
  });

  it("renders refusal indicator without citation pills when evidence is insufficient", () => {
    render(
      <CitedAnswer
        content="I couldn't find this information in your documents."
        isRefusal={true}
        citations={[]}
        onSelectCitation={() => undefined}
      />
    );
    expect(screen.getByText("Insufficient evidence in documents")).toBeInTheDocument();
    expect(
      screen.getByText("I couldn't find this information in your documents.")
    ).toBeInTheDocument();
  });
});

describe("streamSseEvents parser", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("parses chunked Server-Sent Events frames in order", async () => {
    const encoder = new TextEncoder();
    const chunks = [
      'event: status\ndata: {"stage":"processing"}\n\nevent: delta\n',
      'data: {"content":"Verified answer "}\n\nevent: delta\ndata: {"content":"[1]."}\n\n',
    ];
    const stream = new ReadableStream<Uint8Array>({
      start(controller) {
        for (const c of chunks) {
          controller.enqueue(encoder.encode(c));
        }
        controller.close();
      },
    });

    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(stream, {
        status: 200,
        headers: { "Content-Type": "text/event-stream" },
      })
    );

    const received: Array<{ event: string; data: unknown }> = [];
    await streamSseEvents("/conversations/123/messages/stream", { question: "hi" }, (ev) => {
      received.push(ev);
    });

    expect(received).toEqual([
      { event: "status", data: { stage: "processing" } },
      { event: "delta", data: { content: "Verified answer " } },
      { event: "delta", data: { content: "[1]." } },
    ]);
  });
});
