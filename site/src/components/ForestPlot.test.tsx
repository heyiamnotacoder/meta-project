import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { ForestPlot } from "./ForestPlot";

const outcome = {
  name: "Treatment response",
  effectMeasure: "OR",
  interval: "confidence",
  model: { effects: "random", tau2: 0.12, i2: 0.4 },
  studyCount: 4,
  reference: { id: "placebo", name: "Placebo" },
  estimates: [
    { treatment: { id: "a", name: "Drug A" }, estimate: 3.456, lower: 1.5, upper: 7.96 },
    { treatment: { id: "b", name: "Drug B" }, estimate: 0.8, lower: 0.41, upper: 1.56 },
  ],
} as const satisfies Parameters<typeof ForestPlot>[0]["outcome"];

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

  it("shows a standardised mean difference on a linear axis with no effect at 0", () => {
    render(
      <ForestPlot
        outcome={{
          ...outcome,
          name: "Itch",
          effectMeasure: "SMD",
          estimates: [
            { treatment: { id: "a", name: "Drug A" }, estimate: -0.512, lower: -0.8, upper: -0.22 },
            { treatment: { id: "b", name: "Drug B" }, estimate: 0.1, lower: -0.15, upper: 0.35 },
          ],
        }}
      />,
    );

    const plot = screen.getByRole("figure", { name: /Itch: SMD vs Placebo/ });
    expect(within(plot).getAllByRole("listitem").map((row) => row.textContent)).toEqual([
      "Drug A: SMD -0.51 (95% CI -0.80 to -0.22)",
      "Drug B: SMD 0.10 (95% CI -0.15 to 0.35)",
    ]);
    const nullLine = plot.querySelector(".null-line");
    const ticks = [...plot.querySelectorAll(".forest-axis text")].map((t) => t.textContent);
    expect(ticks).toContain("0");
    expect(ticks).toContain("← Lower than reference");
    expect(nullLine?.getAttribute("x1")).toBe(tickX(plot, "0"));
  });
});

/** The x position of the axis tick labelled `label`. */
function tickX(plot: HTMLElement, label: string): string | undefined {
  const tick = [...plot.querySelectorAll(".forest-axis g")].find((g) => g.textContent === label);
  return tick?.getAttribute("transform")?.match(/translate\(([-\d.]+),/)?.[1];
}
