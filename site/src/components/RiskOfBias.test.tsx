import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { IncludedStudy } from "../generated/snapshot";
import { RiskOfBias } from "./RiskOfBias";

const study = (id: string, rob: IncludedStudy["rob"]): IncludedStudy => ({
  id,
  label: `Trial ${id}`,
  report: "journal_publication",
  registryIds: [],
  rob,
});

const studies: IncludedStudy[] = [
  study("S1", {
    overall: "some-concerns",
    domains: {
      randomisation: "low",
      deviationsFromIntervention: "some-concerns",
      missingOutcomeData: "low",
      outcomeMeasurement: "low",
      selectionOfReportedResult: "low",
    },
    assessedBy: "seed",
    pipelineVersion: null,
    assessedOn: null,
  }),
  study("S2", {
    overall: "high",
    domains: null,
    assessedBy: "pipeline",
    pipelineVersion: "rob-v1 (claude-opus-5-5)",
    assessedOn: "2026-12-04",
  }),
  study("S3", null),
];

const rows = () =>
  within(screen.getByRole("table", { name: /Risk of bias/ }))
    .getAllByRole("row")
    .slice(1)
    .map((row) => within(row).getAllByRole("cell").map((cell) => cell.textContent));

describe("RiskOfBias", () => {
  it("shows each study's RoB 2 domains and overall judgement, and who judged it", () => {
    render(<RiskOfBias studies={studies} />);

    expect(rows()).toEqual([
      ["Low", "Some concerns", "Low", "Low", "Low", "Some concerns", "Seed"],
      ["–", "–", "–", "–", "–", "High", "Pipeline rob-v1 (claude-opus-5-5), 2026-12-04"],
      ["Not yet assessed", "–"],
    ]);
  });

  it("shows nothing before any study has a judgement", () => {
    const { container } = render(<RiskOfBias studies={[study("S3", null)]} />);

    expect(container.innerHTML).toBe("");
  });
});
