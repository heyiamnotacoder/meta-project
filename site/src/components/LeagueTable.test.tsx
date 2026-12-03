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
});
