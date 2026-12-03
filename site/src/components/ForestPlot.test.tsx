import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { Outcome } from "../generated/snapshot";
import { ForestPlot } from "./ForestPlot";

const outcome: Outcome = {
  id: "responder",
  name: "Treatment response",
  effectMeasure: "OR",
  interval: "confidence",
  model: { effects: "random", tau2: 0.12 },
  studyCount: 4,
  reference: { id: "placebo", name: "Placebo" },
  estimates: [
    { treatment: { id: "a", name: "Drug A" }, estimate: 3.456, lower: 1.5, upper: 7.96 },
    { treatment: { id: "b", name: "Drug B" }, estimate: 0.8, lower: 0.41, upper: 1.56 },
  ],
};

describe("ForestPlot", () => {
  it("shows each Treatment's estimate vs the reference with its 95% interval", () => {
    render(<ForestPlot outcome={outcome} />);

    const plot = screen.getByRole("figure", { name: /Treatment response.*vs Placebo/ });
    const rows = within(plot).getAllByRole("listitem");
    expect(rows.map((row) => row.textContent)).toEqual([
      "Drug A: OR 3.46 (95% CI 1.50 to 7.96)",
      "Drug B: OR 0.80 (95% CI 0.41 to 1.56)",
    ]);
  });
});
