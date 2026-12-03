import type { BenchmarkResults } from "./generated/benchmark";

/** Benchmark results that `benchmark` publishes next to the snapshot (ADR-0006). */
export async function loadBenchmark(): Promise<BenchmarkResults> {
  const response = await fetch(`${import.meta.env.BASE_URL}data/benchmark.json`);
  if (!response.ok) throw new Error(`could not load the Benchmark results (HTTP ${response.status})`);
  return (await response.json()) as BenchmarkResults;
}
