import { useEffect, useState } from "react";
import { IncludedStudies } from "./components/IncludedStudies";
import { OutcomeSection } from "./components/OutcomeSection";
import { PrismaFlow } from "./components/PrismaFlow";
import type { LivingMetaAnalysis, SiteSnapshot } from "./generated/snapshot";
import { loadSnapshot } from "./snapshot";

type State =
  | { status: "loading" }
  | { status: "error"; message: string }
  | { status: "ready"; snapshot: SiteSnapshot };

export function App() {
  const [state, setState] = useState<State>({ status: "loading" });

  useEffect(() => {
    loadSnapshot().then(
      (snapshot) => setState({ status: "ready", snapshot }),
      (error: unknown) => setState({ status: "error", message: String(error) }),
    );
  }, []);

  return (
    <main>
      <header>
        <h1>Meta Project</h1>
        <p className="lede">Living network meta-analyses, kept current automatically.</p>
      </header>
      {state.status === "loading" && <p>Loading…</p>}
      {state.status === "error" && <p role="alert">{state.message}</p>}
      {state.status === "ready" &&
        state.snapshot.livingMetaAnalyses.map((analysis) => <LivingMetaAnalysisSection key={analysis.id} analysis={analysis} />)}
    </main>
  );
}

function LivingMetaAnalysisSection({ analysis }: { analysis: LivingMetaAnalysis }) {
  return (
    <section aria-labelledby={`lma-${analysis.id}`}>
      <h2 id={`lma-${analysis.id}`}>{analysis.title}</h2>
      <p className="meta">
        {analysis.condition} · {analysis.framework} network meta-analysis
      </p>
      {analysis.outcomes.map((outcome) => (
        <OutcomeSection key={outcome.id} outcome={outcome} headingId={`outcome-${analysis.id}-${outcome.id}`} />
      ))}
      <IncludedStudies studies={analysis.studies} />
      {analysis.screening && <PrismaFlow screening={analysis.screening} />}
    </section>
  );
}
