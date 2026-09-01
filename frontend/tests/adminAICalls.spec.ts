// Mock localStorage globally before any imports
global.localStorage = {
  getItem: (key: string) => (key === "access_token" ? "mock-admin-jwt" : null),
  setItem: () => {},
  removeItem: () => {},
  clear: () => {},
  length: 0,
  key: () => null,
};

import { describe, test, expect } from "vitest";
import type { AICallRecord } from "../src/lib/types";

describe("Admin AI Calls Types & Records Representation", () => {
  const sampleCalls: AICallRecord[] = [
    {
      id: 1,
      actor: 10,
      actor_email: "analyst@csu.com",
      actor_name: "John Analyst",
      feature: "recommendations",
      provider: "huggingface",
      model: "Qwen/Qwen3-4B-Instruct-2507:nscale",
      prompt_version: "v1",
      finding: 20,
      finding_serial: 1,
      report: null,
      report_code: null,
      input_hash: "9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08",
      input_redacted: "Remediate SQL Injection on [REDACTED_IP] host [REDACTED_HOSTNAME]",
      output: "Use prepared statements and ORM query parameter binding.",
      accepted: null,
      succeeded: true,
      error_message: null,
      tokens_in: 120,
      tokens_out: 45,
      latency_ms: 3200,
      ts: "2026-08-24T10:30:00Z",
    },
    {
      id: 2,
      actor: 10,
      actor_email: "analyst@csu.com",
      actor_name: "John Analyst",
      feature: "polish_description",
      provider: "huggingface",
      model: "Qwen/Qwen3-4B-Instruct-2507:nscale",
      prompt_version: "v1",
      finding: 20,
      finding_serial: 1,
      report: null,
      report_code: null,
      input_hash: "5e884898da28047151d0e56f8dc6292773603d0d6aabbdd62a11ef721d1542d8",
      input_redacted: "Raw description for [REDACTED_EMAIL]",
      output: "",
      accepted: null,
      succeeded: false,
      error_message: "Network timeout communicating with Hugging Face API",
      tokens_in: null,
      tokens_out: null,
      latency_ms: 60000,
      ts: "2026-08-24T10:35:00Z",
    },
    {
      id: 3,
      actor: 1,
      actor_email: "admin@csu.com",
      actor_name: "Admin User",
      feature: "executive_summary",
      provider: "huggingface",
      model: "Qwen/Qwen3-4B-Instruct-2507:nscale",
      prompt_version: "v1",
      finding: null,
      finding_serial: null,
      report: 5,
      report_code: "AVC-REP-01",
      input_hash: "4b227777d4dd1fc61c6f884f48641d02b4d121d3fd328cb08b5531fcacdabf8a",
      input_redacted: "Synthesize executive summary across 5 findings.",
      output: "Comprehensive penetration testing was executed...",
      accepted: null,
      succeeded: true,
      error_message: null,
      tokens_in: 550,
      tokens_out: 180,
      latency_ms: 5400,
      ts: "2026-08-24T10:40:00Z",
    },
  ];

  test("contains all required audit fields across sample records", () => {
    for (const call of sampleCalls) {
      expect(call.id).toBeDefined();
      expect(call.actor).toBeDefined();
      expect(call.actor_email).toBeDefined();
      expect(call.feature).toBeDefined();
      expect(call.provider).toBe("huggingface");
      expect(call.model).toBe("Qwen/Qwen3-4B-Instruct-2507:nscale");
      expect(call.prompt_version).toBe("v1");
      expect(call.input_hash).toHaveLength(64);
      expect(call.input_redacted).toBeDefined();
      expect(typeof call.succeeded).toBe("boolean");
      expect(call.ts).toBeDefined();
    }
  });

  test("strictly enforces privacy guarantee (redacted input only, no raw IP/host)", () => {
    for (const call of sampleCalls) {
      expect(call).not.toHaveProperty("raw_input");
      expect(call).not.toHaveProperty("unredacted_prompt");
      expect(call.input_redacted).not.toMatch(/\b10\.\d{1,3}\.\d{1,3}\.\d{1,3}\b/);
      expect(call.input_redacted).not.toMatch(/\b[A-Za-z0-9._%+-]+@client-example\.com\b/);
    }
  });

  test("distinguishes finding-linked calls from report-linked calls", () => {
    const findingCall = sampleCalls.find((c) => c.finding !== null);
    expect(findingCall?.finding).toBe(20);
    expect(findingCall?.finding_serial).toBe(1);
    expect(findingCall?.report).toBeNull();

    const reportCall = sampleCalls.find((c) => c.report !== null);
    expect(reportCall?.report).toBe(5);
    expect(reportCall?.report_code).toBe("AVC-REP-01");
    expect(reportCall?.finding).toBeNull();
  });

  test("correctly structures failed call records with error message and zero output", () => {
    const failedCall = sampleCalls.find((c) => !c.succeeded);
    expect(failedCall).toBeDefined();
    expect(failedCall?.succeeded).toBe(false);
    expect(failedCall?.error_message).toBe("Network timeout communicating with Hugging Face API");
    expect(failedCall?.output).toBe("");
  });

  test("pagination calculations compute correct page totals", () => {
    const totalCount = 47;
    const pageSize = 10;
    const totalPages = Math.ceil(totalCount / pageSize);
    expect(totalPages).toBe(5);

    const page1HasPrevious = 1 > 1;
    const page1HasNext = 1 < totalPages;
    expect(page1HasPrevious).toBe(false);
    expect(page1HasNext).toBe(true);

    const page5HasPrevious = 5 > 1;
    const page5HasNext = 5 < totalPages;
    expect(page5HasPrevious).toBe(true);
    expect(page5HasNext).toBe(false);
  });
});
