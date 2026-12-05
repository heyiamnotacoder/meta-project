"""Why some of the topical Seed's published estimates are not reproduced: what was found,
with its evidence (#9). The Seed published its extraction workbooks and results, but not
the analysis datasets it built from them, so a difference that the workbooks and results
cannot settle is recorded here rather than guessed away. Each trace names the Treatments
it explains; an estimate that stops matching later is not covered until it is traced."""

from collections.abc import Mapping

from meta_project.evidence import Trace

TRACES: Mapping[str, Trace] = {
    "iga-success": Trace(
        why=(
            "The Seed's network has 140 trials; the loaded data give 136. Against placebo, "
            "the number of trials for every Treatment matches the Seed's Summary of findings, "
            "so the four missing trials are head-to-head comparisons. The steroid estimates "
            "differ most (when traced: TCS moderate 4.24 vs the Seed's 4.46, TCS very potent "
            "7.89 vs 8.34). Our intervals are slightly narrower, which fits less between-trial "
            "variation without those trials. The workbooks don't show which four trials the "
            "Seed added, and its IGA analysis dataset was not published."
        ),
        treatments=(
            "bendazac-3pct",
            "brepocitinib-1pct",
            "cipamfylline-0-15pct",
            "crisaborole-2pct",
            "delgocitinib-0-25pct",
            "delgocitinib-0-5pct",
            "difamilast-0-3pct",
            "difamilast-1pct",
            "ds107-1pct",
            "ds107-5pct",
            "e6005-0-2pct",
            "pf-07038124-0-01pct",
            "pimecrolimus-1pct",
            "pimecrolimus-1pct-with-tcs-potent",
            "roflumilast-0-15pct",
            "ruxolitinib-1-5pct",
            "suprofen-1pct",
            "tacrolimus-0-03pct",
            "tacrolimus-0-03pct-with-tcs-moderate",
            "tacrolimus-0-1pct",
            "tapinarof-1pct",
            "tcs-mild",
            "tcs-moderate",
            "tcs-potent",
            "tcs-very-potent",
            "tofacitinib-2pct",
            "ufenamate-5pct",
            "ur-1505-1pct",
        ),
    ),
    "clinician-signs-binary": Trace(
        why=(
            "Every point estimate is within 0.15 of the Seed's. The largest difference is TCS "
            "potent (when traced: 8.30 vs the Seed's 8.15). Yasuda 1976 compares potent with "
            "mild steroid in 29 participants and potent steroid with placebo in 37 others. "
            "Summing its two potent-steroid groups gives 8.30; using one gives 7.94. The "
            "Seed's 8.15 lies between, so it handled this trial in a way its files don't "
            "show. The Seed's network has 32 trials: 31 are pooled here, and Asada 1987 is "
            "disconnected (the Seed analysed it on its own, in pairs_primary_clin_rep_bin.xlsx)."
        ),
        treatments=(
            "brepocitinib-1pct",
            "crisaborole-2pct",
            "delgocitinib-0-25pct",
            "delgocitinib-0-5pct",
            "difamilast-0-3pct",
            "difamilast-1pct",
            "pf-07038124-0-01pct",
            "pimecrolimus-1pct",
            "roflumilast-0-15pct",
            "ruxolitinib-1-5pct",
            "sb414-2pct",
            "sb414-6pct",
            "tacrolimus-0-1pct",
            "tapinarof-1pct",
            "tcs-mild",
            "tcs-moderate",
            "tcs-potent",
        ),
    ),
    "application-site-reactions": Trace(
        why=(
            "Most differences are in the second decimal of a wide interval. The exception is "
            "pimecrolimus 1% (when traced: 1.69 vs the Seed's 1.44). Four pimecrolimus trials "
            "report site reactions in two or three rows at one timepoint: CASM981C2322 2005, "
            "Ho 2003, Hoeger 2009 and Murrell 2007. The rule that reproduces the Seed's E6005 "
            "and crisaborole estimates (the last row with the first row's label) does not "
            "reproduce its pimecrolimus estimate, and its files don't show which rows it "
            "used. The Seed's network has 83 trials; 80 are pooled here."
        ),
        treatments=(
            "azathioprine-4pct-and-tcs-potent",
            "crisaborole-2pct",
            "ds107-1pct",
            "ds107-5pct",
            "pimecrolimus-1pct",
            "pimecrolimus-1pct-with-tcs-potent",
            "roflumilast-0-15pct",
            "sb414-6pct",
            "suprofen-1pct",
            "tacrolimus-0-03pct",
            "tacrolimus-0-03pct-with-tcs-moderate",
            "tapinarof-1pct",
            "tcs-moderate",
            "tcs-potent",
            "tofacitinib-2pct",
            "ufenamate-5pct",
        ),
    ),
}
