import type { Outcome } from "../generated/snapshot";

/** How each kind of 95% interval is labelled on the site. */
export const intervalLabel: Record<Outcome["interval"], string> = { confidence: "95% CI", credible: "95% CrI" };
