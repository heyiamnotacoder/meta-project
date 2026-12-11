# How the systemic AD back-test set was built

`systemic-ad.json` is the back-test set for the systemic AD Living Meta-analysis, scored against its Seed (Drucker 2024, JAMA Dermatol, the living review's update with searches to 2023-11-03). It was built on 2026-12-06 (#95).

## Window

- `through` is the Seed's last search, 2023-11-03.
- `asOf` is two years earlier, 2021-11-03, as for the topical set.
- A study belongs in the set only if the report the Seed cites for it entered PubMed (Entrez date, `EDAT`) inside the window, because that is what the blind daily search can see (ADR-0008). For a trial the Seed took from ClinicalTrials.gov alone, that is its first journal report in PubMed.

## Queries

The set gives no `queries`: the back-test runs the PubMed query of the Living Meta-analysis's own Search Strategy (`evidence/systemic-ad/living-meta-analysis.yaml`). It searches PubMed alone (ADR-0008), so the strategy's Europe PMC and ClinicalTrials.gov queries are not run.

Running that query over the window on 2026-12-06 returned 2,047 records. It retrieved every PMID in the set, so the set has no known search miss.

## Sources

- **Studies, decisions and identifiers:** the Seed's Supplement 1 (`seed-sources/drucker-living-nma/jama-dermatol-2024-supplement/jamadermatol-e242192-s001.xlsx`), sheet `STUDIES`: its 97 studies, each with an `include` code, a `PMID` and a registration (`NCT`).
- **Entrez dates and DOIs:** PubMed (E-utilities), for every PMID in the set.
- **Registrations:** every NCT number in the set was looked up on ClinicalTrials.gov (API v2) and its title matched the trial. PubMed's own registry links (`[si]`) were used to find the reports of trials the Seed cites by registration only. The ISRCTN of TREAT was checked on the ISRCTN registry. The jRCT number of Igarashi 2023 is as the Seed gives it: the jRCT site could not be reached from here.

## Included studies

A study is Seed-included here when the Seed's `STUDIES` sheet lists it: 21 such studies have a report in the window. 16 are in its adult network (their `include` code contains "A", the rule its own code and our Seed loading, #10, use). 5 are trials in children or adolescents only, which the Seed reviewed and analysed apart from its adult network (see below).

- `evidenceStudy` names the study file in `evidence/systemic-ad/studies/` holding the Seed's data, loaded by `meta-project seed-load systemic-ad`. Those studies' extraction and RoB are scored. Vyas 2023 and the 5 trials in children have no Seed data loaded, so they are scored for screening only.
- **ADvocate1 and ADvocate2** share one report (PMID 36920778, NEJM 2023). The record counts for both trials: a joint report is a record of every trial it reports, so keeping it keeps both (ADR-0008). Extraction gives one study per record, so neither trial's extraction is scored from that report; if no report of one trial alone is kept, the back-test lists it as not extracted.
- **Astegolimab (NCT03747575):** the Seed took this trial from ClinicalTrials.gov. Its report (Maurer 2022, PMID 36041655) names no registration, so PubMed does not link the two. It was matched by drug, sponsor, design and size (a 16-week phase 2 placebo-controlled trial of 65 adults, as registered).
- **Danto 2023 (NCT02743871):** the Seed gives no PMID. Its report is the one the Seed names (J Clin Pharmacol, PMID 37772436), which ClinicalTrials.gov links to the trial.

## Trials in children

The supplement has no list of studies the Seed excluded at screening, so the set has no exclusions. What it does record is each reviewed trial's population, in the `include` code of its `STUDIES` sheet. Five trials with a report in the window are coded C or BC: children, or adolescents, only. They are Paller 2022 (LIBERTY AD PRE-SCHOOL), Torrelo 2023 (BREEZE-AD PEDS), Paller 2023 (ECZTRA 6, adolescents only), Igarashi 2023 (nemolizumab in children) and Flohr 2023 (TREAT).

The set first (#95) listed them as excluded, reading "included" as "in the adult network". Since 2026-12-11 they are included: the systemic protocol's population is people of any age, screening follows it (ADR-0029, the Maintainer's decision of 2026-12-11), and the Seed reviewed these trials too. Listed as excluded, they would count against specificity whenever screening keeps them, as it should. The adult network still leaves them out, after extraction (ADR-0031, #121), which this set's screening scores do not test. The systemic back-test report of PR 119 was scored with the earlier set.

The Seed gives TREAT's registration as `ISRCTN1583774`, a digit short. The set uses the registry's number, ISRCTN15837754, which the report also names.

## Left out

- **No report in PubMed inside the window:** the adult trials the Seed took from ClinicalTrials.gov whose results had no PubMed report by 2023-11-03: NCT01785602 (fevipiprant), NCT03817190 (DS107), NCT03568162 (telazorlimab, reported 2024), NCT04587453 (ECZTRA 8), NCT03531957 (RADIANT, gusacitinib), NCT03915496 (JADE MOA, reported 2026), NCT03533751 (etokimab), NCT04212169 (tozorakimab, 2024), NCT04626297 (ADopt-VA, 2024), NCT04760314 (ADhere-J, 2024), NCT04922021 (temtokibart, 2025), NCT04021862 (bermekimab, 2024) and NCT04444752 (CBP-201; a rademikibart phase 2b report entered PubMed on 2023-12-29). The daily search would see their registry results through ClinicalTrials.gov; this back-test, on PubMed alone, cannot.
- **Just before the window:** Gutermuth 2021 (ECZTRA 7), whose report entered PubMed on 2021-10-26.
- **No identifier:** Numerickaya 2022 (J Pakistan Assoc Dermatol) is not in PubMed and has no registration or DOI the set could match.
- **Earlier trials:** the other Seed studies, whose reports the Seed cites entered PubMed before the window.

## Known limits

- Specificity counts every retrieved record that belongs to no study in the set. That includes secondary reports in the window of trials published before it (for example pooled analyses of SOLO 1 and 2, the BREEZE-AD and JADE trials, or ECZTRA 1 to 3), which carry those trials' registrations but are not in the set. Keeping one counts against specificity, so read those disagreements with that in mind. It also includes any trial the Seed's team excluded on reading it, since the supplement does not list them.
- A kept pooled analysis that names the registrations of several trials in the set counts as a kept record of each, as ADR-0008 counts any kept record of a study.
- A trial's own registration matches all its reports, so a later report of a trial in the set (for example the 52-week ADvocate report, PMID 36994947) counts as one of its records.
