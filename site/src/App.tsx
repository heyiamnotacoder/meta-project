import { useEffect, useState } from "react";
import { BenchmarkSection } from "./components/BenchmarkSection";
import { IncludedStudies } from "./components/IncludedStudies";
import { OutcomeSection } from "./components/OutcomeSection";
import { PrismaFlow } from "./components/PrismaFlow";
import { UpdateNotes } from "./components/UpdateNotes";
import type { BenchmarkResults } from "./generated/benchmark";
import type { LivingMetaAnalysis, SiteSnapshot } from "./generated/snapshot";
import { loadBenchmark } from "./benchmark";
import { CURRENT_HREF, parseRoute, type Route } from "./route";
import { loadSnapshot } from "./snapshot";

type State =
  | { status: "loading" }
  | { status: "error"; message: string }
  | { status: "ready"; snapshot: SiteSnapshot };

export function App() {
  const [state, setState] = useState<State>({ status: "loading" });
  const route = useRoute();
  const [benchmark, setBenchmark] = useState<BenchmarkResults | null>(null);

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
  }, [route.kind, route.kind === "version" ? `${route.livingMetaAnalysis}/${route.version}` : ""]);

  useEffect(() => {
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
      {analysis.version && (
        <p className="version-banner" role="note">
          This is the version of {analysis.version.id}, frozen as it was published. See the{" "}
          <a href={CURRENT_HREF}>current version</a>.
        </p>
      )}
      {analysis.outcomes.map((outcome) => (
        <OutcomeSection key={outcome.id} outcome={outcome} headingId={`outcome-${analysis.id}-${outcome.id}`} />
      ))}
      <IncludedStudies studies={analysis.studies} />
      {analysis.screening && <PrismaFlow screening={analysis.screening} />}
      <UpdateNotes livingMetaAnalysis={analysis.id} updates={analysis.updates} />
    </section>
  );
}
