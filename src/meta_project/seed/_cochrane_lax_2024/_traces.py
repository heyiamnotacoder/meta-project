"""Why some of the topical Seed's published estimates are not reproduced: what was found,
with its evidence (#9). The Seed published its extraction workbooks and results, but not
the analysis datasets it built from them, so a difference that the workbooks and results
cannot settle is recorded here rather than guessed away."""

from collections.abc import Mapping

TRACES: Mapping[str, str] = {
    "iga-success": (
        "The Seed's network has 140 trials; the loaded data give 136. Against placebo, the "
        "number of trials for every Treatment matches the Seed's Summary of findings, so the "
        "four missing trials are head-to-head comparisons. The steroid estimates differ "
        "most (TCS moderate 4.24 vs 4.46, TCS very potent 7.89 vs 8.34). Our intervals are "
        "slightly narrower, which fits less between-trial variation without those trials. "
        "11 of 28 point estimates are within 0.01. The workbooks don't show which "
        "four trials the Seed added, and its IGA analysis dataset was not published."
    ),
    "clinician-signs-binary": (
        "8 of 17 point estimates are within 0.01, and all are within 0.15. The largest "
        "difference is TCS potent (8.30 vs 8.15). Yasuda 1976 compares potent with mild "
        "steroid in 29 participants and potent steroid with placebo in 37 others. Summing "
        "its two potent-steroid groups gives 8.30; using one gives 7.94. The Seed's 8.15 "
        "lies between, so it handled this trial in a way its files don't show. The Seed's "
        "network has 32 trials: 31 are pooled here, and Asada 1987 is disconnected (the "
        "Seed analysed it on its own, in pairs_primary_clin_rep_bin.xlsx)."
    ),
    "application-site-reactions": (
        "17 of 22 point estimates are within 0.01. Most of the other differences are in "
        "the second decimal of a wide interval. The exception is pimecrolimus 1% (1.69 vs "
        "1.44). Four pimecrolimus trials report site reactions in two or three rows at one "
        "timepoint: CASM981C2322 2005, Ho 2003, Hoeger 2009 and Murrell 2007. The rule that "
        "reproduces the Seed's E6005 and crisaborole estimates (the last row with the first "
        "row's label) does not reproduce its pimecrolimus estimate, and its files don't "
        "show which rows it used. The Seed's network has 83 trials; 80 are pooled here."
    ),
}
