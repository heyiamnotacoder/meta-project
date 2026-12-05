# Reference outputs of R netmeta for continuous Outcomes (#31): mean difference (MD) and
# standardised mean difference (SMD: meta::pairwise's Cohen's d), computed once.
# Regenerate from the repository root with:  Rscript tests/fixtures/netmeta/continuous.R
# Needs R with netmeta 3.7-0 (and its meta) and jsonlite. R is never a runtime dependency.
#
# Data: netmeta's Stowe2010 dataset (adjuvant drugs in advanced Parkinson's disease, change
# in off-time; Stowe et al. 2010, Cochrane Database Syst Rev), 29 trials, one with three arms,
# heterogeneous enough for tau^2 > 0 on both measures. Lower (less off-time) is better.
#
# Writes stowe-md.json and stowe-smd.json in the shape of migraine.json, with `estimate`
# (on the analysis scale) where the binary fixtures have `log_or`, plus each study's
# pairwise contrasts as netmeta's pairwise() makes them.
library(netmeta)
library(jsonlite)

out_dir <- "tests/fixtures/netmeta"
data(Stowe2010)

arms <- do.call(rbind, lapply(seq_len(nrow(Stowe2010)), function(i) {
  row <- Stowe2010[i, ]
  do.call(rbind, lapply(1:3, function(j) {
    treatment <- row[[paste0("t", j)]]
    if (is.na(treatment) || treatment == "") return(NULL)
    data.frame(study = as.character(row$study),
               treatment = gsub(" ", "-", tolower(as.character(treatment))),
               mean = row[[paste0("y", j)]], sd = row[[paste0("sd", j)]],
               total = row[[paste0("n", j)]])
  }))
}))

fit_network <- function(arms, reference, better, sm) {
  pw <- pairwise(treat = treatment, mean = mean, sd = sd, n = total, studlab = study,
                 data = arms, sm = sm)
  nma <- netmeta(pw, reference.group = reference, common = TRUE, random = TRUE,
                 method.tau = "DL")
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
                    ": pairwise(sm = \"", sm, "\") with meta's defaults"),
    reference = reference,
    better = better,
    measure = sm,
    arms = arms,
    contrasts = data.frame(study = pw$studlab, treatment = pw$treat1, versus = pw$treat2,
                           estimate = pw$TE, se = pw$seTE),
    pooled_treatments = rownames(nma$TE.common),
    Q = nma$Q, df = nma$df.Q, I2 = nma$I2, tau2 = nma$tau2,
    common = model_output("common"),
    random = model_output("random")
  )
}

for (sm in c("MD", "SMD")) {
  fixture <- fit_network(arms, "placebo", "lower", sm)
  write_json(fixture, file.path(out_dir, paste0("stowe-", tolower(sm), ".json")),
             auto_unbox = TRUE, digits = NA, pretty = TRUE, dataframe = "rows")
}
