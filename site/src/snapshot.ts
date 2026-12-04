import type { SiteSnapshot } from "./generated/snapshot";
import type { Route } from "./route";

/** The site reads only the snapshots that `reporting` publishes next to it: the current
 * one, and one frozen file per dated version (ADR-0009). */
export async function loadSnapshot(route: Route = { kind: "current" }): Promise<SiteSnapshot> {
  const path =
    route.kind === "current"
      ? "data/snapshot.json"
      : `data/versions/${encodeURIComponent(route.livingMetaAnalysis)}/${route.version}.json`;
  const response = await fetch(`${import.meta.env.BASE_URL}${path}`);
  if (!response.ok) throw new Error(`could not load ${path} (HTTP ${response.status})`);
  return (await response.json()) as SiteSnapshot;
}
