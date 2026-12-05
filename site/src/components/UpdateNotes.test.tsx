import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { UpdateNote } from "../generated/snapshot";
import { UpdateNotes } from "./UpdateNotes";

const note = (version: string, pendingHumanCheck?: true): UpdateNote => ({
  version,
  date: version,
  facts: [`Added a trial on ${version}.`],
  prose: `Update of ${version}.`,
  proseBy: "code",
  pipelineVersion: "update-note-1 (test)",
  ...(pendingHumanCheck ? { pendingHumanCheck } : {}),
});

describe("UpdateNotes", () => {
  it("marks only a Conclusion Flip as pending a human check", () => {
    render(
      <UpdateNotes livingMetaAnalysis="lma" updates={[note("2026-12-05", true), note("2026-12-03")]} />,
    );

    const list = screen.getByRole("list", { name: "Updates" });
    const flip = within(list).getByRole("listitem", { name: "Version of 2026-12-05" });
    const plain = within(list).getByRole("listitem", { name: "Version of 2026-12-03" });
    expect(within(flip).getByRole("note").textContent).toMatch(/Conclusion Flip.*pending a human check/);
    expect(within(plain).queryByRole("note")).toBeNull();
  });
});
