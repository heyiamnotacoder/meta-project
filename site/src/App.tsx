import { useEffect, useState } from "react";
import { ForestPlot } from "./components/ForestPlot";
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
        state.snapshot.livingMetaAnalyses.map((lma) => <LivingMetaAnalysisSection key={lma.id} lma={lma} />)}
    </main>
  );
}

function LivingMetaAnalysisSection({ lma }: { lma: LivingMetaAnalysis }) {
  return (
    <section aria-labelledby={`lma-${lma.id}`}>
      <h2 id={`lma-${lma.id}`}>{lma.title}</h2>
      <p className="meta">
        {lma.condition} · {lma.framework} network meta-analysis
      </p>
      {lma.outcomes.map((outcome) => (
        <ForestPlot key={outcome.id} outcome={outcome} />
      ))}
    </section>
  );
}
