import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { Outcome } from "../generated/snapshot";
import { OutcomeSection } from "./OutcomeSection";

const treatment = (id: string, name: string) => ({ id, name });

// A Bayesian (gemtc-style) Outcome: posterior medians, 95% credible intervals, SUCRA.
const bayesian: Outcome = {
  id: "responder",
  name: "Treatment response",
  effectMeasure: "OR",
  interval: "credible",
  model: { effects: "random", tau2: 0.085, i2: null },
  studyCount: 5,
  reference: treatment("placebo", "Placebo"),
  estimates: [{ treatment: treatment("g", "Gammadrug"), estimate: 4.35, lower: 2.17, upper: 13.66 }],
  network: {
    treatments: [
      { treatment: treatment("placebo", "Placebo"), studyCount: 4, participants: 360, pooled: true },
      { treatment: treatment("g", "Gammadrug"), studyCount: 4, participants: 352, pooled: true },
    ],
    comparisons: [{ treatments: ["g", "placebo"], studyCount: 4 }],
  },
  league: [
    { treatment: "g", versus: "placebo", estimate: 4.35, lower: 2.17, upper: 13.66 },
    { treatment: "placebo", versus: "g", estimate: 0.23, lower: 0.07, upper: 0.46 },
  ],
  ranking: {
    method: "SUCRA",
    scores: [
      { treatment: "g", score: 0.994 },
      { treatment: "placebo", score: 0.006 },
    ],
  },
  notPooled: [],
};

describe("OutcomeSection", () => {
  it("shows Bayesian output as credible intervals and SUCRA rankings", () => {
    render(<OutcomeSection outcome={bayesian} headingId="o" />);

    const forest = screen.getByRole("figure", { name: /Treatment response.*vs Placebo/ });
    expect(within(forest).getByRole("listitem").textContent).toBe("Gammadrug: OR 4.35 (95% CrI 2.17 to 13.66)");

    const rankings = screen.getByRole("figure", { name: "Rankings by SUCRA" });
    expect(within(rankings).getAllByRole("listitem").map((row) => row.textContent)).toEqual([
      "Gammadrug99%",
      "Placebo1%",
    ]);
    expect(screen.getByText("random effects model, τ² = 0.085")).toBeTruthy();
  });
});
