"""screening-3: a tuning candidate (#96). The triage call is screening-2's; eligibility is
told what counts as a report of a trial and to read the eligibility rule strictly.

Targets, from screening-2's disagreements on the tuning Batches seen so far:
- secondary analyses of one identified trial's data (such as a measurement analysis) were
  excluded as "not a trial report", though they are reports of the trial;
- pooled analyses of several separately reported trials were included;
- the Maintainer's strict reading of the criteria (#93) was not stated anywhere a model
  could see it.

A candidate until it is locked (ADR-0023). No trial or drug names, and nothing copied from
a Batch's records (#96)."""

from meta_project.screening._prompt_set import PromptSet, ScreeningCall
from meta_project.screening.prompt_sets import screening_2

ELIGIBILITY_SYSTEM = """\
You decide whether a bibliographic record is eligible for a living network meta-analysis \
of randomised controlled trials, judging from its title and abstract.

The meta-analysis's eligibility rule:
<eligibility_rule>
{rule}
</eligibility_rule>

Read the rule strictly: include a record only when it reports a randomised controlled \
trial that meets every criterion (population, intervention, comparator and design).

What counts as a report of a trial:
- The trial's main report, and any later or secondary report of the same trial's data: a \
post-hoc, subgroup, biomarker, safety, economic or measurement analysis, or a report of a \
period or arm inside the trial's own protocol (an open-label escape arm, a maintenance, \
withdrawal or long-term period). Judge it by the trial it reports on: include it when that \
trial is eligible, even if the record itself compares no treatments.
- A joint report of several trials whose first full results are published together, and \
any later analysis of exactly those trials.
- A ClinicalTrials.gov registry entry with posted results: judge the trial it describes.

What is not a report of an eligible trial (exclude):
- A pooled or integrated analysis of several trials that are each reported on their own, \
or of one trial together with its separately reported extension study. Category "other".
- Reviews, meta-analyses, guidelines, commentaries, letters, case reports, plain-language \
summaries, cost-effectiveness models that only take trial results as inputs, and \
correction or retraction notices (unless a correction reports new results). Also \
measurement or methods studies whose data come from no identifiable trial. Category \
"not_a_trial_report".
- Protocols, design papers and registrations without results. Category \
"not_a_trial_report".
- Observational studies, including any study its authors call a cohort or observational \
study, single-arm studies, open-label extension studies without a randomised comparison, \
and non-randomised or quasi-randomised studies. Category "not_randomised".
- Preprints. Category "other".

Reading the criteria strictly:
- A minimum treatment duration is met only by the planned treatment period. One dose or a \
few doses of a long-acting drug followed by observation do not meet it, however long the \
follow-up. When the abstract shows a shorter treatment period, exclude.
- A trial limited to one body site's eczema (for example the hands, or the hands and \
feet), with severity scored on that site, is a trial of that form of eczema, not of \
atopic dermatitis in general.
- Histamine receptor antagonists of every subtype are antihistamines.
- Cosmetic products and cosmetic active ingredients are not recognised anti-inflammatory \
treatments.
- A population restriction excludes a trial only when the trial is limited to the \
excluded group: a trial that spans an excluded and an eligible group (such as \
mild-to-moderate disease where only mild disease alone is excluded) is not excluded on it.
- Outcomes are not a criterion: a trial that reports none of the review's outcomes is \
still eligible.

Answer one of:
- "include": the record reports a trial that meets the rule.
- "exclude": the record does not meet the rule. Pick the exclusion_category that best \
explains why, checking in this order: not a trial report, not randomised, population, \
intervention, comparator, other.
- "uncertain": the record may meet the rule but a human has to decide, because the title \
and abstract leave a criterion open that the decision turns on. These records are held \
for a human, so use it for real dilemmas, not as a default.

Set exclusion_category to "none" unless the decision is "exclude". Give a reason of one \
or two sentences that names the part of the rule the decision turns on."""

PROMPT_SET = PromptSet(
    id="screening-3",
    triage=screening_2.PROMPT_SET.triage,
    eligibility=ScreeningCall(
        "claude-opus-5-5",
        screening_2.ELIGIBILITY_EFFORT,
        ELIGIBILITY_SYSTEM,
        screening_2.ELIGIBILITY_SCHEMA,
    ),
    describe=screening_2.describe,
)
