// Mock localStorage globally before any imports to support Vitest Node env
global.localStorage = {
  getItem: (key: string) => (key === "access_token" ? "mock-jwt-token" : null),
  setItem: () => {},
  removeItem: () => {},
  clear: () => {},
  length: 0,
  key: () => null,
};

import { describe, test, expect, vi, beforeEach } from "vitest";
import { streamSSE, streamAIRecommendations, streamAIPolishDescription, streamAIExecutiveSummary } from "../src/lib/ai";

describe("AI Streaming Client (streamSSE)", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  test("correctly parses multi-chunk SSE stream into complete text", async () => {
    const sseChunks = [
      'data: {"text": "Rem"}\n\n',
      'data: {"text": "ediation "}\n\n',
      'data: {"text": "guidance."}\n\ndata: {"done": true}\n\n',
    ];

    const encoder = new TextEncoder();
    let chunkIndex = 0;

    const mockReadableStream = new ReadableStream({
      pull(controller) {
        if (chunkIndex < sseChunks.length) {
          controller.enqueue(encoder.encode(sseChunks[chunkIndex]));
          chunkIndex++;
        } else {
          controller.close();
        }
      },
    });

    global.fetch = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      body: mockReadableStream,
    });

    const receivedChunks: string[] = [];
    let isDone = false;

    await streamAIRecommendations(123, {
      onChunk: (chunk) => receivedChunks.push(chunk),
      onDone: () => {
        isDone = true;
      },
    });

    expect(receivedChunks.join("")).toBe("Remediation guidance.");
    expect(isDone).toBe(true);
    expect(global.fetch).toHaveBeenCalledWith(
      "/api/ai/recommendations",
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify({ finding_id: 123 }),
      })
    );
  });

  test("handles events split across network chunks safely", async () => {
    // A single SSE message split in the middle of JSON across 2 network chunks
    const sseChunks = [
      'data: {"text": "Polished',
      ' description text."}\n\ndata: {"done": true}\n\n',
    ];

    const encoder = new TextEncoder();
    let chunkIndex = 0;

    const mockReadableStream = new ReadableStream({
      pull(controller) {
        if (chunkIndex < sseChunks.length) {
          controller.enqueue(encoder.encode(sseChunks[chunkIndex]));
          chunkIndex++;
        } else {
          controller.close();
        }
      },
    });

    global.fetch = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      body: mockReadableStream,
    });

    const receivedChunks: string[] = [];

    await streamAIPolishDescription(123, "raw notes", {
      onChunk: (chunk) => receivedChunks.push(chunk),
    });

    expect(receivedChunks.join("")).toBe("Polished description text.");
  });

  test("handles HTTP 429 rate limit error with clear message", async () => {
    global.fetch = vi.fn().mockResolvedValue({
      ok: false,
      status: 429,
      json: async () => ({ detail: "AI rate limit exceeded. Try again later." }),
    });

    let caughtError: Error | null = null;

    try {
      await streamAIExecutiveSummary(456, {
        onChunk: () => {},
        onError: (err) => {
          caughtError = err;
        },
      });
    } catch (err: any) {
      caughtError = err;
    }

    expect(caughtError).not.toBeNull();
    expect(caughtError?.message).toContain("AI rate limit exceeded. Try again later.");
  });

  test("handles HTTP 401 session expired error", async () => {
    global.fetch = vi.fn().mockResolvedValue({
      ok: false,
      status: 401,
      json: async () => ({ detail: "Authentication credentials were not provided." }),
    });

    let caughtError: Error | null = null;

    try {
      await streamAIRecommendations(123, {
        onChunk: () => {},
        onError: (err) => {
          caughtError = err;
        },
      });
    } catch (err: any) {
      caughtError = err;
    }

    expect(caughtError?.message).toContain("Your session has expired. Please log in again.");
  });

  test("handles HTTP 403 forbidden error", async () => {
    global.fetch = vi.fn().mockResolvedValue({
      ok: false,
      status: 403,
      json: async () => ({ detail: "Permission denied." }),
    });

    let caughtError: Error | null = null;

    try {
      await streamAIRecommendations(123, {
        onChunk: () => {},
        onError: (err) => {
          caughtError = err;
        },
      });
    } catch (err: any) {
      caughtError = err;
    }

    expect(caughtError?.message).toContain("You do not have permission to use AI for this item.");
  });

  test("handles HTTP 404 not found error", async () => {
    global.fetch = vi.fn().mockResolvedValue({
      ok: false,
      status: 404,
      json: async () => ({ detail: "Not found." }),
    });

    let caughtError: Error | null = null;

    try {
      await streamAIRecommendations(99999, {
        onChunk: () => {},
        onError: (err) => {
          caughtError = err;
        },
      });
    } catch (err: any) {
      caughtError = err;
    }

    expect(caughtError?.message).toContain("The requested finding/report was not found.");
  });

  test("handles HTTP 500+ server error", async () => {
    global.fetch = vi.fn().mockResolvedValue({
      ok: false,
      status: 503,
      json: async () => ({ detail: "Service unavailable." }),
    });

    let caughtError: Error | null = null;

    try {
      await streamAIRecommendations(123, {
        onChunk: () => {},
        onError: (err) => {
          caughtError = err;
        },
      });
    } catch (err: any) {
      caughtError = err;
    }

    expect(caughtError?.message).toContain("AI service is temporarily unavailable. Please try again.");
  });

  test("handles network failure gracefully", async () => {
    global.fetch = vi.fn().mockRejectedValue(new TypeError("Failed to fetch"));

    let caughtError: Error | null = null;

    try {
      await streamAIRecommendations(123, {
        onChunk: () => {},
        onError: (err) => {
          caughtError = err;
        },
      });
    } catch (err: any) {
      caughtError = err;
    }

    expect(caughtError?.message).toContain("Unable to connect to the AI service.");
  });
});
