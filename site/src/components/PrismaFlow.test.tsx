import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { Screening } from "../generated/snapshot";
import { PrismaFlow } from "./PrismaFlow";

const screening: Screening = {
  lastUpdated: "2026-11-28",
  prisma: {
    recordsScreened: 8,
    excludedAsPreprints: 1,
    excludedAtTriage: 3,
    assessedForEligibility: 4,
    excludedAtEligibility: 2,
    exclusionReasons: [
      { category: "wrong_population", label: "Ineligible population", count: 1 },
      { category: "wrong_comparator", label: "Ineligible comparator", count: 1 },
    ],
    awaitingHumanDecision: 1,
    eligible: 1,
  },
};

describe("PrismaFlow", () => {
  it("shows the ledger's counts at each stage and when the evidence was last updated", () => {
    render(<PrismaFlow screening={screening} />);

    const flow = screen.getByRole("figure", { name: /PRISMA flow/ });
    expect(within(flow).getAllByRole("listitem").map((item) => item.textContent)).toEqual([
      "Records screened: 8",
      "Preprints (never evidence): 1",
      "Excluded on title and abstract: 3",
      "Assessed for eligibility: 4",
      "Excluded: 2",
      "Ineligible population: 1",
      "Ineligible comparator: 1",
      "Awaiting a human decision: 1",
      "Eligible: 1",
    ]);
    expect(flow.textContent).toContain("Evidence last updated 28 November 2026");
  });
});
