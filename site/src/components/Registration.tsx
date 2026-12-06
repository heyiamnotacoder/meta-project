import type { LivingMetaAnalysis } from "../generated/snapshot";

const PROSPERO_RECORD = "https://www.crd.york.ac.uk/PROSPERO/view/";

/** Where the protocol was registered before the daily search started (spec story 73), or,
 * before that, that the analysis is a Proof of Concept, run unregistered (ADR-0021). */
export function Registration({
  prospero,
  proofOfConcept,
}: Pick<LivingMetaAnalysis, "prospero" | "proofOfConcept">) {
  if (prospero) {
    return (
      <p className="meta">
        Protocol registered on PROSPERO: <a href={`${PROSPERO_RECORD}${prospero}`}>{prospero}</a>
      </p>
    );
  }
  if (proofOfConcept) {
    return (
      <p className="version-banner" role="note">
        Proof of Concept: this living meta-analysis is not yet registered on PROSPERO. Its
        updates since {proofOfConcept.since} test the automation and are provisional.
      </p>
    );
  }
  return null;
}
