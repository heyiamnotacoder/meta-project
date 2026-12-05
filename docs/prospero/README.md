# PROSPERO registration of the atopic dermatitis pilots

Paste-ready drafts for registering both atopic dermatitis pilots on [PROSPERO](https://www.crd.york.ac.uk/prospero/) as living network meta-analyses (ticket #5). The Maintainer submits; the drafts follow the sections of the PROSPERO form (2025 platform).

| File | What it is |
| --- | --- |
| [`systemic-ad.md`](systemic-ad.md) | Fields specific to record 1, systemic AD (Seed: Drucker living NMA, Bayesian) |
| [`topical-ad.md`](topical-ad.md) | Fields specific to record 2, topical AD (Seed: Cochrane Lax 2024, frequentist) |
| [`common-fields.md`](common-fields.md) | Fields identical in both records (screening, extraction, RoB, certainty, team, funding) |
| [`search-strategy.md`](search-strategy.md) | The two pilots' (identical) Search Strategies, to upload to both records as `search-strategy.pdf` |

After editing `search-strategy.md`, rebuild the PDF: `pandoc search-strategy.md -s --metadata pagetitle="Search Strategy" -o /tmp/ss.html && libreoffice --headless --convert-to pdf --outdir . /tmp/ss.html && mv ss.pdf search-strategy.pdf`.

All text comes from the spec (#1), `GLOSSARY.md`, ADR-0001 to ADR-0003, and the two Seeds' published methods.

## What to fill in before submitting

Search the drafts for `⟨FILL` and `⟨CONFIRM`:

1. **Review team and named contact (guarantor):** name, email, organisation, country, ORCID (optional), and each member's conflicts of interest. PROSPERO emails every listed team member, and the record is published only after all of them approve.
2. **Affiliation:** an organisation, or "None".
3. **Funding:** "no specific/external funding", unless someone pays for the model and computing costs.
4. **Conflicts of interest** for the review.
5. **Country.**
6. **Dates:** the start date (the day you submit) and an end date for the evaluation period (2028-12-31 is suggested).
7. ~~Systemic Seed's exact last search date.~~ Settled: 3 November 2023, the JAMA Dermatology 2024 dataset chosen as the Seed on 2026-12-05 (see `docs/seed-dataset-audit.md`).
8. **Seed Reproduction tolerance for the systemic mean-difference outcomes.** The spec gives a Bayesian tolerance only on the log-OR scale; #10 should set one for EASI, POEM, DLQI and PP-NRS.
9. **Full protocol availability:** the suggested wording says it is published at launch.

## When to submit

PROSPERO does not accept a review registered after data extraction has been completed, and the record must state the review's stage truthfully. Seed data entry (#9, #10) is data extraction for this review, even though it re-uses the Seed's published data.

- **Recommended:** submit before Seed data entry starts (it hasn't yet), using the first stage table in `common-fields.md`. The record then shows that the protocol was fixed before any data were handled, which is what reviewers of the paper will check (#1, user story 73). This moves step 5 of the spec's launch procedure before step 3.
- The spec's launch procedure puts registration after Seed Reproduction (step 5). That is still allowed while extraction of new studies has not started, using the second stage table, but the registration looks less prospective.

Either way, register before the first daily run (#23): searching and screening for new studies must not start before the PROSPERO record exists.

## Steps to submit

1. Sign in at PROSPERO and start a new systematic review registration. Answer the screening questions (a review of human health interventions with a health outcome; not yet at data extraction).
2. Paste the fields from `systemic-ad.md` and `common-fields.md`. Where the form offers a fixed list (sources, RoB tool, funding, selection method), pick the option named in the draft and paste the free text.
3. Upload `search-strategy.pdf` as the search strategy and allow it to be public.
4. When PROSPERO flags similar records, paste the "Check for similar records" text.
5. Submit, then repeat steps 1 to 4 for `topical-ad.md`.
6. Make sure every team member approves the approval email from PROSPERO.

## After registration

- Record each PROSPERO ID (CRD…) in its Living Meta-analysis's definition in the evidence store. Ticket #5 closes when both IDs are recorded.
- Any change to the registered method (search strings, eligibility, outcomes, models, decision rules) is submitted to PROSPERO as an amendment. The evidence store's git history gives the dates.

## Notes for the implementation tickets

These drafts register the spec as written. Two points differ from a Seed and should be settled before submitting, or recorded as known deviations:

- **Crossover trials, topical pilot (#16).** The spec uses paired data first, then first-period data. The Cochrane Seed used first-period data only. Following the Seed would match ADR-0002's "same framework as the Seed" principle.
- **Children's networks, systemic pilot (#10).** The drafts follow the Seed and analyse trials in children in separate networks. Seed Reproduction should confirm whether the Seed's dataset supports reproducing them.
