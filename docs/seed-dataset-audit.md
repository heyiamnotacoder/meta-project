# Seed dataset audit

Ticket #4, audited 2026-12-03. AD = atopic dermatitis. This covers the three datasets that the pilots and the statistics fixtures depend on: what we downloaded, whether we may reuse it, and how each one is structured. Where each file came from, its download date and its hash are in the `SOURCE.md` next to it under [`seed-sources/`](../seed-sources/).

## Summary

| Dataset | Used for | Rights | Verdict | One row per arm? |
| --- | --- | --- | --- | --- |
| Drucker, eczematherapies.com Excel (2026-05-21, 128 studies) | Systemic AD Seed | "All rights reserved"; site terms allow one personal, non-commercial copy | **Neither, without written permission** | Yes |
| Drucker, JAMA Dermatol 2024 Supplement 1 (search to 2023-11-03, 97 studies) | Systemic AD Seed (proposed) | CC BY 4.0 article; data sharing statement: "any purpose", "no additional restrictions" | **Republish arm-level data**, with attribution | Yes |
| Cochrane Lax 2024, OSF workbooks | Topical AD Seed | No licence on OSF (all rights reserved by default); article CC BY-NC 4.0 | **Derived estimates plus primary-trial citations only** | No: one row per pairwise comparison, holding both arms |
| BMJ 2024 migraine, GitHub `.rds` files | `netmeta` test fixture | No licence file; article CC BY 4.0, whose data statement says the dataset is "freely available" | **Use as a private test fixture; do not republish** | Yes |

Blockers raised to the Maintainer:

1. **Drucker rights (decision needed, open).** The Seed named in the spec, the 2026 website Excel, can't legally back a public site as things stand. The JAMA 2024 copy can. This changes the Seed's last search date from Nov 2025 to Nov 2023, so it is the Maintainer's call (see the Drucker section). Raised to the Maintainer in the project thread on 2026-12-03 and not yet answered.
   - Waiting on it: #10 (systemic Seed Reproduction: which dataset and which published results to match) and the first window of the systemic Search Strategy (it starts at the Seed's last search date).
   - Once decided, update #1: the Problem Statement and Seed facts ("searched to Nov 2025", "128 studies") and the head-to-head comparison in story 72.
   - Not waiting on it: #6, #7, #9, and #8 (the `gemtc` settings are the same in both files).
2. **Cochrane data is not arm-level as published** (not a blocker, but it is effort and risk for #9). Arm-level numbers can be recovered from the arm-pair rows. The analysis-ready datasets for the main NMAs were not posted, though, so Seed Reproduction has to rebuild them from the workbooks.

Not blockers, but they correct facts in the spec (#1):

- **Amlitelimab is already a Treatment in the Drucker data:** phase 2 (Weidinger 2023) and STREAM-AD (Weidinger 2025), at dose-level nodes such as `Amlitelimab_250mg_q4w`. So is rocatinlimab: the 2023 phase 2b trial plus ROCKET-HORIZON, ROCKET-IGNITE and ROCKET-SHUTTLE. With the 2026 Excel as Seed, COAST-1/2 would add new studies (and maybe new dose nodes), not a new class. With the JAMA 2024 copy as Seed, both drugs enter only through later trials.
- **The Drucker Seed's continuous outcomes are contrast-based in `gemtc`:** `mtc.network(data.re = …)`, built from arm-level means. Binary outcomes are arm-based (`data.ab`). This matters for matching the Bayesian engine (#8).

## Drucker living NMA (systemic AD)

### Rights

**Website Excel** (`NMA-2026-05-21-July-and-Nov-2025-searches-added.xlsx`):

- Cell A1 of the STUDIES sheet reads "Copyright © 2023 EczemaTherapies [www.eczematherapies.com]. All rights reserved."
- The site's [Terms and Conditions](https://eczematherapies.com/terms-and-conditions/) (Women's College Hospital, Ontario law) say: "WCH authorizes you to view or download a single copy of the material on the WCH Website solely for your personal, non-commercial use … Any other use of the material is strictly prohibited without WCH's prior written permission."
- Building a public website from it, even one showing only derived estimates, is "other use". Verdict: **do not republish arm-level data or derived estimates without written permission.** We keep the downloaded copy in this private repository as an audit record only. Whether that counts as "a single copy … personal, non-commercial use" is arguable, because the repository is cloned into CI and agent sessions. If the Maintainer picks option A, the copy can be deleted; if the repository is ever made public, it must be removed first (see ADR-0004).

**JAMA Dermatol 2024 Supplement 1** (`jamadermatol-e242192-s001.xlsx`):

- The article is open access under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), and PubMed Central distributes this supplement in its Open Access subset under the same licence (`license_code: "CC BY"`).
- The article's data sharing statement (Supplement 3) says: data "publicly available", for "any purpose", "any additional restrictions: none".
- The ARMS sheet carries a "© 2024 American Medical Association. All rights reserved." header. We read this as the publisher's standard notice, which the CC BY grant and the data sharing statement override. That reading is a judgement, not legal advice.
- Verdict: **republish arm-level data, with attribution** to Drucker et al. 2024 and a link to the licence.

The BJD 2025 nemolizumab update (PMID 40334148) is CC BY-NC, and its PMC supplement is a docx of appendices with no data tables. It adds nothing either way.

### Decision for the Maintainer

| Option | Seed last search | Studies | Republish arm-level? | Seed Reproduction target |
| --- | --- | --- | --- | --- |
| **A. JAMA 2024 supplement (recommended, not yet chosen)** | 2023-11-03 | 97 | Yes (CC BY) | Peer-reviewed league tables and GRADE in Supplement 2 |
| B. 2026 website Excel, after written permission from WCH | 2025-11 | 128 | Only as the permission allows | Website results only (not peer reviewed) |
| C. 2026 website Excel, derived estimates only | 2025-11 | 128 | No | As B, and still arguably breaches the terms |

Option A also helps the paper. The roughly 30 extra studies in Drucker's Nov 2025 dataset become a real test of the autonomous pipeline against six manual updates, instead of a single comparison point. Option B means contacting the Drucker team, which the spec marks as a separate strategic decision.

### Structure

Both files have the same layout: the sheets below, plus two scratch sheets (`OutcomeCodes_OLD`, `Hoja1`) that the analysis doesn't use. The data is one row per arm, at each level of detail below. Study labels don't always match exactly between sheets, so Seed extraction must reconcile them.

| Sheet | Grain | Key columns |
| --- | --- | --- |
| `STUDIES` | one row per study | `study` (label, e.g. "Beck USA 2014"), `include` (A = adults, C = children, BC = both), `pc` (parallel / crossover), `tainf` (topical anti-inflammatories allowed y/n), `duration`, `agegroup`, `sponsor`, `rob1`–`rob7` (Cochrane RoB 1 domains: Low/Unclear/High), `PMID`, `NCT` |
| `ARMS` | one row per arm | `study`, `treatment` (node code), `arm` (dose text), `ref` (1 = reference arm), `rare` (randomised and started), `comp` (completed), `age`, `women`, `sever` (baseline severity) |
| `OUTCOMES` | one row per study × arm × outcome scale × time window | `treatment`, `outcome` (scale), `include`, `time` (`s` ≤16 weeks, `l` >16 weeks), `weeks`, `n`, `cases` (binary); for continuous: `B.*` baseline, `C.*` change, `F.*` follow-up, `P.*` % change, each with `mean`/`se`/`sd`/`lo`/`up`/`ci`; `rep` (what the study reported: v/c/p); `DC.*`/`DP.*` between-arm differences |
| `ROB` | one block per study | RoB 1 judgement and support text per domain |
| `TreatmentCodes` | one row per node | dose-level codes, e.g. `Dupilumab_600mg_300mg_q2w`, `Abrocitinib_200mg_OD`; `Placebo` |
| `OutcomeCodes` | one row per scale | maps each scale to an analysis (`easi`, `poem`, `qol`, `itch`, `iga`, `easi50/75/90`, `sae`, `wdr`, SMD pools) and its priority |
| `DataDic` | data dictionary | label for every column above |

Counts. The outcome rows count only rows whose `include` is A, BC or C:

| | JAMA 2024 | Website 2026 |
| --- | --- | --- |
| Study labels in `OUTCOMES` | 97 | 128 |
| … with at least one row whose `include` is A/BC/C | 95 | 128 |
| Rows in `ARMS` (all studies) | 273 | 360 |
| Distinct treatment codes in `ARMS` | 114 | 155 |
| Binary outcome rows with both `n` and `cases` | 1,419 of 1,419 | 1,869 of 1,869 |
| Continuous rows with an arm-level mean (`C`, `F` or `P`) | 843 of 856 | 1,023 of 1,058 |
| Continuous rows with only a between-arm difference | 8 | 24 |
| Continuous rows with neither | 5 | 11 |

- **Outcomes in the Seed:** EASI, POEM, DLQI, PP-NRS (mean difference); EASI-50/75/90 and IGA success (OR); SAE; withdrawal due to AEs (`WD`).
- **Treatment coding:** dose-level, as the spec says. Monotherapy and with-topicals trials are pooled, flagged by `tainf`.

From the `gemtc` code (`AD-NMA-Nov-2023-statistical-code.docx`), for #8:

- Random effects.
- SAE and WD use the Turner prior `hy.prior = mtc.hy.prior("var", "dlnorm", -2.99, 1/1.74^2)` and `om.scale = (log(30)/1.96)^2/15`.
- `set.seed(1000)`, `mtc.run(n.iter = 100000)`.
- When a study reports several scales in one domain, a priority order picks one.

## Cochrane topical AD (Lax 2024)

### Rights

- The OSF project has no licence set. With no licence, the authors keep their default copyright, so we have no grant to redistribute the files.
- The review itself is CC BY-NC 4.0, but that covers the article, not the OSF files.
- Verdict: **show derived estimates plus primary-trial citations only.** This is the fallback the spec already defines (user story 36). Seed extraction (#9) reads the OSF workbooks, so the arm-level numbers in our evidence store for Cochrane Seed studies stay unpublished, even after we check them by hand. Only arm-level data for studies the pipeline adds later, extracted from their own reports, may be republished.

### Structure

The 12 per-outcome workbooks (`20230724_*.xlsx`, plus `20230724_Characteristics.xlsx` for study details) are **not one row per arm**:

- Each row is one pairwise comparison within a study ("Which pairwise comparison?" = "1 of 2", "2 of 2" …).
- Each row holds both arms side by side: `Intervention successes`/`denominator` and `Comparator successes`/`denominator` for binary outcomes; `Intervention statistic`/`dispersion`/`denominator` and the comparator equivalents for continuous outcomes.
- Each row also has between-group difference columns.
- Arm-level numbers can be recovered by un-pivoting, taking a shared arm once per multi-arm study.

Content of the workbooks:

- **Workbooks:** `Characteristics`, `Clinician_signs_bin/cont`, `Patient_symptoms_bin/cont`, `IGA_bin/cont`, `HRQoL_bin/cont`, `Control_bin/cont`, `Local AE`, `Withdrawals`.
- **Treatment coding:** `Intervention node` / `Comparator node` (e.g. `pimecrolimus 1%`, `placebo/vehicle`). Topical steroids are coded `TCS (see potency)`; the node then comes from `Intervention potency (CSR141)`, with an alternative potency scheme for the sensitivity analysis.
- **Node list:** `Interventions included in NMA.xlsx` has 54 nodes in 8 classes.
- **Risk of bias:** RoB 2 per domain on every row.
- **Design:** 291 studies (206 parallel-group, 82 within-participant, 3 crossover).

The cells are hand-entered and not analysis-ready:

- Values such as `53 (%)` or `not stated` appear in the number columns.
- Instruments are free text.
- Rows with no data say why in `Instrument` (e.g. `no IGA data`).

Rows with numeric data:

| Workbook | Rows with data | Both arms numeric | Contrast only |
| --- | --- | --- | --- |
| IGA, binary | 137 | 133 | 4 |
| Clinician signs, continuous | 92 | 81 | 11 |
| Local AE | 160 | 159 | 1 |
| Patient symptoms, continuous | 46 | 45 | 1 |
| Patient symptoms, binary | 33 | 32 | 1 |
| HRQoL, continuous | 27 | 27 | 0 |
| Clinician signs, binary | 26 | 26 | 0 |
| IGA, continuous | 17 | 15 | 2 |
| Withdrawals | 10 | 10 | 0 |

`Control_bin`, `Control_cont` and `HRQoL_bin` have 0 to 2 rows each. "Rows with data" counts rows with a numeric arm pair or a numeric between-group difference, so free-text values (e.g. `53 (%)`) are not counted and the true figure may be a little higher.

**Gap for #9.** The published `pairs_*.xlsx` files are Stata `network setup` inputs, one row per comparison with `successes1`, `n1`, `successes2`, `n2`. But they exist only for long-term, pairwise-only and subgroup analyses (1–20 rows each). The analysis datasets for the main short-term NMAs are not on OSF. Seed Reproduction must rebuild them from the per-outcome workbooks, following the review's rules on timepoints, potency, imputed denominators and within-participant correlation. The published results to match are in `SoF_*`, `NMA_direct_indirect_*`, `ranking_*` and `CINeMA_*`.

## BMJ 2024 acute migraine (netmeta fixture)

### Rights

- The repository has no licence file.
- The BMJ article is CC BY 4.0, and its data availability statement says "The full dataset … [is] freely available online at GitHub".
- Verdict: **using the data as a test fixture in this private repository is fine.** It is never shown on the site. If this repository is made public, this copy can stay (the authors call it freely available), with the attribution in `SOURCE.md`. Asking the authors to add a licence would remove any doubt.

### Structure

Each of the 30 `df.main - df.rds` files (one per outcome) is **one row per arm**:

| Column | Meaning |
| --- | --- |
| `id` | study label (e.g. "Ahrens 1999") |
| `drug_class` | e.g. triptan, gepant, NSAID, placebo |
| `individual_drug` | node, lower-case drug name (e.g. `rizatriptan`, `placebo`); **doses are not coded** |
| `eligibility` | 1 = eligible arm; the README says to drop 0 before analysis |
| `n` | arm size |
| `r` | events |

The adverse-event files add `n_assessed_for_AE` and a column named after the event.

- **Primary outcome:** pain freedom at 2 hours has 116 studies, 305 eligible arms and 18 nodes. One study (Goldstein 1998) has only one eligible arm (placebo), so the `netmeta` fit uses 115.
- **Dose arms are combined:** 43 studies have more than one eligible arm of the same drug (different doses). To reproduce the published `netmeta` fit, sum `n` and `r` over arms of the same drug within a study before `pairwise()`. Doing that reproduces the treatment effect printed in `Pain freedom at 2 hours - NMA.txt` for all 82 two-arm studies we checked, to 3 decimal places.
- **Reference outputs:** each outcome has four fits: `grouped/` (drug classes as nodes) or `individual/` (drugs as nodes), each with `IV` (inverse variance) or `MH` (Mantel-Haenszel). The fixture for #6 is `individual/IV`, which matches the spec's node level and the engine's random-effects model. Its `netmeta` printout is `* - NMA.txt` (for pain freedom at 2 hours: k = 115, 18 treatments, τ² = 0.0678, I² = 51%). League tables are in `* - league.csv` (OR, fixed and random effects). Node-splitting and rankings are in the `netsplit` and `netrank` `.txt` files.
