import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { Seed } from "../generated/snapshot";
import { SeedSection } from "./SeedSection";

const seed: Seed = {
  citation:
    "Lax SJ, et al. Topical anti-inflammatory treatments for eczema. Cochrane 2024.",
  doi: "10.1002/14651858.CD015064.pub2",
  pmid: "39105474",
  lastSearch: "2023-06-29",
  licence: "Derived estimates and citations only.",
  tolerance: "Within 0.01 on the ratio scale.",
  reproduction: [
    { outcomeId: "withdrawals", matched: 9, total: 9 },
    {
      outcomeId: "iga",
      matched: 0,
      total: 28,
      trace: "Four head-to-head trials are missing.",
    },
  ],
};

describe("SeedSection", () => {
  it("cites the Seed, states its licence and shows each Outcome's reproduction", () => {
    render(
      <SeedSection
        livingMetaAnalysis="topical"
        seed={seed}
        outcomeNames={{
          withdrawals: "Withdrawals due to adverse events",
          iga: "IGA success",
        }}
      />,
    );

    const section = screen.getByRole("region", { name: "Seed Meta-analysis" });
    expect(
      within(section)
        .getByRole("link", { name: /CD015064/ })
        .getAttribute("href"),
    ).toBe("https://doi.org/10.1002/14651858.CD015064.pub2");
    expect(section.textContent).toContain(
      "Derived estimates and citations only.",
    );
    const rows = within(section)
      .getAllByRole("row")
      .map((row) => row.textContent);
    expect(rows).toEqual([
      "OutcomePublished estimates reproducedWhy the others differ",
      "Withdrawals due to adverse events9 of 9",
      "IGA success0 of 28Four head-to-head trials are missing.",
    ]);
  });
});
