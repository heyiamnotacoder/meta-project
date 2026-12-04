import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { Outcome } from "../generated/snapshot";
import { NotPooledStudies } from "./NotPooledStudies";
import { OutcomeSection } from "./OutcomeSection";

const notPooled: Outcome["notPooled"] = [
  {
    study: { id: "S3", label: "Trial 3" },
    reason: "not-connected",
    reasonLabel: "Not connected to the network",
    detail: null,
  },
  {
    study: { id: "S4", label: "Trial 4" },
    reason: "data-not-extractable",
    reasonLabel: "Reported, data not extractable",
    detail: "Only a p-value is reported.",
  },
];

describe("NotPooledStudies", () => {
  it("lists each included study that is not pooled, with the reason", () => {
    render(<NotPooledStudies studies={notPooled} outcomeName="Response" />);

    const list = screen.getByRole("region", { name: /Response: included but not pooled/ });
    expect(
      within(list)
        .getAllByRole("listitem")
        .map((item) => item.textContent),
    ).toEqual([
      "Trial 3: Not connected to the network",
      "Trial 4: Reported, data not extractable. Only a p-value is reported.",
    ]);
  });

  it("shows nothing when every study is pooled", () => {
    const { container } = render(<NotPooledStudies studies={[]} outcomeName="Response" />);

    expect(container.innerHTML).toBe("");
  });
});

describe("OutcomeSection", () => {
  it("says there is no pooled estimate yet while no study connects to the reference", () => {
    const outcome: Outcome = {
      id: "itch",
      name: "Itch",
      effectMeasure: "OR",
      interval: "confidence",
      model: null,
      studyCount: 0,
      reference: { id: "placebo", name: "Placebo" },
      estimates: [],
      network: {
        treatments: [
          { treatment: { id: "c", name: "Drug C" }, studyCount: 1, participants: 60, pooled: false },
          { treatment: { id: "d", name: "Drug D" }, studyCount: 1, participants: 60, pooled: false },
        ],
        comparisons: [{ treatments: ["c", "d"], studyCount: 1 }],
      },
      league: [],
      ranking: null,
      notPooled: notPooled.slice(0, 1),
      certainty: [],
    };

    render(<OutcomeSection outcome={outcome} headingId="itch" />);

    const section = screen.getByRole("region", { name: "Itch" });
    expect(section.textContent).toContain("No pooled estimate yet");
    expect(within(section).queryByRole("figure", { name: /Rankings/ })).toBeNull();
    expect(within(section).getByRole("region", { name: /included but not pooled/ })).toBeTruthy();
  });
});
