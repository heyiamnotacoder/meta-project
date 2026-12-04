import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "./App";
import type { LivingMetaAnalysis, SiteSnapshot, UpdateNote } from "./generated/snapshot";
import { parseRoute, versionHref } from "./route";

const note = (version: string, prose: string): UpdateNote => ({
  version,
  date: version.slice(0, 10),
  facts: [`Added a trial in ${version}.`],
  prose,
  proseBy: "claude-opus-5-5",
  pipelineVersion: "update-note-1 (claude-opus-5-5)",
});

const analysis = (updates: UpdateNote[], version?: string): LivingMetaAnalysis => ({
  id: "lma",
  title: "Test Living Meta-analysis",
  condition: "Test condition",
  framework: "frequentist",
  outcomes: [],
  studies: [],
  updates,
  ...(version ? { version: { id: version, date: version.slice(0, 10) } } : {}),
});

const snapshot = (lma: LivingMetaAnalysis): SiteSnapshot => ({ schemaVersion: 1, livingMetaAnalyses: [lma] });

const files: Record<string, SiteSnapshot> = {
  "/data/snapshot.json": snapshot(
    analysis([note("2026-12-21", "The newest update."), note("2026-12-03", "The first update.")]),
  ),
  "/data/versions/lma/2026-12-03.json": snapshot(analysis([note("2026-12-03", "The first update.")], "2026-12-03")),
};

function serve() {
  const fetch = vi.fn(async (url: string) =>
    url in files ? new Response(JSON.stringify(files[url])) : new Response("", { status: 404 }),
  );
  vi.stubGlobal("fetch", fetch);
  return fetch;
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

describe("version-by-date routing", () => {
  it("round-trips a version's URL", () => {
    expect(parseRoute(versionHref("lma", "2026-12-03-2"))).toEqual({
      kind: "version",
      livingMetaAnalysis: "lma",
      version: "2026-12-03-2",
    });
    expect(parseRoute("")).toEqual({ kind: "current" });
    expect(parseRoute("#benchmark")).toEqual({ kind: "benchmark" });
  });

  it("lists every update, newest first, each linking to its dated version", async () => {
    serve();
    render(<App />);

    const updates = await screen.findByRole("list", { name: "Updates" });
    const links = within(updates).getAllByRole("link");
    expect(links.map((link) => link.getAttribute("href"))).toEqual(["#/lma/2026-12-21", "#/lma/2026-12-03"]);
    expect(within(updates).getByText("The first update.")).toBeTruthy();
  });

  it("shows an old version from its own frozen file", async () => {
    const fetch = serve();
    window.location.hash = "#/lma/2026-12-03";
    render(<App />);

    expect(await screen.findByText(/This is the version of 2026-12-03/)).toBeTruthy();
    expect(fetch).toHaveBeenCalledWith("/data/versions/lma/2026-12-03.json");
    expect(screen.queryByText("The newest update.")).toBeNull();
    expect(screen.getByRole("link", { name: "current version" }).getAttribute("href")).toBe("#/");
  });
});
