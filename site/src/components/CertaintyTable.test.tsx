import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { ComparisonCertainty, DomainRating } from "../generated/snapshot";
import { CertaintyTable } from "./CertaintyTable";

const rating = (concern: DomainRating["concern"], reason = "Because."): DomainRating => ({ concern, reason });

const rated: ComparisonCertainty[] = [
  {
    treatment: "a",
    versus: "placebo",
    level: "moderate",
    domains: {
      withinStudyBias: rating("some-concerns", "40% of the evidence is at high risk."),
      reportingBias: rating("not-assessed"),
      imprecision: rating("no-concerns"),
      heterogeneity: rating("no-concerns"),
      incoherence: rating("no-concerns"),
    },
  },
  {
    treatment: "b",
    versus: "a",
    level: null,
    domains: {
      withinStudyBias: rating("not-assessed"),
      reportingBias: rating("not-assessed"),
      imprecision: rating("major-concerns"),
      heterogeneity: rating("some-concerns"),
      incoherence: rating("major-concerns"),
    },
  },
];
const names: Record<string, string> = { a: "Drug A", b: "Drug B", placebo: "Placebo" };

describe("CertaintyTable", () => {
  it("rates each comparison on the five domains, with the reason on each judgement", () => {
    render(<CertaintyTable certainty={rated} name={(id) => names[id] ?? id} outcomeName="Response" />);

    const table = screen.getByRole("table", { name: /Response: certainty of evidence/ });
    const [, first, second] = within(table).getAllByRole("row");
    if (!first || !second) throw new Error("expected two comparisons");
    const rows = [first, second];
    expect(rows.map((row) => within(row).getByRole("rowheader").textContent)).toEqual([
      "Drug A vs Placebo",
      "Drug B vs Drug A",
    ]);
    expect(within(first).getAllByRole("cell").map((c) => c.textContent)).toEqual([
      "Moderate",
      "Some concerns",
      "Not assessed",
      "No concerns",
      "No concerns",
      "No concerns",
    ]);
    expect(within(second).getAllByRole("cell")[0]?.textContent).toBe("Not rated yet");
    expect(within(first).getByText("Some concerns").title).toBe("40% of the evidence is at high risk.");
  });

  it("shows nothing while nothing is estimated", () => {
    const { container } = render(<CertaintyTable certainty={[]} name={(id) => id} outcomeName="Response" />);

    expect(container.innerHTML).toBe("");
  });
});
