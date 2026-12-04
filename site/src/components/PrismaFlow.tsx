import type { Screening } from "../generated/snapshot";

type Row = { label: string; count: number; kind: "stage" | "exit" | "reason" };

const dateFormat = new Intl.DateTimeFormat("en-GB", {
  day: "numeric",
  month: "long",
  year: "numeric",
  timeZone: "UTC",
});

/** The PRISMA flow of the daily search, counted from the Screening Ledger by `reporting`. */
export function PrismaFlow({ screening }: { screening: Screening }) {
  const { prisma, lastUpdated } = screening;
  const rows: Row[] = [
    { label: "Records screened", count: prisma.recordsScreened, kind: "stage" },
    { label: "Preprints (never evidence)", count: prisma.excludedAsPreprints, kind: "exit" },
    { label: "Excluded on title and abstract", count: prisma.excludedAtTriage, kind: "exit" },
    { label: "Assessed for eligibility", count: prisma.assessedForEligibility, kind: "stage" },
    { label: "Excluded", count: prisma.excludedAtEligibility, kind: "exit" },
    ...prisma.exclusionReasons.map((r): Row => ({ label: r.label, count: r.count, kind: "reason" })),
    { label: "Awaiting a human decision", count: prisma.awaitingHumanDecision, kind: "exit" },
    { label: "Eligible", count: prisma.eligible, kind: "stage" },
  ];

  return (
    <figure className="prisma" aria-label="PRISMA flow of the daily search">
      <figcaption>
        Daily search since the Seed's last search ·{" "}
        {lastUpdated === null
          ? "no records screened yet"
          : `Evidence last updated ${dateFormat.format(new Date(`${lastUpdated}T00:00:00Z`))}`}
      </figcaption>
      <ol className="prisma-flow">
        {rows.map((row) => (
          <li key={`${row.kind}-${row.label}`} className={`prisma-${row.kind}`}>
            {row.label}: <span className="prisma-count">{row.count}</span>
          </li>
        ))}
      </ol>
    </figure>
  );
}
