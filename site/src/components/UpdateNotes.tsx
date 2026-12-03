import type { UpdateNote } from "../generated/snapshot";
import { versionHref } from "../route";

/** Every update so far, newest first, each with a link to its own dated version. */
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
            <li key={note.version}>
              <a href={versionHref(livingMetaAnalysis, note.version)}>Version of {note.version}</a>
              <p>{note.prose}</p>
              <ul className="facts">
                {note.facts.map((fact) => (
                  <li key={fact}>{fact}</li>
                ))}
              </ul>
              <p className="meta">
                Facts written by code; prose by {note.proseBy === "code" ? "code" : note.proseBy}. Pipeline version{" "}
                {note.pipelineVersion}.
              </p>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
