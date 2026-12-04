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
  const [benchmarkError, setBenchmarkError] = useState<string | null>(null);
  const page = usePage();

  useEffect(() => {
    loadSnapshot().then(
      (snapshot) => setState({ status: "ready", snapshot }),
      (error: unknown) => setState({ status: "error", message: String(error) }),
    );
    loadBenchmark().then(setBenchmark, (error: unknown) => setBenchmarkError(String(error)));
  }, []);

  return (
    <main>
      <header>
        <h1>Meta Project</h1>
        <p className="lede">Living network meta-analyses, kept current automatically.</p>
        <nav className="site-nav">
          <a href="#" aria-current={page === "analyses" ? "page" : undefined}>
            Living Meta-analyses
          </a>
          <a href="#benchmark" aria-current={page === "benchmark" ? "page" : undefined}>
            Benchmark
          </a>
        </nav>
      </header>
      {page === "benchmark" ? (
        benchmarkError ? (
          <p role="alert">{benchmarkError}</p>
        ) : benchmark ? (
          <BenchmarkSection results={benchmark} />
        ) : (
          <p>Loading…</p>
        )
      ) : (
        <>
          {state.status === "loading" && <p>Loading…</p>}
          {state.status === "error" && <p role="alert">{state.message}</p>}
          {state.status === "ready" &&
            state.snapshot.livingMetaAnalyses.map((analysis) => (
              <LivingMetaAnalysisSection key={analysis.id} analysis={analysis} />
            ))}
        </>
      )}
    </main>
  );
}

type Page = "analyses" | "benchmark";

/** The Benchmark is its own page at `#benchmark`; everything else is the analyses. */
function usePage(): Page {
  const read = (): Page => (window.location.hash === "#benchmark" ? "benchmark" : "analyses");
  const [page, setPage] = useState<Page>(read);
  useEffect(() => {
    const onChange = () => setPage(read());
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);
  return page;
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
