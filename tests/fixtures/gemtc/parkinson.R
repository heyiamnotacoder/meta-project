# Reference outputs for continuous Outcomes in the Bayesian engine (Seam 2, #31),
# computed once with R gemtc. Regenerate with:  Rscript tests/fixtures/gemtc/parkinson.R
#
# Network: the Parkinson's dataset shipped with gemtc (Franchini et al. 2012): 7 studies,
# 5 treatments, one three-arm study; the outcome is the mean off-time reduction (lower is
# better). gemtc's normal likelihood on arm-level data, with gemtc's default priors:
#   m[i,k] ~ N(theta[i,k], se[i,k]^2),  mu, d ~ N(0, (15 * om.scale)^2),  sd.d ~ U(0, om.scale)
# - MD:  link "identity": theta = mu + delta, se = the arm's standard error.
# - SMD: link "smd": theta = (mu + delta) * s_pooled / J, se = sd / sqrt(n), with the SD
#        pooled over the study's arms and J = 1 - 3 / (4 * (N - arms) - 1).
# - MD as relative effects: the same data as gemtc's `parkinson_diff` (`data.re`), built from
#   the arm means. With gemtc's vague priors it is the same model as the arm-level MD, so the
#   arm-level fit is checked against both. Consistency model only.
# Long chains keep gemtc's own Monte Carlo error far below the test tolerance.
library(gemtc)
library(jsonlite)

set.seed(20261205)
data(parkinson)
arms <- parkinson$data.ab
treatments <- sort(as.character(unique(arms$treatment)))
reference <- treatments[1]
N_ADAPT <- 5000
N_ITER <- 100000

# gemtc's identity link reads each arm's standard error; the smd link reads sd and n.
arms$std.err <- arms$std.dev / sqrt(arms$sampleSize)
arm_level <- mtc.network(data.ab = arms)

# The same arms as relative effects vs each study's first arm, as `parkinson_diff` holds
# them: the baseline row's std.err is its mean's SE, the covariance of a multi-arm study's
# contrasts.
relative <- do.call(rbind, lapply(split(arms, arms$study), function(s) {
  base <- s[1, ]
  data.frame(
    study = s$study, treatment = as.character(s$treatment),
    diff = c(NA, s$mean[-1] - base$mean),
    std.err = c(if (nrow(s) > 2) base$std.err else NA, sqrt(s$std.err[-1]^2 + base$std.err^2))
  )
}))
contrast_level <- mtc.network(data.re = relative)

quantiles <- function(samples) {
  x <- as.numeric(as.matrix(samples))
  q <- quantile(x, c(0.025, 0.5, 0.975), names = FALSE)
  list(median = q[2], lower = q[1], upper = q[3], sd = sd(x))
}

fit <- function(network, link, linearModel, node_split = TRUE) {
  model <- mtc.model(network, likelihood = "normal", link = link, linearModel = linearModel,
                     n.chain = 4)
  result <- mtc.run(model, n.adapt = N_ADAPT, n.iter = N_ITER)
  vs_reference <- relative.effect(result, t1 = reference, preserve.extra = FALSE)$samples
  effects <- lapply(setdiff(treatments, reference), function(t) {
    c(list(treatment = t), quantiles(vs_reference[, paste0("d.", reference, ".", t)]))
  })
  ranks <- rank.probability(result, preferredDirection = -1)
  sucra_scores <- sucra(ranks)
  out <- list(
    om_scale = model$om.scale,
    effects = effects,
    sucra = lapply(names(sucra_scores), function(t) list(treatment = t, score = unname(sucra_scores[t]))),
    psrf = gelman.diag(result$samples, multivariate = FALSE)$psrf[, 1]
  )
  if (linearModel == "random") out$sd <- quantiles(result$samples[, "sd.d"])
  if (node_split) {
    splits <- summary(mtc.nodesplit(network, likelihood = "normal", link = link,
                                    linearModel = linearModel, n.chain = 4,
                                    n.adapt = N_ADAPT, n.iter = N_ITER))
    out$node_splits <- lapply(seq_len(nrow(splits$p.value)), function(i) {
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
  }
  out
}

out <- list(
  source = paste0("R ", R.version$major, ".", R.version$minor, ", gemtc ",
                  packageVersion("gemtc"), ", JAGS ", rjags::jags.version()),
  settings = list(n_chain = 4, n_adapt = N_ADAPT, n_iter = N_ITER, preferred_direction = "lower"),
  arms = data.frame(study = as.character(arms$study), treatment = as.character(arms$treatment),
                    mean = arms$mean, sd = arms$std.dev, total = arms$sampleSize),
  reference = reference,
  better = "lower",
  MD = list(common = fit(arm_level, "identity", "fixed"),
            random = fit(arm_level, "identity", "random")),
  SMD = list(common = fit(arm_level, "smd", "fixed"),
             random = fit(arm_level, "smd", "random")),
  MD_relative_effects = list(common = fit(contrast_level, "identity", "fixed", FALSE),
                             random = fit(contrast_level, "identity", "random", FALSE))
)
write_json(out, "tests/fixtures/gemtc/parkinson.json", auto_unbox = TRUE, digits = NA,
           pretty = TRUE, dataframe = "rows")
