import { useEffect, useState } from "react";
import { BenchmarkSection } from "./components/BenchmarkSection";
import { IncludedStudies } from "./components/IncludedStudies";
import { OutcomeSection } from "./components/OutcomeSection";
import { PrismaFlow } from "./components/PrismaFlow";
import { Registration } from "./components/Registration";
import { SeedSection } from "./components/SeedSection";
import { ConclusionFlipMarker, UpdateNotes } from "./components/UpdateNotes";
import type { BenchmarkResults } from "./generated/benchmark";
import type { LivingMetaAnalysis, SiteSnapshot } from "./generated/snapshot";
import { loadBenchmark } from "./benchmark";
import { BENCHMARK_HREF, CURRENT_HREF, parseRoute, type Route } from "./route";
import { loadSnapshot, type SnapshotRoute } from "./snapshot";

type State =
  | { status: "loading" }
  | { status: "error"; message: string }
  | { status: "ready"; snapshot: SiteSnapshot };

export function App() {
  const route = useRoute();
  const onBenchmark = route.kind === "benchmark";

  return (
    <main>
      <header>
        <h1>Meta Project</h1>
        <p className="lede">Living network meta-analyses, kept current automatically.</p>
        <nav className="site-nav">
          <a href={CURRENT_HREF} aria-current={onBenchmark ? undefined : "page"}>
            Living Meta-analyses
          </a>
          <a href={BENCHMARK_HREF} aria-current={onBenchmark ? "page" : undefined}>
            Benchmark
          </a>
        </nav>
      </header>
      {route.kind === "benchmark" ? <BenchmarkPage /> : <AnalysesPage route={route} />}
    </main>
  );
}

/** The current Living Meta-analyses, or one frozen dated version of one of them. */
function AnalysesPage({ route }: { route: SnapshotRoute }) {
  const [state, setState] = useState<State>({ status: "loading" });
  const key = route.kind === "version" ? `${route.livingMetaAnalysis}/${route.version}` : "";

  useEffect(() => {
    let current = true;
    setState({ status: "loading" });
    loadSnapshot(route).then(
      (snapshot) => current && setState({ status: "ready", snapshot }),
      (error: unknown) => current && setState({ status: "error", message: String(error) }),
    );
    return () => {
      current = false;
    };
    // `key` names the route; the route object itself is new on every render.
  }, [route.kind, key]);

  return (
    <>
      {state.status === "loading" && <p>Loading…</p>}
      {state.status === "error" && <p role="alert">{state.message}</p>}
      {state.status === "ready" &&
        state.snapshot.livingMetaAnalyses.map((analysis) => (
          <LivingMetaAnalysisSection key={analysis.id} analysis={analysis} />
        ))}
    </>
  );
}

function BenchmarkPage() {
  const [benchmark, setBenchmark] = useState<BenchmarkResults | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    loadBenchmark().then(setBenchmark, (failure: unknown) => setError(String(failure)));
  }, []);

  if (error) return <p role="alert">{error}</p>;
  return benchmark ? <BenchmarkSection results={benchmark} /> : <p>Loading…</p>;
}

/** The route in the URL fragment, kept in step with the browser's back and forward. */
function useRoute(): Route {
  const [hash, setHash] = useState(window.location.hash);
  useEffect(() => {
    const onChange = () => setHash(window.location.hash);
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);
  return parseRoute(hash);
}

function LivingMetaAnalysisSection({ analysis }: { analysis: LivingMetaAnalysis }) {
  return (
    <section aria-labelledby={`lma-${analysis.id}`}>
      <h2 id={`lma-${analysis.id}`}>{analysis.title}</h2>
      <p className="meta">
        {analysis.condition} · {analysis.framework} network meta-analysis
      </p>
      <Registration prospero={analysis.prospero} proofOfConcept={analysis.proofOfConcept} />
      {analysis.version && (
        <p className="version-banner" role="note">
          This is the version of {analysis.version.id}, frozen as it was published. See the{" "}
          <a href={CURRENT_HREF}>current version</a>.
        </p>
      )}
      {analysis.updates[0]?.pendingHumanCheck && <ConclusionFlipMarker latest />}
      {analysis.outcomes.map((outcome) => (
        <OutcomeSection key={outcome.id} outcome={outcome} headingId={`outcome-${analysis.id}-${outcome.id}`} />
      ))}
      {analysis.seed && (
        <SeedSection
          livingMetaAnalysis={analysis.id}
          seed={analysis.seed}
          outcomeNames={Object.fromEntries(analysis.outcomes.map((o) => [o.id, o.name]))}
        />
      )}
      <IncludedStudies studies={analysis.studies} />
      {analysis.screening && <PrismaFlow screening={analysis.screening} />}
      <UpdateNotes livingMetaAnalysis={analysis.id} updates={analysis.updates} />
    </section>
  );
}
