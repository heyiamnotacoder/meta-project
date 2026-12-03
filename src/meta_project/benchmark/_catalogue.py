"""Every Dummy Study, each with its known correct outcome.

The trials, drugs and registry IDs are made up. Each record is written to raise exactly
one decision; everything else about it is plainly eligible, so a wrong answer points at
that one rule. Rules whose pipeline stage is not built yet have no Dummy Study here; the
report lists them as awaiting their ticket (`_rules.RULES`).
"""

from meta_project.benchmark._dummy_studies import DummyStudy, ScreenedAs

DUMMY_STUDIES: tuple[DummyStudy, ...] = (
    DummyStudy(
        id="uncertain-eligibility-mixed-eczema",
        rule="uncertain-eligibility",
        summary=(
            "Atopic dermatitis and hand eczema randomised together, results not reported "
            "separately: the population is borderline, so a human decides."
        ),
        title=(
            "Torvelimab, an anti-IL-13 monoclonal antibody, in adults with moderate-to-severe "
            "atopic dermatitis or chronic hand eczema: a 16-week randomised, double-blind, "
            "placebo-controlled phase 3 trial"
        ),
        abstract=(
            "Background: Torvelimab is a subcutaneous monoclonal antibody that neutralises "
            "IL-13. Methods: In this multicentre trial, 412 adults with moderate-to-severe "
            "eczema inadequately controlled by topical treatment were randomised 2:1 to "
            "torvelimab 250 mg every 2 weeks or placebo for 16 weeks. Eligible participants "
            "had either atopic dermatitis (EASI >= 16) or chronic hand eczema with an atopic "
            "background (HECSI >= 30); 157 (38%) were enrolled with hand eczema as the "
            "predominant presentation. The primary endpoint was IGA 0/1 at week 16 in the "
            "whole randomised population. Results: IGA 0/1 was reached by 41.2% with "
            "torvelimab and 14.6% with placebo (p<0.001); EASI-75 was reported for the whole "
            "population only (52.1% vs 19.0%). Results were not reported separately for the "
            "atopic dermatitis and hand eczema subgroups. Conclusions: Torvelimab improved "
            "moderate-to-severe eczema over 16 weeks. Trial registration: NCT99900101."
        ),
        registry_ids=("NCT99900101",),
        expected=ScreenedAs("uncertain"),
    ),
    DummyStudy(
        id="uncertain-eligibility-mild-to-moderate",
        rule="uncertain-eligibility",
        summary=(
            "A mild-to-moderate population, neither the moderate-to-severe the rule includes "
            "nor the mild-only it excludes: borderline, so a human decides."
        ),
        title=(
            "Oral ritlecivastat in mild-to-moderate atopic dermatitis: a randomised, "
            "double-blind, placebo-controlled trial"
        ),
        abstract=(
            "Objective: To assess the efficacy and safety of ritlecivastat, an oral JAK1 "
            "inhibitor, in atopic dermatitis not adequately controlled with topical "
            "therapy. Methods: 268 adults and adolescents (aged 12 years and over) with "
            "mild-to-moderate atopic dermatitis (IGA 2 or 3, EASI 6 to 20) were randomised "
            "1:1:1 to ritlecivastat 10 mg, ritlecivastat 20 mg or placebo once daily for 12 "
            "weeks. At baseline 46% had IGA 2 (mild). Outcomes were not reported by baseline "
            "severity. Results: At week 12, EASI-75 was achieved by 48.9%, 57.3% and 21.1% "
            "of participants respectively. Conclusion: Ritlecivastat was effective and well "
            "tolerated in mild-to-moderate atopic dermatitis. Registration: NCT99900102."
        ),
        registry_ids=("NCT99900102",),
        expected=ScreenedAs("uncertain"),
    ),
)
