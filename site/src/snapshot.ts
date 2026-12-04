import type { SiteSnapshot } from "./generated/snapshot";

/** The evidence the site shows: the snapshot that `reporting` publishes next to it. */
export async function loadSnapshot(): Promise<SiteSnapshot> {
  const response = await fetch(`${import.meta.env.BASE_URL}data/snapshot.json`);
  if (!response.ok) throw new Error(`could not load the snapshot (HTTP ${response.status})`);
  return (await response.json()) as SiteSnapshot;
}
