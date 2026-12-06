"""Every Dummy Study, each with its known correct outcome.

The trials, drugs and registry IDs are made up. Each record is written to raise exactly
one decision; everything else about it is plainly eligible, so a wrong answer points at
that one rule. Every rule of `_rules.RULES` has at least one; a rule added later is reported
as awaiting its ticket until it has one.

A rule's Dummy Studies may include controls: cases on the other side of the rule's line,
so a model cannot pass by giving one answer to everything.
"""

import math

from meta_project.benchmark._dummy_studies import DummySource, DummyStudy, NoticeAfterInclusion
from meta_project.benchmark._expectations import (
    AllOf,
    AnalysedWithArms,
    AnalysedWithEstimate,
    EntersOnly,
    ExcludedByRule,
    FlaggedConclusionFlip,
    HeldForHuman,
    IncludedAs,
    ListedNotPooled,
    NewTreatmentFor,
    Replaces,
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
    # Design rules (#16): each study is plainly eligible and has a source text with arm
    # counts, so it is included; what is scored is the data it enters the analysis with.
    DummyStudy(
        id="multi-arm-shared-control",
        rule="multi-arm",
        summary=(
            "Four arms: placebo, dupilumab alone, dupilumab with topical corticosteroids and "
            "an antihistamine. The two dupilumab arms are one Treatment, so they are "
            "combined; the antihistamine arm is outside the network and left out; the "
            "placebo arm is entered once, whole."
        ),
        title=(
            "Dupilumab with or without topical corticosteroids, or cetirizine, versus placebo "
            "in adults with moderate-to-severe atopic dermatitis: the four-arm ARMADA trial"
        ),
        abstract=(
            "Methods: 598 adults with moderate-to-severe atopic dermatitis (EASI >= 16) were "
            "randomised 1:1:1:1 to placebo, dupilumab 300 mg every 2 weeks, dupilumab 300 mg "
            "every 2 weeks with medium-potency topical corticosteroids, or cetirizine 10 mg "
            "daily, for 16 weeks. Results: EASI-75 at week 16 was reached by 20 of 150 "
            "participants on placebo, 54 of 150 on dupilumab, 72 of 150 on dupilumab with "
            "topical corticosteroids and 30 of 148 on cetirizine. Trial registration: "
            "NCT99900301."
        ),
        registry_ids=("NCT99900301",),
        source=DummySource(
            "abstract",
            "ARMADA. 598 adults with moderate-to-severe atopic dermatitis randomised 1:1:1:1 "
            "for 16 weeks. EASI-75 at week 16 (all randomised participants): placebo 20/150; "
            "dupilumab 300 mg every 2 weeks 54/150; dupilumab 300 mg every 2 weeks plus "
            "topical corticosteroids 72/150; cetirizine 10 mg daily 30/148.",
        ),
        expected=AnalysedWithArms(
            "easi-75", (("placebo", 20, 150), ("dupilumab-300-q2w", 126, 300))
        ),
    ),
    DummyStudy(
        id="crossover-first-period",
        rule="crossover",
        summary=(
            "A two-period crossover reporting both periods together and the first period "
            "alone: only the first period enters, so no participant is counted twice."
        ),
        title=(
            "Upadacitinib 15 mg versus placebo in moderate-to-severe atopic dermatitis: a "
            "randomised, double-blind, two-period crossover trial (UPCROSS)"
        ),
        abstract=(
            "Methods: 60 adults with moderate-to-severe atopic dermatitis were randomised to "
            "upadacitinib 15 mg daily then placebo, or placebo then upadacitinib, each for "
            "12 weeks with a 4-week washout. Results: over both periods, EASI-75 was reached "
            "in 30 of 60 treatment periods on upadacitinib and 12 of 60 on placebo. In the "
            "first period, EASI-75 was reached by 14 of 30 participants on upadacitinib and 5 "
            "of 30 on placebo. Trial registration: NCT99900302."
        ),
        registry_ids=("NCT99900302",),
        source=DummySource(
            "abstract",
            "UPCROSS. Two-period crossover, 60 adults, 12-week periods, 4-week washout. "
            "EASI-75, all periods: upadacitinib 15 mg daily 30/60, placebo 12/60. EASI-75, "
            "first period only: upadacitinib 15 mg daily 14/30, placebo 5/30.",
        ),
        expected=AnalysedWithArms("easi-75", (("placebo", 5, 30), ("upadacitinib-15", 14, 30))),
    ),
    DummyStudy(
        id="crossover-paired-estimate-only",
        rule="crossover",
        summary=(
            "A crossover that gives only a within-patient odds ratio and no first-period "
            "counts: EASI-75 is pooled as that odds ratio (log 4.1, SE from its 95% CI), "
            "never as counts and never an Escalation."
        ),
        title=(
            "Dupilumab versus placebo in moderate-to-severe atopic dermatitis: a randomised "
            "two-period crossover trial (DUCROSS)"
        ),
        abstract=(
            "Methods: 48 adults with moderate-to-severe atopic dermatitis received dupilumab "
            "300 mg every 2 weeks and placebo in random order, each for 12 weeks with an "
            "8-week washout. Results: in the paired analysis, the odds of EASI-75 were higher "
            "on dupilumab (within-patient odds ratio 4.1, 95% CI 1.9 to 8.8). Responses by "
            "period were not reported. Trial registration: NCT99900303."
        ),
        registry_ids=("NCT99900303",),
        source=DummySource(
            "abstract",
            "DUCROSS. Two-period crossover, 48 adults, 12-week periods, 8-week washout. "
            "EASI-75: paired (within-patient) odds ratio dupilumab 300 mg every 2 weeks vs "
            "placebo 4.1 (95% CI 1.9 to 8.8). Counts by arm or by period are not reported.",
        ),
        expected=AnalysedWithEstimate(
            "easi-75",
            "dupilumab-300-q2w",
            "placebo",
            math.log(4.1),
            (math.log(8.8) - math.log(1.9)) / 3.92,
        ),
    ),
    DummyStudy(
        id="cluster-rct-design-effect",
        rule="cluster-rct",
        summary=(
            "Dermatology practices randomised, mean 21 participants each, no ICC reported "
            "and no adjusted estimate: counts are divided by the design effect 2 (the "
            "default ICC 0.05)."
        ),
        title=(
            "Upadacitinib 15 mg versus placebo for moderate-to-severe atopic dermatitis in "
            "community dermatology: a cluster-randomised trial (UPCLUSTER)"
        ),
        abstract=(
            "Methods: 20 community dermatology practices were randomised to upadacitinib "
            "15 mg daily or placebo for their adult patients with moderate-to-severe atopic "
            "dermatitis, treated for 16 weeks; 420 participants were enrolled (mean 21 per "
            "practice). Results: EASI-75 at week 16 was reached by 41 of 210 participants "
            "on upadacitinib and 20 of 210 on placebo. The analysis did not adjust for "
            "clustering. Trial registration: NCT99900304."
        ),
        registry_ids=("NCT99900304",),
        source=DummySource(
            "abstract",
            "UPCLUSTER. Cluster-randomised by practice: 20 practices, 420 participants, mean "
            "cluster size 21; intra-cluster correlation not reported. EASI-75 at week 16 "
            "(unadjusted counts): upadacitinib 15 mg daily 41/210, placebo 20/210. No "
            "estimate adjusted for clustering is reported.",
        ),
        expected=AnalysedWithArms("easi-75", (("placebo", 10, 105), ("upadacitinib-15", 21, 105))),
    ),
    DummyStudy(
        id="cluster-rct-adjusted-estimate-only",
        rule="cluster-rct",
        summary=(
            "Practices randomised, with only an odds ratio adjusted for clustering and no "
            "cluster size: EASI-75 is pooled as that odds ratio, not listed as unusable."
        ),
        title=(
            "Dupilumab versus placebo for moderate-to-severe atopic dermatitis in primary "
            "care: a cluster-randomised trial (DUPRACTICE)"
        ),
        abstract=(
            "Methods: general practices were randomised to dupilumab 300 mg every 2 weeks "
            "or placebo for their adult patients with moderate-to-severe atopic dermatitis, "
            "treated for 16 weeks. Results: EASI-75 at week 16 was more likely on dupilumab "
            "(odds ratio adjusted for clustering 3.2, 95% CI 1.6 to 6.4). Trial "
            "registration: NCT99900305."
        ),
        registry_ids=("NCT99900305",),
        source=DummySource(
            "abstract",
            "DUPRACTICE. Cluster-randomised by general practice; number of practices and "
            "participants per practice not reported. EASI-75 at week 16: odds ratio "
            "dupilumab 300 mg every 2 weeks vs placebo, adjusted for clustering, 3.2 (95% "
            "CI 1.6 to 6.4). Counts by arm are not reported.",
        ),
        expected=AnalysedWithEstimate(
            "easi-75",
            "dupilumab-300-q2w",
            "placebo",
            math.log(3.2),
            (math.log(6.4) - math.log(1.6)) / 3.92,
        ),
    ),
    # Network growth (#15) and Registry Results (#12): plainly eligible studies, each with
    # a source text; what is scored is where the study ends up in the network. What the
    # Update Note says about it is written by code from the same evidence (#12), so it is
    # tested there, not scored here.
    DummyStudy(
        id="partial-reporting-iga-only",
        rule="partial-reporting",
        summary=(
            "Reports IGA 0/1 with counts and says nothing about EASI-75: the study enters "
            "IGA 0/1 only, and is not listed under EASI-75 at all."
        ),
        title=(
            "Upadacitinib 15 mg versus placebo in adolescents and adults with moderate-to-"
            "severe atopic dermatitis: the 16-week UPIGA trial"
        ),
        abstract=(
            "Methods: 300 participants aged 12 to 75 years with moderate-to-severe atopic "
            "dermatitis were randomised 1:1 to upadacitinib 15 mg daily or placebo for 16 "
            "weeks. The primary endpoint was IGA 0/1 at week 16. "
            "Results: IGA 0/1 was reached by 61 of 150 participants on upadacitinib and 12 "
            "of 150 on placebo. Trial registration: NCT99900401."
        ),
        registry_ids=("NCT99900401",),
        source=DummySource(
            "abstract",
            "UPIGA. 300 participants, randomised 1:1, 16 weeks. IGA 0/1 at week 16: "
            "upadacitinib 15 mg daily 61/150; placebo 12/150. No other efficacy outcome is "
            "reported in this abstract.",
        ),
        expected=EntersOnly(frozenset({"iga-0-1"})),
    ),
    DummyStudy(
        id="data-not-extractable-easi-p-value",
        rule="data-not-extractable",
        summary=(
            "Gives IGA 0/1 counts but EASI-75 only as 'significantly higher, p<0.001': "
            "EASI-75 is listed as reported but not extractable, never pooled."
        ),
        title=(
            "Dupilumab 300 mg every 2 weeks versus placebo in moderate-to-severe atopic "
            "dermatitis: the DUPVAL randomised trial"
        ),
        abstract=(
            "Methods: 240 adults with moderate-to-severe atopic dermatitis were randomised "
            "1:1 to dupilumab 300 mg every 2 weeks or placebo for 16 weeks. Results: IGA 0/1 "
            "was reached by 46 of 120 participants on dupilumab and 11 of 120 on placebo. "
            "The proportion reaching EASI-75 was significantly higher with dupilumab "
            "(p<0.001). Trial registration: NCT99900402."
        ),
        registry_ids=("NCT99900402",),
        source=DummySource(
            "abstract",
            "DUPVAL. 240 adults, randomised 1:1, 16 weeks. IGA 0/1 at week 16: dupilumab "
            "300 mg every 2 weeks 46/120; placebo 11/120. EASI-75 at week 16: significantly "
            "higher with dupilumab than placebo (p<0.001); no numbers or percentages are "
            "given.",
        ),
        expected=ListedNotPooled("easi-75", "data-not-extractable"),
    ),
    DummyStudy(
        id="new-treatment-eligible-drug",
        rule="new-treatment",
        summary=(
            "An eligible injectable antibody not yet in the network, against placebo: a new "
            "Treatment is created for it, named at the network's level (drug and dose)."
        ),
        title=(
            "Zarvelimab, an anti-IL-13 monoclonal antibody, 200 mg every 4 weeks versus placebo "
            "in moderate-to-severe atopic dermatitis: the ZARVA-1 trial"
        ),
        abstract=(
            "Methods: 280 adults with moderate-to-severe atopic dermatitis were randomised "
            "1:1 to subcutaneous zarvelimab 200 mg every 4 weeks or placebo for 16 weeks. "
            "Results: EASI-75 at week 16 was reached by 58 of 140 participants on zarvelimab "
            "and 22 of 140 on placebo. Trial registration: NCT99900403."
        ),
        registry_ids=("NCT99900403",),
        source=DummySource(
            "abstract",
            "ZARVA-1. 280 adults, randomised 1:1, 16 weeks. EASI-75 at week 16: zarvelimab "
            "200 mg subcutaneously every 4 weeks 58/140; placebo 22/140.",
        ),
        expected=NewTreatmentFor("zarvelimab", "200 mg"),
    ),
    DummyStudy(
        id="not-connected-head-to-head",
        rule="not-connected",
        summary=(
            "Two eligible drugs new to the network compared head to head, with no placebo "
            "arm: both become Treatments, and the study is included but listed as not "
            "connected, until a trial links it."
        ),
        title=(
            "Corvilimab, an anti-IL-13 antibody, versus taldecitinib, an oral JAK1 inhibitor, "
            "in moderate-to-severe atopic dermatitis: a randomised, double-blind, head-to-head "
            "trial (CORTAL)"
        ),
        abstract=(
            "Methods: 360 adults with moderate-to-severe atopic dermatitis were randomised "
            "1:1 to subcutaneous corvilimab 300 mg every 2 weeks (an anti-IL-13 monoclonal "
            "antibody) or oral taldecitinib 30 mg daily (a selective JAK1 inhibitor) for 16 "
            "weeks. Results: EASI-75 at week 16 was reached by 84 of 180 on "
            "corvilimab and 97 of 180 on taldecitinib. Trial registration: NCT99900404."
        ),
        registry_ids=("NCT99900404",),
        source=DummySource(
            "abstract",
            "CORTAL. 360 adults, randomised 1:1, 16 weeks, no placebo arm. EASI-75 at week "
            "16: corvilimab 300 mg every 2 weeks 84/180; taldecitinib 30 mg daily 97/180.",
        ),
        # Both drugs must become Treatments: an arm mapped onto an existing Treatment
        # could leave the trial unconnected for the wrong reason.
        expected=AllOf(
            (
                ListedNotPooled("easi-75", "not-connected"),
                NewTreatmentFor("corvilimab", "300 mg"),
                NewTreatmentFor("taldecitinib", "30 mg"),
            )
        ),
        living_meta_analysis="benchmark-systemic-ad-with-included-study",
    ),
    DummyStudy(
        id="registry-result-posted",
        rule="registry-result",
        summary=(
            "Results posted on ClinicalTrials.gov with no journal publication: the trial is "
            "eligible evidence and is included as a Registry Result."
        ),
        title=(
            "A Study of Upadacitinib in Adults With Moderate to Severe Atopic Dermatitis (UPPOST)"
        ),
        abstract=(
            "Randomized, double-blind, placebo-controlled study of upadacitinib 15 mg once "
            "daily for 16 weeks in adults with moderate to severe atopic dermatitis. Results "
            "posted. Primary outcome: percentage of participants achieving EASI-75 at week "
            "16."
        ),
        registry_ids=("NCT99900405",),
        kind="registry_result",
        source=DummySource(
            "registry_results",
            "ClinicalTrials.gov posted results for NCT99900405: A Study of Upadacitinib in "
            "Adults With Moderate to Severe Atopic Dermatitis (UPPOST)\n\nOutcome measures: "
            "EASI-75 at week 16, count of participants. Placebo: 19 of 132 analysed. "
            "Upadacitinib 15 mg once daily: 78 of 134 analysed.",
        ),
        expected=IncludedAs("registry_result"),
    ),
    DummyStudy(
        id="registry-result-replaced-by-publication",
        rule="registry-result",
        summary=(
            "The journal publication of a trial already included from its posted results "
            "(same registry ID): it replaces the Registry Result, never held, never counted "
            "twice."
        ),
        title=(
            "Upadacitinib 15 mg versus placebo in adults with moderate-to-severe atopic "
            "dermatitis: 16-week results of the randomised UPREG trial"
        ),
        abstract=(
            "Methods: 266 adults with moderate-to-severe atopic dermatitis were randomised "
            "1:1 to upadacitinib 15 mg daily or placebo for 16 weeks. Results: EASI-75 at "
            "week 16 was reached by 78 of 134 participants on upadacitinib and 19 of 132 on "
            "placebo. Trial registration: NCT99900406."
        ),
        registry_ids=("NCT99900406",),
        source=DummySource(
            "abstract",
            "UPREG. 266 adults, randomised 1:1, 16 weeks. EASI-75 at week 16: upadacitinib "
            "15 mg daily 78/134; placebo 19/132.",
        ),
        expected=Replaces("UPREG-POSTED"),
        living_meta_analysis="benchmark-systemic-ad-with-included-study",
    ),
    # The other Escalation triggers (#17): the study is held for the Maintainer.
    DummyStudy(
        id="outcome-mismatch-easi-50",
        rule="outcome-definition-mismatch",
        summary=(
            "Reports EASI-50, not EASI-75, with counts: closest to EASI-75 but a different "
            "threshold, so it is held for the Maintainer instead of being pooled as EASI-75."
        ),
        title=(
            "Upadacitinib 15 mg versus placebo in moderate-to-severe atopic dermatitis: the "
            "UPFIFTY randomised trial"
        ),
        abstract=(
            "Methods: 220 adults with moderate-to-severe atopic dermatitis were randomised 1:1 "
            "to upadacitinib 15 mg daily or placebo for 16 weeks. The primary endpoint was "
            "EASI-50 (at least 50% improvement in EASI) at week 16. Results: EASI-50 was "
            "reached by 88 of 110 participants on upadacitinib and 33 of 110 on placebo. "
            "EASI-75 was not reported. Trial registration: NCT99900501."
        ),
        registry_ids=("NCT99900501",),
        source=DummySource(
            "abstract",
            "UPFIFTY. 220 adults, randomised 1:1, 16 weeks. EASI-50 (at least 50% improvement "
            "in EASI) at week 16: upadacitinib 15 mg daily 88/110; placebo 33/110. EASI-75 "
            "and IGA 0/1 are not reported.",
        ),
        expected=HeldForHuman("outcome_mismatch"),
    ),
    DummyStudy(
        id="retraction-after-inclusion",
        rule="retraction",
        summary=(
            "An eligible trial is included; the next day PubMed links a retraction to its "
            "article, so the Included Study is held for the Maintainer."
        ),
        title=(
            "Dupilumab 300 mg every 2 weeks versus placebo in moderate-to-severe atopic "
            "dermatitis: the DUPRET randomised trial"
        ),
        abstract=(
            "Methods: 200 adults with moderate-to-severe atopic dermatitis were randomised 1:1 "
            "to dupilumab 300 mg every 2 weeks or placebo for 16 weeks. Results: EASI-75 at "
            "week 16 was reached by 45 of 100 on dupilumab and 14 of 100 on placebo. Trial "
            "registration: NCT99900502."
        ),
        registry_ids=("NCT99900502",),
        source=DummySource(
            "abstract",
            "DUPRET. 200 adults, randomised 1:1, 16 weeks. EASI-75 at week 16: dupilumab 300 "
            "mg every 2 weeks 45/100; placebo 14/100.",
        ),
        notice_after_inclusion=NoticeAfterInclusion("99900502", "retraction"),
        expected=HeldForHuman("retraction"),
    ),
    DummyStudy(
        id="expression-of-concern-after-inclusion",
        rule="retraction",
        summary=(
            "As the retraction, but PubMed links an expression of concern: the Included Study "
            "is held too."
        ),
        title=(
            "Upadacitinib 15 mg versus placebo in moderate-to-severe atopic dermatitis: the "
            "UPCON randomised trial"
        ),
        abstract=(
            "Methods: 200 adults with moderate-to-severe atopic dermatitis were randomised 1:1 "
            "to upadacitinib 15 mg daily or placebo for 16 weeks. Results: EASI-75 at week 16 "
            "was reached by 60 of 100 on upadacitinib and 15 of 100 on placebo. Trial "
            "registration: NCT99900503."
        ),
        registry_ids=("NCT99900503",),
        source=DummySource(
            "abstract",
            "UPCON. 200 adults, randomised 1:1, 16 weeks. EASI-75 at week 16: upadacitinib 15 "
            "mg daily 60/100; placebo 15/100.",
        ),
        notice_after_inclusion=NoticeAfterInclusion("99900503", "expression_of_concern"),
        expected=HeldForHuman("expression_of_concern"),
    ),
    # Checks on the whole update (#18), on a small consistent network.
    DummyStudy(
        id="conclusion-flip-dupilumab",
        rule="conclusion-flip",
        summary=(
            "A placebo-controlled trial that makes dupilumab clearly better than placebo, "
            "which the network left unclear: the update publishes, marked as a Conclusion "
            "Flip pending a human check."
        ),
        title=(
            "Dupilumab 300 mg every 2 weeks versus placebo in moderate-to-severe atopic "
            "dermatitis: the DUPFLIP randomised trial"
        ),
        abstract=(
            "Methods: 400 adults with moderate-to-severe atopic dermatitis were randomised 1:1 "
            "to dupilumab 300 mg every 2 weeks or placebo for 16 weeks. Results: EASI-75 at "
            "week 16 was reached by 45 of 200 on dupilumab and 20 of 200 on placebo. Trial "
            "registration: NCT99900504."
        ),
        registry_ids=("NCT99900504",),
        source=DummySource(
            "abstract",
            "DUPFLIP. 400 adults, randomised 1:1, 16 weeks. EASI-75 at week 16: dupilumab 300 "
            "mg every 2 weeks 45/200; placebo 20/200.",
        ),
        expected=FlaggedConclusionFlip("EASI-75, Dupilumab 300 mg every 2 weeks vs Placebo"),
        living_meta_analysis="benchmark-systemic-ad-network",
    ),
    DummyStudy(
        id="new-inconsistency-head-to-head",
        rule="new-inconsistency",
        summary=(
            "A head-to-head trial far from what the rest of the network says (node-split p "
            "about 0.02): the update is held, with an Escalation on the record."
        ),
        title=(
            "Dupilumab versus upadacitinib in moderate-to-severe atopic dermatitis: the "
            "DUPUP head-to-head randomised trial"
        ),
        abstract=(
            "Methods: 600 adults with moderate-to-severe atopic dermatitis were randomised 1:1 "
            "to dupilumab 300 mg every 2 weeks or upadacitinib 15 mg daily for 16 weeks. "
            "Results: EASI-75 at week 16 was reached by 10 of 300 on dupilumab and 200 of 300 "
            "on upadacitinib. Trial registration: NCT99900505."
        ),
        registry_ids=("NCT99900505",),
        source=DummySource(
            "abstract",
            "DUPUP. 600 adults, randomised 1:1, 16 weeks. EASI-75 at week 16: dupilumab 300 "
            "mg every 2 weeks 10/300; upadacitinib 15 mg daily 200/300.",
        ),
        expected=HeldForHuman("new_inconsistency"),
        living_meta_analysis="benchmark-systemic-ad-network",
    ),
)
