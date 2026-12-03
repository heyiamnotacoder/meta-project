export interface Point {
  x: number;
  y: number;
}

/** Places `items` evenly on a circle, the first at the top, going clockwise. */
export function placeOnCircle<T>(items: T[], center: Point, radius: number): Array<T & { at: Point }> {
  return items.map((item, i) => {
    const angle = -Math.PI / 2 + (2 * Math.PI * i) / items.length;
    return { ...item, at: { x: center.x + radius * Math.cos(angle), y: center.y + radius * Math.sin(angle) } };
  });
}
