# Reference outputs for the Bayesian engine (Seam 2), computed once with R gemtc.
# Regenerate with:  Rscript tests/fixtures/gemtc/smoking.R   (takes a few minutes)
#
# Network: the smoking cessation dataset shipped with gemtc (Hasselblad 1998;
# Lu & Ades 2006): 24 studies, 4 treatments, two three-arm studies, two zero cells.
# Binomial likelihood, logit link, gemtc's default priors:
#   mu, d ~ N(0, (15 * om.scale)^2),  sd.d ~ U(0, om.scale).
# Long chains keep gemtc's own Monte Carlo error far below the test tolerance.
library(gemtc)
library(jsonlite)

set.seed(20261203)
data(smoking)
network <- smoking
treatments <- as.character(network$treatments$id)
reference <- treatments[1]
N_ADAPT <- 5000
N_ITER <- 100000

quantiles <- function(samples) {
  x <- as.numeric(as.matrix(samples))
  q <- quantile(x, c(0.025, 0.5, 0.975), names = FALSE)
  list(median = q[2], lower = q[1], upper = q[3], sd = sd(x))
}

fit <- function(linearModel) {
  model <- mtc.model(network, linearModel = linearModel, n.chain = 4)
  result <- mtc.run(model, n.adapt = N_ADAPT, n.iter = N_ITER)
  vs_reference <- relative.effect(result, t1 = reference, preserve.extra = FALSE)$samples
  effects <- lapply(setdiff(treatments, reference), function(t) {
    c(list(treatment = t), quantiles(vs_reference[, paste0("d.", reference, ".", t)]))
  })
  ranks <- rank.probability(result, preferredDirection = 1)
  sucra_scores <- sucra(ranks)
  splits <- summary(mtc.nodesplit(network, linearModel = linearModel, n.chain = 4,
                                  n.adapt = N_ADAPT, n.iter = N_ITER))
  node_splits <- lapply(seq_len(nrow(splits$p.value)), function(i) {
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
  out <- list(
    om_scale = model$om.scale,
    effects = effects,
    sucra = lapply(names(sucra_scores), function(t) list(treatment = t, score = unname(sucra_scores[t]))),
    node_splits = node_splits,
    psrf = gelman.diag(result$samples, multivariate = FALSE)$psrf[, 1]
  )
  if (linearModel == "random") out$sd <- quantiles(result$samples[, "sd.d"])
  out
}

arms <- network$data.ab
out <- list(
  source = paste0("R ", R.version$major, ".", R.version$minor, ", gemtc ",
                  packageVersion("gemtc"), ", JAGS ", rjags::jags.version()),
  settings = list(n_chain = 4, n_adapt = N_ADAPT, n_iter = N_ITER, preferred_direction = "higher"),
  arms = data.frame(study = as.character(arms$study), treatment = as.character(arms$treatment),
                    events = arms$responders, total = arms$sampleSize),
  reference = reference,
  common = fit("fixed"),
  random = fit("random")
)
write_json(out, "tests/fixtures/gemtc/smoking.json", auto_unbox = TRUE, digits = NA,
           pretty = TRUE, dataframe = "rows")
