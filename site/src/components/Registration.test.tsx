import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { Registration } from "./Registration";

describe("Registration", () => {
  it("links the PROSPERO record the protocol was registered under", () => {
    render(<Registration prospero="CRD420261321518" />);

    const link = screen.getByRole("link", { name: "CRD420261321518" });
    expect(link.getAttribute("href")).toBe(
      "https://www.crd.york.ac.uk/PROSPERO/view/CRD420261321518",
    );
    expect(link.closest("p")?.textContent).toBe("Protocol registered on PROSPERO: CRD420261321518");
  });

  it("says a Proof of Concept is not registered yet and its updates are provisional", () => {
    render(<Registration proofOfConcept={{ since: "2026-12-06" }} />);

    const note = screen.getByRole("note");
    expect(note.textContent).toContain("Proof of Concept");
    expect(note.textContent).toContain("not yet registered on PROSPERO");
    expect(note.textContent).toContain("2026-12-06");
  });
});
