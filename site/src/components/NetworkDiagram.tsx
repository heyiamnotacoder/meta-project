import type { Network } from "../generated/snapshot";
import { placeOnCircle } from "./networkLayout";

// Wider than tall, so the labels beside the circle stay inside the drawing.
const WIDTH = 540;
const HEIGHT = 340;
const RADIUS = 130;
const MAX_NODE_RADIUS = 18;
const MIN_NODE_RADIUS = 4;
const MAX_EDGE_WIDTH = 8;

/**
 * Treatments on a circle; a line joins two Treatments compared head-to-head.
 * Node area grows with participants, line width with the number of studies.
 * Treatments without a pooled estimate (e.g. not connected to the reference) are dashed.
 */
export function NetworkDiagram({ network, outcomeName }: { network: Network; outcomeName: string }) {
  const nodes = placeOnCircle(network.treatments, { x: WIDTH / 2, y: HEIGHT / 2 }, RADIUS);
  const position = new Map(nodes.map((n) => [n.treatment.id, n.at]));
  const name = new Map(network.treatments.map((t) => [t.treatment.id, t.treatment.name]));
  const maxParticipants = Math.max(1, ...network.treatments.map((t) => t.participants));
  const maxStudies = Math.max(1, ...network.comparisons.map((c) => c.studyCount));
  const nodeRadius = (participants: number) =>
    Math.max(MIN_NODE_RADIUS, MAX_NODE_RADIUS * Math.sqrt(participants / maxParticipants));
  const unpooled = network.treatments.filter((t) => !t.pooled);

  return (
    <figure className="network" aria-label={`${outcomeName}: network of head-to-head comparisons`}>
      <figcaption>Network of head-to-head comparisons</figcaption>
      <svg viewBox={`0 0 ${WIDTH} ${HEIGHT}`} className="network-svg" aria-hidden="true">
        {network.comparisons.map((c) => {
          const [a, b] = c.treatments.map((id) => position.get(id));
          if (!a || !b) return null;
          return (
            <line
              key={c.treatments.join("|")}
              className="network-edge"
              x1={a.x}
              y1={a.y}
              x2={b.x}
              y2={b.y}
              strokeWidth={1 + (MAX_EDGE_WIDTH - 1) * (c.studyCount / maxStudies)}
            />
          );
        })}
        {nodes.map((t) => {
          const p = t.at;
          const outward = { x: p.x - WIDTH / 2, y: p.y - HEIGHT / 2 };
          const r = nodeRadius(t.participants);
          return (
            <g key={t.treatment.id}>
              <circle className={t.pooled ? "network-node" : "network-node unpooled"} cx={p.x} cy={p.y} r={r} />
              <text
                className="network-label"
                x={p.x + (outward.x / RADIUS) * (r + 6)}
                y={p.y + (outward.y / RADIUS) * (r + 6)}
                textAnchor={Math.abs(outward.x) < 1 ? "middle" : outward.x > 0 ? "start" : "end"}
                dominantBaseline="middle"
              >
                {t.treatment.name}
              </text>
            </g>
          );
        })}
      </svg>
      <ul className="visually-hidden">
        {network.comparisons.map((c) => (
          <li key={c.treatments.join("|")}>
            {c.treatments.map((id) => name.get(id) ?? id).join(" vs ")}: {studies(c.studyCount)}
          </li>
        ))}
      </ul>
      {unpooled.length > 0 && (
        <p className="note">
          No pooled estimate (no study links it to the reference with usable data):{" "}
          {unpooled.map((t) => t.treatment.name).join(", ")}.
        </p>
      )}
    </figure>
  );
}

const studies = (count: number) => (count === 1 ? "1 study" : `${count} studies`);
