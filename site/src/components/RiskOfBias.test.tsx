import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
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
    tool: "rob2",
  },
  {
    study: { id: "S2", label: "Trial S2" },
    overall: "high",
    overallDerived: true,
    domains: [{ domain: "missing_outcome_data", level: "high", support: "40% lost to follow-up." }],
    assessedBy: "pipeline",
    pipelineVersion: "extraction-v1 (claude-opus-5-5)",
    tool: "rob2",
  },
  {
    study: { id: "S3", label: "Trial S3" },
    overall: null,
    overallDerived: false,
    domains: [],
    assessedBy: "seed",
    pipelineVersion: null,
    tool: null,
  },
];

const rows = (name: RegExp = /Response: risk of bias \(RoB 2\)/) =>
  within(screen.getByRole("table", { name }))
    .getAllByRole("row")
    .slice(1)
    .map((row) => within(row).getAllByRole("cell").map((cell) => cell.textContent));

describe("RiskOfBias", () => {
  afterEach(cleanup);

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

  it("shows a Seed's RoB 1 judgements in a table of their own, beside RoB 2", () => {
    const rob1: StudyRob = {
      study: { id: "S4", label: "Trial S4" },
      overall: "unclear",
      overallDerived: true,
      domains: [
        { domain: "random_sequence_generation", level: "low" },
        { domain: "allocation_concealment", level: "unclear", support: "Not described." },
        { domain: "blinding_of_participants_and_personnel", level: "low" },
        { domain: "blinding_of_outcome_assessment", level: "low" },
        { domain: "incomplete_outcome_data", level: "low" },
        { domain: "selective_reporting", level: "low" },
        { domain: "other_bias", level: "low" },
      ],
      assessedBy: "seed",
      pipelineVersion: null,
      tool: "rob1",
    };
    render(<RiskOfBias studies={[...studies, rob1]} outcomeName="Response" />);

    expect(rows(/Response: risk of bias \(RoB 1\)/)).toEqual([
      ["Low", "Unclear", "Low", "Low", "Low", "Low", "Low", "Unclear*", "Seed"],
    ]);
    expect(rows()).toHaveLength(3);
  });

  it("lists studies not yet assessed in the first table, even when it is RoB 1", () => {
    const [, , unassessed] = studies;
    const rob1: StudyRob = {
      study: { id: "S5", label: "Trial S5" },
      overall: "low",
      overallDerived: true,
      domains: [{ domain: "random_sequence_generation", level: "low" }],
      assessedBy: "seed",
      pipelineVersion: null,
      tool: "rob1",
    };
    render(<RiskOfBias studies={[rob1, ...(unassessed ? [unassessed] : [])]} outcomeName="Response" />);

    expect(screen.queryByRole("table", { name: /RoB 2/ })).toBeNull();
    expect(rows(/Response: risk of bias \(RoB 1\)/).at(-1)).toEqual(["Not yet assessed", "–"]);
  });

  it("shows nothing before any study has a judgement", () => {
    const [, , unassessed] = studies;
    const { container } = render(<RiskOfBias studies={unassessed ? [unassessed] : []} outcomeName="Response" />);

    expect(container.innerHTML).toBe("");
  });
});
