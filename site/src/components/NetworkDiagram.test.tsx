import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { Network } from "../generated/snapshot";
import { NetworkDiagram } from "./NetworkDiagram";

const network: Network = {
  treatments: [
    { treatment: { id: "placebo", name: "Placebo" }, studyCount: 3, participants: 300, pooled: true },
    { treatment: { id: "a", name: "Drug A" }, studyCount: 2, participants: 200, pooled: true },
    { treatment: { id: "b", name: "Drug B" }, studyCount: 1, participants: 50, pooled: false },
    { treatment: { id: "c", name: "Drug C" }, studyCount: 1, participants: 50, pooled: false },
  ],
  comparisons: [
    { treatments: ["a", "placebo"], studyCount: 2 },
    { treatments: ["b", "c"], studyCount: 1 },
  ],
};

describe("NetworkDiagram", () => {
  it("lists each head-to-head comparison and says which Treatments have no pooled estimate", () => {
    render(<NetworkDiagram network={network} outcomeName="Response" />);

    const diagram = screen.getByRole("figure", { name: /Response: network/ });
    expect(
      within(diagram)
        .getAllByRole("listitem")
        .map((item) => item.textContent),
    ).toEqual(["Drug A vs Placebo: 2 studies", "Drug B vs Drug C: 1 study"]);
    expect(diagram.textContent).toContain(
      "No pooled estimate (no study links it to the reference with usable data): Drug B, Drug C.",
    );
  });
});
