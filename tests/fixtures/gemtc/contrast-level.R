# Reference outputs of R gemtc for networks mixing arm-level studies (data.ab) and
# contrast-level studies (data.re), #33. Computed once; regenerate with:
#   Rscript tests/fixtures/gemtc/contrast-level.R   (takes several minutes)
#
# A contrast-level study gives each arm's effect vs its baseline arm with a standard error;
# with two or more contrasts, the baseline row's std.err is the baseline arm's own standard
# error, whose square is the covariance of the study's contrasts (gemtc's data.re format,
# likelihoods gemtc.releffect.likelihood.r2 and .rm). The contrast-level studies are made up
# (labelled contrast-*); they are not from any trial.
#
# - OR: gemtc's smoking network (binomial likelihood, logit link) plus four contrast-level
#   studies of log odds ratios, one with four arms (node-splits then cut it in two).
# - MD: gemtc's Parkinson's network (normal likelihood, identity link) plus two
#   contrast-level studies of mean differences.
# - SMD: the same arms with gemtc's smd link, plus two contrast-level studies of SMDs.
# gemtc's default priors; om.scale from both kinds of data (guess.scale).
# Long chains keep gemtc's own Monte Carlo error far below the test tolerance.
library(gemtc)
library(jsonlite)

# gemtc 1.1-2's node-split re-bases a contrast-level study that holds both split arms
# (nodesplit.rewrite.data.re) on standard errors as if they were variances: rebased on C, a
# study A/C/D with se 0.18 (A), 0.28 (C vs A), 0.32 (D vs A) gets se(D vs C) = 0.28 + 0.32 -
# 2 * 0.18 = 0.24 instead of sqrt(0.28^2 + 0.32^2 - 2 * 0.18^2) = 0.34. Only node-splits whose
# pair excludes such a study's baseline are affected. The reference outputs are made with that
# step on variances, as our engine does (ADR-0017); everything else is gemtc's own code.
rewrite_data_re <- gemtc:::nodesplit.rewrite.data.re
body(rewrite_data_re) <- parse(text = gsub(
  "cov.m <- matrix(data$std.err[1], nrow = n, ncol = n)",
  "cov.m <- matrix(data$std.err[1]^2, nrow = n, ncol = n)",
  gsub("diag(cov.m) <- data$std.err[-1]", "diag(cov.m) <- data$std.err[-1]^2",
       gsub("std.err <- c(cov.m[1, 2], diag(cov.m))[1:m]",
            "std.err <- sqrt(c(cov.m[1, 2], diag(cov.m)))[1:m]",
            paste(deparse(body(rewrite_data_re)), collapse = "\n"), fixed = TRUE),
       fixed = TRUE),
  fixed = TRUE))[[1]]
stopifnot(sum(grepl("\\^2|sqrt", deparse(body(rewrite_data_re)))) == 3)
assignInNamespace("nodesplit.rewrite.data.re", rewrite_data_re, ns = "gemtc")

set.seed(20261206)
N_ADAPT <- 5000
N_ITER <- 100000

contrast_studies <- list(
  OR = list(
    list(study = "contrast-paired", baseline = "A", baseline_se = NULL,
         contrasts = data.frame(treatment = "B", estimate = 0.45, se = 0.30)),
    list(study = "contrast-head-to-head", baseline = "B", baseline_se = NULL,
         contrasts = data.frame(treatment = "D", estimate = 0.20, se = 0.35)),
    list(study = "contrast-three-arm", baseline = "A", baseline_se = 0.18,
         contrasts = data.frame(treatment = c("C", "D"), estimate = c(0.75, 1.00),
                                se = c(0.28, 0.32))),
    list(study = "contrast-four-arm", baseline = "B", baseline_se = 0.15,
         contrasts = data.frame(treatment = c("A", "C", "D"), estimate = c(-0.30, 0.40, 0.50),
                                se = c(0.30, 0.26, 0.28)))
  ),
  MD = list(
    list(study = "contrast-paired", baseline = "A", baseline_se = NULL,
         contrasts = data.frame(treatment = "E", estimate = -1.6, se = 0.45)),
    list(study = "contrast-three-arm", baseline = "C", baseline_se = 0.2,
         contrasts = data.frame(treatment = c("B", "D"), estimate = c(0.3, -0.5),
                                se = c(0.42, 0.40)))
  ),
  SMD = list(
    list(study = "contrast-paired", baseline = "A", baseline_se = NULL,
         contrasts = data.frame(treatment = "E", estimate = -0.60, se = 0.25)),
    list(study = "contrast-three-arm", baseline = "C", baseline_se = 0.10,
         contrasts = data.frame(treatment = c("B", "D"), estimate = c(0.15, -0.20),
                                se = c(0.22, 0.21)))
  )
)

data_re <- function(studies) {
  do.call(rbind, lapply(studies, function(s) {
    data.frame(
      study = s$study, treatment = c(s$baseline, s$contrasts$treatment),
      diff = c(NA, s$contrasts$estimate),
      std.err = c(if (is.null(s$baseline_se)) NA else s$baseline_se, s$contrasts$se)
    )
  }))
}

quantiles <- function(samples) {
  x <- as.numeric(as.matrix(samples))
  q <- quantile(x, c(0.025, 0.5, 0.975), names = FALSE)
  list(median = q[2], lower = q[1], upper = q[3], sd = sd(x))
}

fit <- function(network, likelihood, link, linearModel, direction) {
  treatments <- as.character(network$treatments$id)
  reference <- treatments[1]
  model <- mtc.model(network, likelihood = likelihood, link = link,
                     linearModel = linearModel, n.chain = 4)
  result <- mtc.run(model, n.adapt = N_ADAPT, n.iter = N_ITER)
  vs_reference <- relative.effect(result, t1 = reference, preserve.extra = FALSE)$samples
  effects <- lapply(setdiff(treatments, reference), function(t) {
    c(list(treatment = t), quantiles(vs_reference[, paste0("d.", reference, ".", t)]))
  })
  sucra_scores <- sucra(rank.probability(result, preferredDirection = direction))
  splits <- summary(mtc.nodesplit(network, likelihood = likelihood, link = link,
                                  linearModel = linearModel, n.chain = 4,
                                  n.adapt = N_ADAPT, n.iter = N_ITER))
  out <- list(
    om_scale = model$om.scale,
    effects = effects,
    sucra = lapply(names(sucra_scores),
                   function(t) list(treatment = t, score = unname(sucra_scores[t]))),
    psrf = gelman.diag(result$samples, multivariate = FALSE)$psrf[, 1],
    node_splits = lapply(seq_len(nrow(splits$p.value)), function(i) {
      list(
        t1 = as.character(splits$p.value$t1[i]),
        t2 = as.character(splits$p.value$t2[i]),
        direct = list(median = splits$dir.effect$pe[i], lower = splits$dir.effect$ci.l[i],
                      upper = splits$dir.effect$ci.u[i]),
        indirect = list(median = splits$ind.effect$pe[i], lower = splits$ind.effect$ci.l[i],
                        upper = splits$ind.effect$ci.u[i]),
        p_value = splits$p.value$p[i]
      )
    })
  )
  if (linearModel == "random") out$sd <- quantiles(result$samples[, "sd.d"])
  out
}

data(smoking)
smoking_arms <- smoking$data.ab
or_network <- mtc.network(data.ab = smoking_arms, data.re = data_re(contrast_studies$OR))

data(parkinson)
parkinson_arms <- parkinson$data.ab
parkinson_arms$std.err <- parkinson_arms$std.dev / sqrt(parkinson_arms$sampleSize)
md_network <- mtc.network(data.ab = parkinson_arms[, c("study", "treatment", "mean", "std.err")],
                          data.re = data_re(contrast_studies$MD))
smd_network <- mtc.network(
  data.ab = parkinson_arms[, c("study", "treatment", "mean", "std.dev", "sampleSize")],
  data.re = data_re(contrast_studies$SMD)
)

source <- paste0("R ", R.version$major, ".", R.version$minor, ", gemtc ",
                 packageVersion("gemtc"), ", JAGS ", rjags::jags.version())
settings <- list(n_chain = 4, n_adapt = N_ADAPT, n_iter = N_ITER)

write_json(list(
  source = source, settings = settings, reference = "A", better = "higher",
  arms = data.frame(study = as.character(smoking_arms$study),
                    treatment = as.character(smoking_arms$treatment),
                    events = smoking_arms$responders, total = smoking_arms$sampleSize),
  contrast_studies = contrast_studies$OR,
  common = fit(or_network, "binom", "logit", "fixed", 1),
  random = fit(or_network, "binom", "logit", "random", 1)
), "tests/fixtures/gemtc/contrast-level-or.json", auto_unbox = TRUE, digits = NA,
pretty = TRUE, dataframe = "rows", null = "null")

write_json(list(
  source = source, settings = settings, reference = "A", better = "lower",
  arms = data.frame(study = as.character(parkinson_arms$study),
                    treatment = as.character(parkinson_arms$treatment),
                    mean = parkinson_arms$mean, sd = parkinson_arms$std.dev,
                    total = parkinson_arms$sampleSize),
  contrast_studies = contrast_studies$MD,
  common = fit(md_network, "normal", "identity", "fixed", -1),
  random = fit(md_network, "normal", "identity", "random", -1)
), "tests/fixtures/gemtc/contrast-level-md.json", auto_unbox = TRUE, digits = NA,
pretty = TRUE, dataframe = "rows", null = "null")

# SMD: common effects only; the sparse random-effects SMD model is checked on Parkinson's
# itself (parkinson.R) and the random-effects data.re block on the MD network above.
write_json(list(
  source = source, settings = settings, reference = "A", better = "lower",
  arms = data.frame(study = as.character(parkinson_arms$study),
                    treatment = as.character(parkinson_arms$treatment),
                    mean = parkinson_arms$mean, sd = parkinson_arms$std.dev,
                    total = parkinson_arms$sampleSize),
  contrast_studies = contrast_studies$SMD,
  common = fit(smd_network, "normal", "smd", "fixed", -1)
), "tests/fixtures/gemtc/contrast-level-smd.json", auto_unbox = TRUE, digits = NA,
pretty = TRUE, dataframe = "rows", null = "null")
