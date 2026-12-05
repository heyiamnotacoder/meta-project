import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { LeagueTable } from "./LeagueTable";

const names: Record<string, string> = { a: "Drug A", placebo: "Placebo" };

describe("LeagueTable", () => {
  it("reads row vs column", () => {
    render(
      <LeagueTable
        league={[
          { treatment: "a", versus: "placebo", estimate: 2, lower: 1.25, upper: 3.2 },
          { treatment: "placebo", versus: "a", estimate: 0.5, lower: 0.3125, upper: 0.8 },
        ]}
        order={["a", "placebo"]}
        name={(id) => names[id] ?? id}
        effectMeasure="OR"
        interval="confidence"
      />,
    );

    const rows = screen.getAllByRole("row").slice(1);
    expect(rows.map((row) => row.textContent)).toEqual(["Drug A2.00 (1.25 to 3.20)", "Placebo0.50 (0.31 to 0.80)"]);
  });

  it("marks a difference whose interval excludes 0, not 1", () => {
    const { container } = render(
      <LeagueTable
        league={[
          { treatment: "a", versus: "placebo", estimate: 0.6, lower: 0.2, upper: 1.0 },
          { treatment: "placebo", versus: "a", estimate: -0.6, lower: -1.0, upper: -0.2 },
        ]}
        order={["a", "placebo"]}
        name={(id) => names[id] ?? id}
        effectMeasure="MD"
        interval="confidence"
      />,
    );

    const clear = container.querySelectorAll(".league-clear");
    expect([...clear].map((cell) => cell.textContent)).toEqual(["0.60 (0.20 to 1.00)", "-0.60 (-1.00 to -0.20)"]);
  });
});
