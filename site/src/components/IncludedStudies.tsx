import type { IncludedStudy } from "../generated/snapshot";

/** Every Included Study, with each Registry Result labelled as such (spec #1, story 13). */
export function IncludedStudies({ studies }: { studies: IncludedStudy[] }) {
  return (
    <section className="studies">
      <h3>Included Studies ({studies.length})</h3>
      <ul aria-label="Included Studies">
        {studies.map((study) => (
          <li key={study.id}>
            {study.label}
            {study.registryIds.length > 0 && <span className="meta"> · {study.registryIds.join(", ")}</span>}
            {study.report === "registry_result" && (
              <>
                {" "}
                <span
                  className="badge"
                  title="Results posted on a trial registry, not yet through journal peer review. Replaced by the journal publication once it appears."
                >
                  Registry Result
                </span>
              </>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}
