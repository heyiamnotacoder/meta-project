const PROSPERO_RECORD = "https://www.crd.york.ac.uk/PROSPERO/view/";

/** Where the protocol was registered before the daily search started (spec story 73). */
export function Registration({ prospero }: { prospero: string }) {
  return (
    <p className="meta">
      Protocol registered on PROSPERO: <a href={`${PROSPERO_RECORD}${prospero}`}>{prospero}</a>
    </p>
  );
}
