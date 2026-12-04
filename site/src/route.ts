/** The site's pages, addressed in the URL fragment so that GitHub Pages serves every one
 * of them from the same index.html, and a version's URL never changes. */
export type Route =
  | { kind: "current" }
  | { kind: "version"; livingMetaAnalysis: string; version: string }
  | { kind: "benchmark" };

const VERSION = /^#\/([^/]+)\/(\d{4}-\d{2}-\d{2}(?:-\d+)?)$/;

export function parseRoute(hash: string): Route {
  if (hash === BENCHMARK_HREF) return { kind: "benchmark" };
  const [, livingMetaAnalysis, version] = VERSION.exec(hash) ?? [];
  if (livingMetaAnalysis === undefined || version === undefined) return { kind: "current" };
  return { kind: "version", livingMetaAnalysis: decodeURIComponent(livingMetaAnalysis), version };
}

/** The stable, citable address of one dated version (ADR-0011). */
export function versionHref(livingMetaAnalysis: string, version: string): string {
  return `#/${encodeURIComponent(livingMetaAnalysis)}/${version}`;
}

export const CURRENT_HREF = "#/";
export const BENCHMARK_HREF = "#benchmark";
