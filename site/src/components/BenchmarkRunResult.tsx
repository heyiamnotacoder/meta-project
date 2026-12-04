import type { BenchmarkRun, RuleCoverage, StatisticsCheck, StatisticsSuite } from "../generated/benchmark";

function passMark(passed: boolean): string {
  return passed ? "✓ pass" : "✗ fail";
}

function formatDifference(check: StatisticsCheck): string {
  if (check.maxDifference === null) return "values differ in kind";
  return check.maxDifference < 0.0001 ? "< 0.0001" : check.maxDifference.toFixed(4);
}

/** One hand run for one Pipeline Version: Dummy Studies, rule coverage, statistics (ADR-0009). */
export function BenchmarkRunResult({ run }: { run: BenchmarkRun }) {
  const passed = run.dummyStudies.filter((s) => s.passed).length;
  const tested = run.ruleCoverage.filter((r) => r.status !== "awaiting").length;
  return (
    <article className="benchmark-run">
      <h3>Decision rules and statistics: {run.pipelineVersion.label}</h3>
      <p className="meta">
        Ran {run.ranOn}
        {run.codeVersion && <> · code {run.codeVersion}</>} · {passed} of {run.dummyStudies.length} Dummy
        Studies handled correctly · {tested} of {run.ruleCoverage.length} decision rules tested
      </p>

      <h4>Dummy Studies</h4>
      <table>
        <thead>
          <tr>
            <th scope="col">Dummy Study</th>
            <th scope="col">Expected</th>
            <th scope="col">Observed</th>
            <th scope="col">Result</th>
          </tr>
        </thead>
        <tbody>
          {run.dummyStudies.map((study) => (
            <tr key={study.id}>
              <th scope="row">
                {study.id}
                <p className="benchmark-note">{study.summary}</p>
              </th>
              <td>{study.expected}</td>
              <td>
                {study.observed}
                <p className="benchmark-note">{study.detail}</p>
              </td>
              <td>{passMark(study.passed)}</td>
            </tr>
          ))}
        </tbody>
      </table>

      <h4>Decision rules</h4>
      <ul className="rule-coverage">
        {run.ruleCoverage.map((rule) => (
          <li key={rule.rule}>
            <RuleLine rule={rule} />
          </li>
        ))}
      </ul>

      <h4>Statistics engines vs reference software</h4>
      {run.statistics.map((suite) => (
        <SuiteResult key={suite.reference} suite={suite} />
      ))}
    </article>
  );
}

function RuleLine({ rule }: { rule: RuleCoverage }) {
  const count = rule.dummyStudies.length;
  const studies = `${count} Dummy ${count === 1 ? "Study" : "Studies"}`;
  const coverage = {
    covered: studies,
    partial: `${studies} for the part built so far; the rest awaits ${rule.awaiting}`,
    awaiting: `not yet testable, awaiting ${rule.awaiting}`,
  }[rule.status];
  return (
    <>
      <span className="rule-group">{rule.group}:</span> {rule.description} · {coverage}
    </>
  );
}

function SuiteResult({ suite }: { suite: StatisticsSuite }) {
  const heading = `${suite.engine} vs ${suite.reference}`;
  if (suite.status === "pending") {
    return (
      <p>
        <strong>{heading}</strong>: not benchmarked yet, the engine arrives with {suite.awaiting}.
      </p>
    );
  }
  return (
    <details>
      <summary>
        <strong>{heading}</strong>
        {suite.referenceVersion && ` (${suite.referenceVersion})`}: {passMark(suite.passed)}
      </summary>
      <table>
        <thead>
          <tr>
            <th scope="col">Fixture</th>
            <th scope="col">Quantity</th>
            <th scope="col">Largest difference</th>
            <th scope="col">Tolerance</th>
            <th scope="col">Result</th>
          </tr>
        </thead>
        <tbody>
          {suite.cases.flatMap((c) =>
            c.checks.map((check) => (
              <tr key={`${c.name}-${check.quantity}`}>
                <td>{c.name}</td>
                <td>{check.quantity}</td>
                <td>{formatDifference(check)}</td>
                <td>±{check.tolerance}</td>
                <td>{passMark(check.passed)}</td>
              </tr>
            )),
          )}
        </tbody>
      </table>
    </details>
  );
}
