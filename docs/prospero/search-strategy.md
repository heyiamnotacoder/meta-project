# Search Strategy: atopic dermatitis Living Meta-analyses

This document describes the Search Strategy of **each** atopic dermatitis pilot of the Meta Project (systemic and topical treatments). Each Living Meta-analysis owns its own Search Strategy; the two are identical apart from the first search window, so they are described together. Both run the same high-recall search. Which records are eligible for which Living Meta-analysis is decided at screening, against each one's eligibility rule.

The search is deliberately broad: atopic dermatitis and a sensitive randomised-trial filter, with no drug terms. New drugs and new drug classes (for example a first-in-class biologic) are therefore found without changing the search. Tested on records added in October 2026, the strings below returned 103 PubMed records, 51 Europe PMC records and 35 ClinicalTrials.gov studies (5 with posted results). That volume is screened automatically.

## How the search runs

- **Frequency:** daily, by a scheduled job.
- **Window:** each daily run searches a rolling 30-day window, by the date a record entered the database (PubMed, Europe PMC) or was last updated (ClinicalTrials.gov). The overlap catches records whose trial tags or results appear late. A record already in the Screening Ledger is never screened again.
- **First window:** starts at the Seed Meta-analysis's last search date, not at the Seed's publication date:
  - systemic pilot: the Drucker living NMA's last search, November 2025 (exact date confirmed from the Seed dataset);
  - topical pilot: the Cochrane NMA's last search, 29 June 2023.
- **Duplicates** across the three sources are removed by DOI, PMID and trial registry ID.
- **Not searched:** Cochrane CENTRAL and Embase (no free programmatic access), preprint servers (preprints are never accepted as evidence), and paywalled publisher pages.

`{START}` and `{END}` below are the window's first and last dates.

## 1. PubMed (NCBI E-utilities, `esearch`)

Date limit: `datetype=edat`, `mindate={START}`, `maxdate={END}` (Entrez date, the date the record entered PubMed).

```
("Dermatitis, Atopic"[mh] OR "Eczema"[mh] OR eczema*[tiab] OR "atopic dermatitis"[tiab] OR neurodermatitis[tiab])
AND
(randomized controlled trial[pt] OR controlled clinical trial[pt] OR randomized[tiab] OR randomised[tiab]
 OR placebo[tiab] OR randomly[tiab] OR trial[tiab] OR groups[tiab] OR drug therapy[sh])
NOT (animals[mh] NOT humans[mh])
NOT preprint[pt]
```

The trial filter is the Cochrane Highly Sensitive Search Strategy (sensitivity-maximising version) for PubMed, with "randomised" added.

## 2. Europe PMC (REST search API)

```
(TITLE_ABS:("atopic dermatitis" OR "atopic eczema" OR eczema OR neurodermatitis))
AND (TITLE_ABS:(randomized OR randomised OR randomly OR placebo OR trial))
AND NOT SRC:PPR
AND FIRST_IDATE:[{START} TO {END}]
```

`SRC:PPR` (preprints) is excluded. Europe PMC also returns most PubMed records; these are removed as duplicates.

## 3. ClinicalTrials.gov (API v2, `/studies`)

```
query.cond      = atopic dermatitis OR eczema
filter.advanced = AREA[StudyType]INTERVENTIONAL
                  AND AREA[DesignAllocation]RANDOMIZED
                  AND AREA[LastUpdatePostDate]RANGE[{START},{END}]
```

A study found here contributes data only through results posted on ClinicalTrials.gov (a Registry Result) or through its journal publication. A Registry Result is replaced by the journal publication, matched on registry ID, once that appears.

## Changes to this strategy

The strategy is stored with each Living Meta-analysis in the project's version-controlled evidence store, so every change has a date and a reason. Any change is also submitted to PROSPERO as an amendment.
