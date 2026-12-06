"""Why some of the systemic Seed's printed results are not reproduced: what was found, with
its evidence (#10). Each trace names the Treatments it explains; an estimate that stops
matching later is not covered until it is traced.

The evidence is a run of the Seed's own `gemtc` code (data preparation, model and
`set.seed(1000)`, 100,000 iterations) on Supplement 1, in R gemtc 1.1-2 with JAGS: an
independent reproduction of the Seed's analysis that shares none of our code.
"""

from collections.abc import Mapping

from meta_project.evidence import Trace

TRACES: Mapping[str, Trace] = {
    "poem": Trace(
        why=(
            "Supplement 2 prints abrocitinib 200 mg's SUCRA as 0.32, but its own table ranks "
            "the dose second of ten: its change in POEM against placebo (-8.4) is behind only "
            "upadacitinib 30 mg's. The Seed's own code on the same data gives a SUCRA of 0.93 "
            "for it, as we do (0.93), and every other SUCRA of the table to within 0.01: 0.32 "
            "is most likely a misprint."
        ),
        treatments=("abrocitinib-200mg-od",),
    ),
    "dlqi": Trace(
        why=(
            "Lebrikizumab's change in DLQI against placebo is printed as -4.7 (-6.4, -2.8); "
            "ours is -4.56 (-6.37, -2.78). Two runs of the Seed's own code on the same data "
            "(seeds 1000 and 2) give -4.58 (-6.34, -2.83) and -4.60 (-6.38, -2.75), as we "
            "do, so the 0.1 gap is not Monte Carlo error, nor in our loading or engine: the "
            "printed estimate does not follow from Supplement 1's data by the Seed's published "
            "code. Its analysis script read its working workbook (dated 2023-12-13), not "
            "Supplement 1, which may not match it for this comparison's few trials; its own "
            "GRADE table (eTable 6) prints lebrikizumab's direct estimate as -6.6 (-6.3, "
            "-2.9), an estimate outside its own interval."
        ),
        treatments=("lebrikizumab-500mg-250mg-q2w",),
    ),
    "pp-nrs": Trace(
        why=(
            "Most likely Monte Carlo variation in the credible interval bounds; every "
            "estimate matches. Ours for abrocitinib 100 mg are -2.17 and -1.05 (printed -2.1 "
            "and -1.1) and for abrocitinib 200 mg the upper bound is -1.87 (printed -1.8). "
            "Three runs of the Seed's own code on the same data (seeds 1000, 1 and 2) give "
            "-2.14 to -2.15 and -1.03 to -1.06 for abrocitinib 100 mg and -1.83 to -1.87 for "
            "abrocitinib 200 mg's upper bound. For both upper bounds, two of the three runs "
            "land outside the printed one too. For abrocitinib 100 mg's lower bound all three "
            "fall within the printed -2.1's rounding, and ours misses it by 0.018. The bounds "
            "move by up to 0.04 between runs, more than twice our Monte Carlo error, which "
            "does not count the error of the Seed's own run."
        ),
        treatments=("abrocitinib-100mg-od", "abrocitinib-200mg-od"),
    ),
}
"""Outcome -> what explains its mismatches."""
