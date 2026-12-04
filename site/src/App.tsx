import { useEffect, useState } from "react";
import { BenchmarkSection } from "./components/BenchmarkSection";
import { IncludedStudies } from "./components/IncludedStudies";
import { OutcomeSection } from "./components/OutcomeSection";
import { PrismaFlow } from "./components/PrismaFlow";
import { RiskOfBias } from "./components/RiskOfBias";
import type { BenchmarkResults } from "./generated/benchmark";
import type { LivingMetaAnalysis, SiteSnapshot } from "./generated/snapshot";
import { loadBenchmark } from "./benchmark";
import { loadSnapshot } from "./snapshot";

type State =
  | { status: "loading" }
  | { status: "error"; message: string }
  | { status: "ready"; snapshot: SiteSnapshot };

export function App() {
  const [state, setState] = useState<State>({ status: "loading" });
  const [benchmark, setBenchmark] = useState<BenchmarkResults | null>(null);

  useEffect(() => {
    loadSnapshot().then(
      (snapshot) => setState({ status: "ready", snapshot }),
      (error: unknown) => setState({ status: "error", message: String(error) }),
    );
    // The Benchmark is optional: until a back-test has run there is nothing to show.
    loadBenchmark().then(setBenchmark, () => setBenchmark(null));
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
      {benchmark && benchmark.backTests.length > 0 && <BenchmarkSection results={benchmark} />}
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
      <RiskOfBias studies={analysis.studies} />
      {analysis.screening && <PrismaFlow screening={analysis.screening} />}
    </section>
  );
}
