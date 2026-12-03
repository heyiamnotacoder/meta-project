export interface LogScale {
  /** Pixel position of a ratio-scale value. */
  x: (value: number) => number;
  /** Ratio-scale tick values (powers of two), always including 1. */
  ticks: number[];
}

/** A log axis over `values` and the null value 1, padded to whole powers of two. */
export function logScale(values: number[], width: number, padding = 12): LogScale {
  const logs = [0, ...values.map(Math.log2)];
  const min = Math.floor(Math.min(...logs));
  const max = Math.ceil(Math.max(...logs));
  const span = Math.max(max - min, 1);
  const ticks = Array.from({ length: span + 1 }, (_, i) => 2 ** (min + i));
  return {
    x: (value) => padding + ((Math.log2(value) - min) / span) * (width - 2 * padding),
    ticks,
  };
}
