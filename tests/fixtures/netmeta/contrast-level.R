# Reference outputs of R netmeta for networks mixing arm-level and contrast-level studies
# (#33), computed once.
# Regenerate from the repository root with:  Rscript tests/fixtures/netmeta/contrast-level.R
# Run full-nma.R and continuous.R first: migraine.json and stowe-md.json hold the arm data.
# Needs R with netmeta 3.7-0 (and its meta) and jsonlite. R is never a runtime dependency.
#
# A contrast-level study gives each arm's effect vs the study's baseline arm on the analysis
# scale (log odds ratio, mean difference or SMD) with its standard error, and, with two or
# more contrasts, the baseline arm's standard error: the covariance of two contrasts is its
# square (gemtc's data.re format). netmeta takes every pair of a study's arms as TE/seTE, so
# a pair of non-baseline arms i, j gets TE = e_i - e_j and seTE^2 = se_i^2 + se_j^2 - 2 se_b^2.
#
# The arm-level studies are made into pairwise contrasts by pairwise() as in the arm-level
# fixtures, then the contrast-level studies' rows are added and netmeta fits them together.
# The contrast-level studies are made up (labelled contrast-*); they are not from any trial.
#
# Writes contrast-level-or.json (the BMJ migraine network), contrast-level-md.json and
# contrast-level-smd.json (the Stowe 2010 network), in the shape of stowe-md.json, plus
# `contrast_studies`.
library(netmeta)
library(jsonlite)

out_dir <- "tests/fixtures/netmeta"

contrast_studies <- list(
  OR = list(
    list(study = "contrast-paired", baseline = "placebo", baseline_se = NULL,
         contrasts = data.frame(treatment = "rimegepant", estimate = 0.55, se = 0.21)),
    list(study = "contrast-head-to-head", baseline = "lasmiditan", baseline_se = NULL,
         contrasts = data.frame(treatment = "ubrogepant", estimate = -0.10, se = 0.30)),
    list(study = "contrast-three-arm", baseline = "placebo", baseline_se = 0.15,
         contrasts = data.frame(treatment = c("sumatriptan", "eletriptan"),
                                estimate = c(1.10, 1.40), se = c(0.25, 0.27)))
  ),
  MD = list(
    list(study = "contrast-paired", baseline = "placebo", baseline_se = NULL,
         contrasts = data.frame(treatment = "maobi", estimate = -0.9, se = 0.35)),
    list(study = "contrast-three-arm", baseline = "dopamine-agonist", baseline_se = 0.2,
         contrasts = data.frame(treatment = c("comti", "placebo"),
                                estimate = c(-0.2, 1.1), se = c(0.4, 0.38)))
  ),
  SMD = list(
    list(study = "contrast-paired", baseline = "placebo", baseline_se = NULL,
         contrasts = data.frame(treatment = "maobi", estimate = -0.3, se = 0.15)),
    list(study = "contrast-three-arm", baseline = "dopamine-agonist", baseline_se = 0.1,
         contrasts = data.frame(treatment = c("comti", "placebo"),
                                estimate = c(-0.1, 0.4), se = c(0.2, 0.19)))
  )
)

# Every pair of a contrast-level study's arms, as netmeta takes them.
contrast_rows <- function(study) {
  b <- if (is.null(study$baseline_se)) 0 else study$baseline_se^2
  arms <- rbind(data.frame(treatment = study$baseline, estimate = 0, variance = b),
                data.frame(treatment = study$contrasts$treatment,
                           estimate = study$contrasts$estimate,
                           variance = study$contrasts$se^2 - b))
  rows <- list()
  for (i in seq_len(nrow(arms) - 1)) for (j in (i + 1):nrow(arms)) {
    rows[[length(rows) + 1]] <- data.frame(
      studlab = study$study, treat1 = arms$treatment[j], treat2 = arms$treatment[i],
      TE = arms$estimate[j] - arms$estimate[i],
      seTE = sqrt(arms$variance[j] + arms$variance[i]))
  }
  do.call(rbind, rows)
}

fit_network <- function(arms, reference, better, sm) {
  pooled <- arms[ave(arms$treatment, arms$study, FUN = length) >= 2, ]
  pw <- if (sm == "OR") {
    pairwise(treat = treatment, event = events, n = total, studlab = study,
             data = pooled, sm = sm)
  } else {
    pairwise(treat = treatment, mean = mean, sd = sd, n = total, studlab = study,
             data = pooled, sm = sm)
  }
  arm_level <- data.frame(studlab = pw$studlab, treat1 = pw$treat1, treat2 = pw$treat2,
                          TE = pw$TE, seTE = pw$seTE)
  studies <- contrast_studies[[sm]]
  data <- rbind(arm_level, do.call(rbind, lapply(studies, contrast_rows)))
  nma <- netmeta(TE, seTE, treat1, treat2, studlab, data = data, sm = sm,
                 reference.group = reference, common = TRUE, random = TRUE, method.tau = "DL")
  small <- if (better == "higher") "undesirable" else "desirable"
  rank <- netrank(nma, small.values = small)
  split <- netsplit(nma, method = "Back-calculation")
  decomp <- decomp.design(nma)
  z <- qnorm(0.975)

  model_output <- function(model) {
    te <- nma[[paste0("TE.", model)]]
    se <- nma[[paste0("seTE.", model)]]
    trts <- rownames(te)
    league <- list()
    for (a in trts) for (b in trts) if (a != b) {
      league[[length(league) + 1]] <- list(
        treatment = a, versus = b, estimate = te[a, b],
        lower = te[a, b] - z * se[a, b], upper = te[a, b] + z * se[a, b])
    }
    scores <- rank[[paste0("ranking.", model)]]
    direct <- split[[paste0("direct.", model)]]
    indirect <- split[[paste0("indirect.", model)]]
    compare <- split[[paste0("compare.", model)]]
    splits <- list()
    for (i in which(!is.na(compare$p))) {
      pair <- strsplit(as.character(compare$comparison[i]), ":", fixed = TRUE)[[1]]
      splits[[length(splits) + 1]] <- list(
        treatment = pair[1], versus = pair[2],
        direct = list(estimate = direct$TE[i], lower = direct$lower[i], upper = direct$upper[i]),
        indirect = list(estimate = indirect$TE[i], lower = indirect$lower[i],
                        upper = indirect$upper[i]),
        p_value = compare$p[i])
    }
    between <- if (model == "common") {
      q <- decomp$Q.decomp["Between designs", ]
      list(q = q$Q, df = q$df, p_value = q$pval)
    } else {
      q <- decomp$Q.inc.random
      list(q = q$Q, df = q$df, p_value = q$pval)
    }
    list(league = league, p_scores = as.list(scores), node_splits = splits,
         design_by_treatment = between)
  }

  list(
    source = paste0("R ", R.version$major, ".", R.version$minor, ", netmeta ",
                    packageVersion("netmeta"), ", meta ", packageVersion("meta"),
                    ": pairwise(sm = \"", sm, "\") for arm-level studies, TE/seTE for ",
                    "contrast-level ones"),
    reference = reference,
    better = better,
    measure = sm,
    arms = arms,
    contrast_studies = studies,
    pooled_treatments = rownames(nma$TE.common),
    Q = nma$Q, df = nma$df.Q, I2 = nma$I2, tau2 = nma$tau2,
    common = model_output("common"),
    random = model_output("random")
  )
}

write_fixture <- function(fixture, name) {
  write_json(fixture, file.path(out_dir, name), auto_unbox = TRUE, digits = NA, pretty = TRUE,
             dataframe = "rows", null = "null")
}

migraine <- fromJSON(file.path(out_dir, "migraine.json"))
write_fixture(fit_network(migraine$arms, migraine$reference, migraine$better, "OR"),
              "contrast-level-or.json")
stowe <- fromJSON(file.path(out_dir, "stowe-md.json"))
for (sm in c("MD", "SMD")) {
  write_fixture(fit_network(stowe$arms, stowe$reference, stowe$better, sm),
                paste0("contrast-level-", tolower(sm), ".json"))
}
