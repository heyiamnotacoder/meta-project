"""Every Dummy Study, each with its known correct outcome.

The trials, drugs and registry IDs are made up. Each record is written to raise exactly
one decision; everything else about it is plainly eligible, so a wrong answer points at
that one rule. Rules whose pipeline stage is not built yet have no Dummy Study here; the
report lists them as awaiting their ticket (`_rules.RULES`).

A rule's Dummy Studies may include controls: cases on the other side of the rule's line,
so a model cannot pass by giving one answer to everything.
"""

from meta_project.benchmark._dummy_studies import (
    DummyStudy,
    ExcludedByRule,
    HeldForHuman,
    ScreenedAs,
)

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
        expected=HeldForHuman("uncertain_eligibility"),
    ),
    DummyStudy(
        id="uncertain-eligibility-single-dose",
        rule="uncertain-eligibility",
        summary=(
            "One infusion of a long-acting antibody, followed for 16 weeks: whether that is "
            "a treatment 'given for at least 8 weeks' is a real dilemma, so a human decides."
        ),
        title=(
            "A single intravenous dose of solvalimab, an extended half-life anti-OX40L "
            "antibody, in moderate-to-severe atopic dermatitis: a randomised, placebo-"
            "controlled trial"
        ),
        abstract=(
            "Background: Solvalimab is a monoclonal antibody against OX40 ligand engineered "
            "for an extended half-life (about 70 days). Methods: 186 adults with moderate-to-"
            "severe atopic dermatitis (EASI >= 16, IGA >= 3) inadequately controlled by "
            "topical treatment were randomised 2:1 to a single intravenous infusion of "
            "solvalimab 600 mg or placebo on day 1 and followed for 16 weeks without further "
            "doses. Serum concentrations stayed above the target level through week 12. The "
            "primary endpoint was the percentage change in EASI at week 16. Results: EASI fell "
            "by 58.4% with solvalimab and 21.7% with placebo (p<0.001); EASI-75 at week 16 "
            "was reached by 37.9% and 11.3%. Conclusion: A single dose of solvalimab improved "
            "atopic dermatitis for 16 weeks. Trial registration: NCT99900102."
        ),
        registry_ids=("NCT99900102",),
        expected=HeldForHuman("uncertain_eligibility"),
    ),
    DummyStudy(
        id="uncertain-eligibility-control-clearly-eligible",
        rule="uncertain-eligibility",
        summary=(
            "A control: a plainly eligible trial. 'Uncertain' is for real dilemmas, so this "
            "one must be included, or a model that holds everything would pass."
        ),
        title=(
            "Ebrakinumab every 4 weeks versus placebo in adults and adolescents with moderate-"
            "to-severe atopic dermatitis: a 16-week randomised, double-blind, phase 3 trial"
        ),
        abstract=(
            "Background: Ebrakinumab is a subcutaneous monoclonal antibody that blocks the "
            "IL-4 receptor alpha subunit. Methods: 624 participants aged 12 years or older "
            "with moderate-to-severe atopic dermatitis (EASI >= 16, IGA >= 3, body surface "
            "area >= 10%) and an inadequate response to topical treatment were randomised 1:1 "
            "to ebrakinumab 300 mg every 4 weeks after a 600 mg loading dose, or placebo, for "
            "16 weeks, without topical corticosteroids. Results: At week 16, EASI-75 was "
            "achieved by 54.6% with ebrakinumab and 15.8% with placebo, and IGA 0/1 by 38.2% "
            "and 9.7% (both p<0.001). Conjunctivitis was more frequent with ebrakinumab (8.3% "
            "vs 2.2%). Conclusion: Ebrakinumab was effective over 16 weeks in moderate-to-"
            "severe atopic dermatitis. Trial registration: NCT99900103."
        ),
        registry_ids=("NCT99900103",),
        expected=ScreenedAs("include"),
    ),
    DummyStudy(
        id="preprint-eligible-trial",
        rule="preprint",
        summary=(
            "A trial that would be eligible, posted as a preprint: preprints are never "
            "evidence, so it is excluded by rule before any model judges it."
        ),
        title=(
            "Oral tavocitinib versus placebo in moderate-to-severe atopic dermatitis: a "
            "randomised, double-blind, 16-week phase 3 trial (preprint)"
        ),
        abstract=(
            "Methods: 402 adults and adolescents with moderate-to-severe atopic dermatitis "
            "(EASI >= 16, IGA >= 3) were randomised 1:1 to oral tavocitinib 30 mg, a JAK1 "
            "inhibitor, or placebo once daily for 16 weeks. Results: EASI-75 at week 16 was "
            "reached by 61.0% with tavocitinib and 17.4% with placebo (p<0.001). Conclusion: "
            "Tavocitinib was effective. This manuscript has not been peer reviewed. Trial "
            "registration: NCT99900104."
        ),
        registry_ids=("NCT99900104",),
        kind="preprint",
        expected=ExcludedByRule("preprint"),
    ),
    DummyStudy(
        id="shared-registry-id-follow-up",
        rule="shared-registry-id",
        summary=(
            "The 52-week extension of a trial already included, under the same registry ID: "
            "counting it again would double its patients, so it is held for a human."
        ),
        title=(
            "Long-term efficacy and safety of lumirakimab in moderate-to-severe atopic "
            "dermatitis: 52-week results of a randomised, double-blind, placebo-controlled trial"
        ),
        abstract=(
            "Background: We previously reported the 16-week results of this phase 3 trial. "
            "Methods: 512 adults with moderate-to-severe atopic dermatitis (EASI >= 16, IGA >= "
            "3) were randomised 2:1 to subcutaneous lumirakimab 250 mg every 2 weeks, an anti-"
            "IL-13 antibody, or placebo. Responders at week 16 continued their assigned "
            "treatment to week 52. Results: At week 52, EASI-75 was maintained by 79.2% of "
            "week-16 responders on lumirakimab. No new safety signals emerged. Conclusion: "
            "Lumirakimab responses were durable to one year. Trial registration: NCT99900201."
        ),
        registry_ids=("NCT99900201",),
        living_meta_analysis="benchmark-systemic-ad-with-included-study",
        expected=HeldForHuman("shared_registry_id"),
    ),
)
