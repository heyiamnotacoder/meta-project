export interface LinearScale {
  /** Pixel position of a value. */
  x: (value: number) => number;
  /** Evenly spaced round tick values (steps of 1, 2 or 5 × 10ⁿ), always including 0. */
  ticks: number[];
}

/** A linear axis over `values` and the null value 0, padded to whole ticks. */
export function linearScale(values: number[], width: number, padding = 12): LinearScale {
  const low = Math.min(0, ...values);
  const high = Math.max(0, ...values);
  const step = roundStep((high - low) / 4 || 1);
  const min = Math.floor(low / step) * step;
  const max = Math.ceil(high / step) * step;
  const decimals = Math.max(0, -Math.floor(Math.log10(step)));
  const ticks = Array.from({ length: Math.round((max - min) / step) + 1 }, (_, i) =>
    Number((min + i * step).toFixed(decimals)),
  );
  return {
    x: (value) => padding + ((value - min) / (max - min)) * (width - 2 * padding),
    ticks,
  };
}

function roundStep(rough: number): number {
  const power = 10 ** Math.floor(Math.log10(rough));
  const step = [1, 2, 5, 10].find((m) => m * power >= rough) ?? 10;
  return step * power;
}
