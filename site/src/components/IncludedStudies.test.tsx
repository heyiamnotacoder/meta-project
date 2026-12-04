import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { IncludedStudy } from "../generated/snapshot";
import { IncludedStudies } from "./IncludedStudies";

const studies: IncludedStudy[] = [
  { id: "SMITH-2026", label: "Smith 2026", report: "journal_publication", registryIds: ["NCT00000001"], rob: null },
  { id: "NCT00000002", label: "Alfadrug phase 3 (posted results)", report: "registry_result", registryIds: ["NCT00000002"], rob: null },
];

describe("IncludedStudies", () => {
  it("labels each Registry Result, whose data hasn't been through journal peer review", () => {
    render(<IncludedStudies studies={studies} />);

    const list = screen.getByRole("list", { name: "Included Studies" });
    expect(Array.from(list.querySelectorAll("li"), (item) => item.textContent)).toEqual([
      "Smith 2026 · NCT00000001",
      "Alfadrug phase 3 (posted results) · NCT00000002 Registry Result",
    ]);
    expect(screen.getByText("Registry Result").title).toMatch(/not yet .*peer review/);
  });
});
