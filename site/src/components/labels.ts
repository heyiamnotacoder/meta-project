import type { Outcome } from "../generated/snapshot";

/** How each kind of 95% interval is labelled on the site. */
export const intervalLabel: Record<Outcome["interval"], string> = { confidence: "95% CI", credible: "95% CrI" };

/** "3 of 4 (75%)": how a Benchmark agreement rate is shown. */
export function formatRate({ agreed, total }: { agreed: number; total: number }): string {
  if (total === 0) return "none to score";
  return `${agreed} of ${total} (${Math.round((100 * agreed) / total)}%)`;
}
