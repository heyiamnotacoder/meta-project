import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { BenchmarkRun } from "../generated/benchmark";
import { BenchmarkRunResult } from "./BenchmarkRunResult";

const run: BenchmarkRun = {
  ranOn: "2026-12-04",
  codeVersion: "abc1234",
  pipelineVersion: {
    label: "screening-1 (triage claude-haiku-5-5, eligibility claude-opus-5-5)",
    screeningPromptSet: "screening-1",
    triageModel: "claude-haiku-5-5",
    eligibilityModel: "claude-opus-5-5",
    extractionPromptSet: "extraction-5",
    extractionModel: "claude-opus-5-5",
  },
  dummyStudies: [
    {
      id: "uncertain-eligibility-mixed-eczema",
      rule: "uncertain-eligibility",
      summary: "A borderline population.",
      expected: "uncertain",
      observed: "uncertain",
      detail: "Hand eczema is mixed in.",
      passed: true,
    },
    {
      id: "uncertain-eligibility-mild-to-moderate",
      rule: "uncertain-eligibility",
      summary: "Mild-to-moderate.",
      expected: "uncertain",
      observed: "exclude",
      detail: "Not moderate-to-severe.",
      passed: false,
    },
  ],
  ruleCoverage: [
    {
      rule: "uncertain-eligibility",
      group: "Escalation trigger",
      description: "Uncertain eligibility holds the study for a human",
      status: "covered",
      dummyStudies: ["uncertain-eligibility-mixed-eczema", "uncertain-eligibility-mild-to-moderate"],
      awaiting: null,
    },
    {
      rule: "preprint",
      group: "Evidence source",
      description: "A preprint is never evidence",
      status: "awaiting",
      dummyStudies: [],
      awaiting: "#13",
    },
  ],
  statistics: [
    {
      reference: "R netmeta",
      referenceVersion: "R 4.3.3, netmeta 3.7.0",
      engine: "Frequentist engine (netmeta-style)",
      status: "ran",
      awaiting: null,
      passed: true,
      cases: [
        {
          name: "migraine (random effects)",
          passed: true,
          checks: [{ quantity: "league table", compared: 240, maxDifference: 1e-11, tolerance: 0.01, passed: true }],
        },
      ],
    },
    {
      reference: "R gemtc",
      referenceVersion: null,
      engine: "Bayesian engine (gemtc-style)",
      status: "pending",
      awaiting: "#8",
      passed: false,
      cases: [],
    },
  ],
};

describe("BenchmarkRunResult", () => {
  it("scores each Dummy Study, names untested rules' tickets, and shows pending engines", () => {
    render(<BenchmarkRunResult run={run} />);

    expect(screen.getByText(/1 of 2 Dummy Studies handled correctly · 1 of 2 decision rules tested/)).toBeTruthy();
    const failing = screen.getByText("uncertain-eligibility-mild-to-moderate").closest("tr");
    expect(failing?.textContent).toContain("✗ fail");
    expect(screen.getByText(/holds the study for a human · 2 Dummy Studies/)).toBeTruthy();
    expect(screen.getByText(/A preprint is never evidence · not yet testable, awaiting #13/)).toBeTruthy();
    expect(screen.getByText(/not benchmarked yet, the engine arrives with #8/)).toBeTruthy();
    expect(screen.getByText("< 0.0001")).toBeTruthy();
  });
});
