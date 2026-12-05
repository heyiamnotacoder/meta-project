import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { BackTest } from "../generated/benchmark";
import { BenchmarkSection } from "./BenchmarkSection";

const backTest: BackTest = {
  livingMetaAnalysis: {
    id: "topical-ad",
    title: "Topical treatments for atopic dermatitis",
  },
  seed: "Lax 2024, Cochrane",
  asOf: "2021-06-29",
  through: "2023-06-29",
  ranOn: "2026-12-04",
  pipelineVersion: {
    label: "screening-1 (triage claude-haiku-5-5, eligibility claude-opus-5-5)",
    screeningPromptSet: "screening-1",
    triageModel: "claude-haiku-5-5",
    eligibilityModel: "claude-opus-5-5",
    extractionPromptSet: "extraction-5",
    extractionModel: "claude-opus-5-5",
  },
  searchQueries: { pubmed: "eczema AND randomized[tiab]" },
  recordsScreened: 9,
  recordsHeldForHuman: 1,
  screening: {
    sensitivity: {
      triage: { agreed: 3, total: 4 },
      eligibility: { agreed: 2, total: 3 },
      overall: { agreed: 2, total: 5 },
    },
    specificity: {
      triage: { agreed: 1, total: 4 },
      eligibility: { agreed: 0, total: 0 },
      overall: { agreed: 2, total: 4 },
    },
  },
  disagreements: [
    {
      kind: "missed_included_study",
      study: "Lost at triage 2022",
      stage: "triage",
      seedDecision: "include",
      seedReason: null,
      records: [
        {
          id: "pubmed:104",
          title: "Trial 104",
          decision: "excluded_at_triage",
          reason: "Not a randomised trial.",
        },
      ],
    },
    {
      kind: "kept_record_seed_did_not_include",
      study: "Seed excluded 2022",
      stage: "eligibility",
      seedDecision: "exclude",
      seedReason: "Systemic drug",
      records: [
        {
          id: "pubmed:107",
          title: "Trial 107",
          decision: "included",
          reason: "Looks topical.",
        },
      ],
    },
  ],
  extraction: {
    studies: 0,
    outcomes: { agreed: 0, total: 0 },
    arms: { agreed: 0, total: 0 },
    notExtracted: [],
    disagreements: [],
  },
  rob: {
    overall: { agreed: 0, total: 0, kappa: null },
    domains: [],
    disagreements: [],
  },
};

describe("BenchmarkSection", () => {
  it("shows each back-test's rates under its Pipeline Version, and every disagreement with both reasons", () => {
    render(
      <BenchmarkSection
        results={{ schemaVersion: 1, backTests: [backTest], benchmarkRuns: [] }}
      />,
    );

    const section = screen.getByRole("region", { name: "Benchmark" });
    expect(section.textContent).toContain(backTest.pipelineVersion.label);
    expect(section.textContent).toContain("1 held for a human");
    const rows = within(
      within(section).getByRole("table", { name: "Screening agreement" }),
    )
      .getAllByRole("row")
      .map((row) =>
        within(row)
          .queryAllByRole("cell")
          .map((cell) => cell.textContent),
      );
    expect(rows.filter((cells) => cells.length > 0)).toEqual([
      ["3 of 4 (75%)", "1 of 4 (25%)"],
      ["2 of 3 (67%)", "none to score"],
      ["2 of 5 (40%)", "2 of 4 (50%)"],
    ]);
    const disagreements = within(section)
      .getAllByRole("listitem")
      .map((item) => item.textContent);
    expect(disagreements[0]).toContain("Lost at triage 2022");
    expect(disagreements[0]).toContain("Not a randomised trial.");
    expect(disagreements[1]).toContain("Seed's reason: Systemic drug");
    expect(disagreements[1]).toContain("Looks topical.");
  });
});
