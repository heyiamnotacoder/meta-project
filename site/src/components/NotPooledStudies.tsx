import type { NotPooledStudy } from "../generated/snapshot";

/** Included Studies that report an Outcome but add nothing to its estimates, and why (story 12). */
export function NotPooledStudies({ studies, outcomeName }: { studies: NotPooledStudy[]; outcomeName: string }) {
  if (studies.length === 0) return null;
  return (
    <section className="not-pooled" aria-label={`${outcomeName}: included but not pooled`}>
      <h4>Included but not pooled</h4>
      <ul>
        {studies.map((s) => (
          <li key={s.study.id}>
            <span className="not-pooled-study">{s.study.label}</span>: {s.reasonLabel}
            {s.detail && `. ${s.detail}`}
          </li>
        ))}
      </ul>
    </section>
  );
}
