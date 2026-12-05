# How the topical AD back-test set was built

`topical-ad.json` is the back-test set for the topical AD Living Meta-analysis, scored against its Seed (Lax 2024, Cochrane CD015064.pub2). It was built on 2026-12-05.

## Window

- `through` is the Seed's last search, 2023-06-29.
- `asOf` is two years earlier, 2021-06-29, so the window holds enough Seed-included reports to score while staying inside the Seed's own search.
- A study belongs in the set only if one of its PubMed reports entered PubMed (Entrez date, `EDAT`) inside the window, because that is what the blind daily search can see (ADR-0008).

## Queries

The back-test runs the PubMed query of the Living Meta-analysis's own Search Strategy (`evidence/topical-ad/living-meta-analysis.yaml`, added at go-live, #23): the PubMed strategy registered with PROSPERO for this review (the Cochrane highly sensitive search for randomised trials, with the eczema terms). The set gives no `queries` of its own; the back-test refuses a set that does while the definition has a Search Strategy. It searches PubMed alone (ADR-0008), so the strategy's Europe PMC and ClinicalTrials.gov queries are not run.

Running the query over the window on 2026-12-05 returned 1,968 records. It retrieved every PMID in the set except Saeki 2019 (34263481, entered PubMed 2021-07-15). That study is kept: a Seed-included study the strategy does not find is a real search miss, and the back-test reports it as one.

## Studies

Every Seed-included study came from the Seed's Characteristics of included studies. Each was matched to PubMed through its trial registrations (the PubMed record's registry accession numbers), with ClinicalTrials.gov titles where a registration had no linked paper.

- `evidenceStudy` names the study file in `evidence/topical-ad/studies/` for the studies whose Seed arm data is loaded (#9). Those are the studies whose extraction and RoB 2 are scored. The others (Fujita 2021, Gether 2023, Gower 2022, Salava 2021) are scored for screening only.
- Left out because no report entered PubMed inside the window: Nakagawa 2021 (Entrez date 2021-06-12), NCT04664153, NCT04773587, NCT04773600, NCT05014568, NCT05032859, NCT04530643, and the trials published in 2019–2020.
- Left out because no PubMed record could be matched: Mowla 2021, Handa 2022 (the fexofenadine paper by that name is a different trial) and Dähnhardt 2021 (its only match entered PubMed in 2019). If the search retrieves one of these, it is scored as a record outside the Seed, so specificity may read slightly low.

The set lists no Seed exclusions. Specificity is counted over every retrieved record that is not a Seed-included study, so it needs none; add Seed exclusions with their `seedReason` if the report should show the Seed's reason next to a disagreement.
