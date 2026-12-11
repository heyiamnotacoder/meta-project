# PROSPERO fields that are the same for both pilots

Paste these into **both** PROSPERO records (systemic and topical atopic dermatitis). The fields that differ are in [`systemic-ad.md`](systemic-ad.md) and [`topical-ad.md`](topical-ad.md). Text marked `⟨FILL: …⟩` or `⟨CONFIRM: …⟩` needs your input; see the [README](README.md).

Fields are grouped by the sections of the PROSPERO form (2025 platform).

---

## Searching and screening

### Search for unpublished studies

Select the option that includes unpublished studies (trial registries). Free text, if asked:

> ClinicalTrials.gov is searched for randomised trials with results posted on the registry. These Registry Results are accepted as evidence and are replaced by the journal publication, matched on registry ID, when it appears. Preprints are never accepted as evidence.

### Main sources that will be searched

Select: **PubMed**, **Europe PMC**, **ClinicalTrials.gov**. If a source is not in the list, add it as free text.

### Search language restrictions

> There are no language restrictions.

### Other methods of identifying studies

> None. Studies are identified only through the automated daily database searches.

### Link to search strategy

Upload [`search-strategy.md`](search-strategy.md) as a PDF (the PDF built from it is `search-strategy.pdf` in this folder), and allow it to be made public. Use the upload rather than a link, because the project's repository is private.

### Selection process

PROSPERO's options assume human reviewers. Do **not** select "independently by at least two people (or person/machine combination)": screening here is machine-only, and the record must describe that accurately. Select the option closest to "one reviewer / machine only", or "Other", and paste:

> Screening is fully automated, in two stages, with no routine human screening. (1) Triage: every new record is screened on title and abstract by a fast large language model (Anthropic Claude Haiku), instructed to favour recall. (2) Eligibility: every record that passes triage is assessed against the full eligibility rule by a stronger large language model (Anthropic Claude Opus). Every decision is stored in a permanent Screening Ledger with the decision, the reason, the date, the model ID and the prompt version. A record is screened once and never re-screened. Records whose eligibility is uncertain are not decided by the machine: they are held and raised to a human reviewer (an Escalation), who makes the decision. Records that share a trial registry ID with an already included study are also raised to a human, to avoid double-counting participants. The accuracy of screening is measured against a Benchmark (see "Other relevant information about searching and screening"). The instructions (prompts) the two models receive were developed before registration on a separate set of reference-screened records and then frozen: screening uses prompt set screening-4 (SHA-256 fingerprint 65e2bbdb16f7e0ab63c99831972250a2c21f0038228aebc9b048b0553fdd6285, computed over everything the prompt set sends the models). A frozen prompt set is never edited: any change to the screening prompts or models is a new prompt set, reported as an amendment.

### Other relevant information about searching and screening

> This is a living network meta-analysis, updated autonomously. A scheduled job runs the saved searches every day over a rolling 30-day window, removes duplicates across sources (DOI, PMID, registry ID) and against the Screening Ledger, and screens new records as described above. A day with no new records changes nothing.
>
> Validation: before and during the living phase, the automated pipeline is scored against a Benchmark: (a) back-tests, in which the pipeline is run blind as of a past date against studies whose correct decisions are known from human reviewers (including the Seed Meta-analysis's included and excluded studies), reporting sensitivity and specificity of triage and eligibility decisions and agreement on data extraction and risk of bias; (b) synthetic Dummy Studies, one for each Escalation trigger and each design rule, to show each decision rule behaves as specified; and (c) reference statistical outputs for each meta-analysis engine. The Benchmark is re-run after any change of model or prompt, and every automated decision is labelled with the pipeline version (model IDs and prompt-set version) that made it.

---

## Data collection process

### Data extraction from published articles and reports

Select the option closest to "one reviewer / machine only", or "Other", and paste:

> Data for studies already in the Seed Meta-analysis are carried over from the Seed's published per-study dataset. They are transcribed into the review's evidence store with AI assistance and every value is checked by hand by the review team. The analysis goes live only once it reproduces the Seed's published pooled results within pre-set tolerances (Seed Reproduction).
>
> For each new included study, data are extracted automatically by a large language model (Anthropic Claude Opus), with no routine human check. Sources are used in this order: results posted on ClinicalTrials.gov; open-access full text (PubMed Central XML, or an open-access PDF converted to text); the abstract. Paywalled full texts are not retrieved and authors are not contacted. The source text the model read is stored with the study, so every extraction can be checked later. The model extracts arm-level data (per arm: number randomised and analysed, events, or mean, SD or SE, and the time point) for each review outcome the study reports, and maps each arm to a treatment node at the Seed's level of detail. A drug that meets the eligibility rule but is not yet in the network is added as a new treatment node. A study enters only the outcomes it reports. An outcome whose data cannot be extracted from any source is recorded as "reported, data not extractable" and left out of the pooled estimate.
>
> Design rules are applied by code: in multi-arm trials, eligible arms that map to the same node are combined and a shared control group is handled so that no participant is counted twice; crossover trials use paired data, or first-period data if paired data are unavailable, and are otherwise marked unusable; cluster-randomised trials use cluster-adjusted estimates, or a design-effect adjustment with a stated default intra-cluster correlation, and are otherwise marked unusable.
>
> A human reviewer is involved only through Escalations. A study is held out of every outcome and raised to a human when: its eligibility is uncertain; its outcome definition does not match the review outcome's definition; it shares a trial registry ID with an included study; or it is retracted or receives an expression of concern. The human's decision is recorded, and the next update applies it.

### Study risk of bias or quality assessment

Select **Cochrane RoB 2** from the tool list. Assessment method: select the option closest to "one reviewer / machine only", or "Other", and paste:

> Each new included study is assessed with the Cochrane RoB 2 tool (all five domains, with the overall judgement) by a large language model (Anthropic Claude Opus), from the same source text used for data extraction, with no routine human check. Studies carried over from the Seed Meta-analysis keep the Seed authors' published risk of bias judgements. Authors are not contacted. Agreement of automated RoB 2 judgements with human judgements is measured in the Benchmark.

### Reporting bias assessment

> Small-study effects are assessed for each network and feed the certainty assessment. Because ClinicalTrials.gov is searched, completed trials without published results are also identified.

### Certainty assessment

> Certainty is assessed for every treatment comparison of every outcome, using the same framework as the Seed Meta-analysis (GRADE for network meta-analysis, or CINeMA; see the strategy for data synthesis). Because updates are autonomous, each comparison is rated by fixed, pre-specified rules applied by code rather than by reviewer judgement, from: risk of bias (RoB 2 judgements), heterogeneity, imprecision, inconsistency (node-splitting and global inconsistency tests) and small-study effects. The rules and thresholds are published with the review and versioned with the software.

---

## Current review stage

### Stage of the review at this submission

Tick the version that is true **on the day you submit** (see the README).

**Stage if you submit before Seed data entry starts (recommended).**

| Review stage | Started | Completed |
| --- | --- | --- |
| Pilot work | Yes | No |
| Formal searching/study identification | No | No |
| Screening search results against inclusion criteria | No | No |
| Data extraction or receipt of IPD | No | No |
| Risk of bias/quality assessment | No | No |
| Data synthesis | No | No |

**Stage if you submit after Seed data entry and Seed Reproduction.**

| Review stage | Started | Completed |
| --- | --- | --- |
| Pilot work | Yes | Yes |
| Formal searching/study identification | No | No |
| Screening search results against inclusion criteria | No | No |
| Data extraction or receipt of IPD | Yes | No |
| Risk of bias/quality assessment | No | No |
| Data synthesis | Yes | No |

Free text for either stage:

> Pilot work is building and validating the automated pipeline software. The review starts from a published Seed Meta-analysis (see "Context"): its per-study data are re-used, not re-extracted from primary reports. No searches for new studies have been run, and no new study has been screened, extracted or assessed. [Only if submitting after Seed Reproduction: The Seed's published data have been entered and the Seed's pooled results reproduced; no new evidence has been added.]

### Review status

> The review is currently planned or ongoing.

### Publication of review results

> Results are published in English, continuously, on the project website, with a dated, citable version for every update. Methods and validation results will also be published in a peer-reviewed journal.

---

## Review affiliation, funding and peer review

### Review team members

`⟨FILL: for each team member: title, first name, last name, email, ORCID (optional), organisation, country, conflicts of interest⟩`

PROSPERO emails every listed team member, and the record is published only after each of them approves.

### Named contact (review guarantor)

`⟨FILL: name, email, ORCID, organisation, country⟩`

### Review affiliation

`⟨FILL: organisation and web address, or "None"⟩`

### Funding source

`⟨CONFIRM: if the project has no grant, select "Review has no specific/external funding"⟩`. If an organisation pays for the language-model and computing costs, name it here.

### Peer review

> There has been no peer review of this planned review.

---

## Additional information

### Review conflict of interest

`⟨FILL: any interests, or "None"⟩`

### Availability of full protocol

`⟨CONFIRM⟩` Suggested:

> A full protocol has been written (methods specification, decision rules, design decisions and versioned model prompts). It will be made publicly available on the project website when the Living Meta-analysis goes live; the methods in this record are complete without it.

### Country

`⟨FILL: the country where the review is carried out⟩`
