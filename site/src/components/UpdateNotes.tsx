import type { UpdateNote } from "../generated/snapshot";
import { versionHref } from "../route";

/** Every update so far, newest first, each with a link to its own dated version. A
 * Conclusion Flip is marked as pending a human check (spec #1, story 11). */
export function UpdateNotes({ livingMetaAnalysis, updates }: { livingMetaAnalysis: string; updates: UpdateNote[] }) {
  const headingId = `updates-${livingMetaAnalysis}`;
  return (
    <section className="updates" aria-labelledby={headingId}>
      <h3 id={headingId}>Updates</h3>
      {updates.length === 0 ? (
        <p className="meta">No study has been added since launch.</p>
      ) : (
        <ol aria-labelledby={headingId}>
          {updates.map((note) => (
            <li key={note.version} aria-labelledby={`${headingId}-${note.version}`}>
              <a id={`${headingId}-${note.version}`} href={versionHref(livingMetaAnalysis, note.version)}>
                Version of {note.version}
              </a>
              {note.pendingHumanCheck && <ConclusionFlipMarker />}
              <p>{note.prose}</p>
              <ul className="facts">
                {note.facts.map((fact) => (
                  <li key={fact}>{fact}</li>
                ))}
              </ul>
              <p className="meta">
                Facts written by code; prose by {note.proseBy}. Pipeline version{" "}
                {note.pipelineVersion}.
              </p>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}

/** The update changed a conclusion, so it waits for a person to check it. */
export function ConclusionFlipMarker({ latest = false }: { latest?: boolean }) {
  return (
    <p className="flip-marker" role="note">
      <strong>Conclusion Flip, pending a human check.</strong>{" "}
      {latest ? "The latest update" : "This update"} moved a treatment-vs-placebo result across no
      effect, reversed an effect&apos;s direction or changed the top-ranked treatment. Treat the changed
      conclusions with caution until it is checked.
    </p>
  );
}
