import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { ExtractionAgreement, RobAgreement } from "../generated/benchmark";
import { BackTestAgreement } from "./BackTestAgreement";

const extraction: ExtractionAgreement = {
  studies: 2,
  outcomes: { agreed: 3, total: 4 },
  arms: { agreed: 7, total: 8 },
  notExtracted: [
    {
      study: "Jones 2022",
      record: "pubmed:9",
      reason: "no source text for pubmed:9",
    },
  ],
  disagreements: [
    {
      study: "Smith 2022",
      record: "pubmed:1",
      outcome: "iga-success",
      verdict: "different_numbers",
      seed: [
        { treatment: "tcs-potent", events: 30, total: 100 },
        { treatment: "placebo", events: 10, total: 100 },
      ],
      pipeline: [
        { treatment: "tcs-potent", events: 31, total: 100 },
        { treatment: "placebo", events: 10, total: 100 },
      ],
      note: null,
      seedNote: null,
    },
  ],
};

const rob: RobAgreement = {
  overall: { agreed: 1, total: 2, kappa: 0 },
  domains: [{ domain: "randomisation", agreed: 2, total: 2, kappa: null }],
  disagreements: [
    {
      study: "Smith 2022",
      outcome: "iga-success",
      domain: "overall",
      seed: "some-concerns",
      pipeline: "high",
      support: "Half the participants left.",
    },
  ],
};

describe("BackTestAgreement", () => {
  it("shows extraction and RoB agreement with the Seed, and every difference with the pipeline's reason", () => {
    render(<BackTestAgreement extraction={extraction} rob={rob} />);

    const cells = (table: HTMLElement) =>
      within(table)
        .getAllByRole("row")
        .slice(1)
        .map((row) => row.textContent);
    expect(
      cells(screen.getByRole("table", { name: "Extraction agreement" })),
    ).toEqual(["Outcomes3 of 4 (75%)", "Arms7 of 8 (88%)"]);
    expect(
      cells(screen.getByRole("table", { name: "RoB 2 agreement" })),
    ).toEqual([
      "Overall1 of 2 (50%)0.00",
      "Randomisation2 of 2 (100%)not defined",
    ]);
    const text = document.body.textContent ?? "";
    expect(text).toContain(
      "Jones 2022 (pubmed:9): no source text for pubmed:9",
    );
    expect(text).toContain("Seed: tcs-potent 30/100, placebo 10/100");
    expect(text).toContain("Pipeline: tcs-potent 31/100, placebo 10/100");
    expect(text).toContain(
      "Seed some concerns, pipeline high: Half the participants left.",
    );
  });
});
