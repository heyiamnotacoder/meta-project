import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { StudyRob } from "../generated/snapshot";
import { RiskOfBias } from "./RiskOfBias";

const studies: StudyRob[] = [
  {
    study: { id: "S1", label: "Trial S1" },
    overall: "some-concerns",
    overallDerived: false,
    domains: [
      { domain: "randomisation", level: "low" },
      { domain: "deviations_from_intended_interventions", level: "some-concerns" },
      { domain: "missing_outcome_data", level: "low" },
      { domain: "measurement_of_the_outcome", level: "low" },
      { domain: "selection_of_the_reported_result", level: "low" },
    ],
    assessedBy: "seed",
    pipelineVersion: null,
  },
  {
    study: { id: "S2", label: "Trial S2" },
    overall: "high",
    overallDerived: true,
    domains: [{ domain: "missing_outcome_data", level: "high", support: "40% lost to follow-up." }],
    assessedBy: "pipeline",
    pipelineVersion: "extraction-v1 (claude-opus-5-5)",
  },
  {
    study: { id: "S3", label: "Trial S3" },
    overall: null,
    overallDerived: false,
    domains: [],
    assessedBy: "seed",
    pipelineVersion: null,
  },
];

const rows = () =>
  within(screen.getByRole("table", { name: /Response: risk of bias/ }))
    .getAllByRole("row")
    .slice(1)
    .map((row) => within(row).getAllByRole("cell").map((cell) => cell.textContent));

describe("RiskOfBias", () => {
  it("shows each study's RoB 2 domains and overall judgement for the Outcome, and who judged it", () => {
    render(<RiskOfBias studies={studies} outcomeName="Response" />);

    expect(rows()).toEqual([
      ["Low", "Some concerns", "Low", "Low", "Low", "Some concerns", "Seed"],
      ["–", "–", "High", "–", "–", "High*", "Pipeline extraction-v1 (claude-opus-5-5)"],
      ["Not yet assessed", "–"],
    ]);
    // The judge's reason for a domain shows on hover.
    expect(screen.getByText("High", { selector: "td[title]" }).getAttribute("title")).toBe("40% lost to follow-up.");
  });

  it("shows nothing before any study has a judgement", () => {
    const [, , unassessed] = studies;
    const { container } = render(<RiskOfBias studies={unassessed ? [unassessed] : []} outcomeName="Response" />);

    expect(container.innerHTML).toBe("");
  });
});
