# Reference outputs for a Seed's own gemtc priors (#10), computed once with R gemtc.
# Regenerate with:  Rscript tests/fixtures/gemtc/smoking-seed-priors.R   (a few minutes)
#
# The smoking network of smoking.R, random effects, with the priors the systemic Seed
# (Drucker 2024) set for every binary Outcome in its published code:
#   mtc.model(net, hy.prior = mtc.hy.prior("var", "dlnorm", -2.99, 1/1.74^2),
#             om.scale = (log(30)/1.96)^2/15)
# so mu, d ~ N(0, (15 * om.scale)^2) and the between-study variance ~ logN(-2.99, 1.74^2).
# The node-split models keep gemtc's defaults, as the Seed's code runs mtc.nodesplit
# without these priors.
library(gemtc)
library(jsonlite)

set.seed(20261206)
data(smoking)
network <- smoking
treatments <- as.character(network$treatments$id)
reference <- treatments[1]
N_ADAPT <- 5000
N_ITER <- 100000
HY_PRIOR <- mtc.hy.prior("var", "dlnorm", -2.99, 1 / 1.74^2)
OM_SCALE <- (log(30) / 1.96)^2 / 15

quantiles <- function(samples) {
  x <- as.numeric(as.matrix(samples))
  q <- quantile(x, c(0.025, 0.5, 0.975), names = FALSE)
  list(median = q[2], lower = q[1], upper = q[3], sd = sd(x))
}

model <- mtc.model(network, linearModel = "random", n.chain = 4,
                   hy.prior = HY_PRIOR, om.scale = OM_SCALE)
result <- mtc.run(model, n.adapt = N_ADAPT, n.iter = N_ITER)
vs_reference <- relative.effect(result, t1 = reference, preserve.extra = FALSE)$samples
effects <- lapply(setdiff(treatments, reference), function(t) {
  c(list(treatment = t), quantiles(vs_reference[, paste0("d.", reference, ".", t)]))
})
sucra_scores <- sucra(rank.probability(result, preferredDirection = 1))
splits <- summary(mtc.nodesplit(network, linearModel = "random", n.chain = 4,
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
  source = paste0("R ", R.version$major, ".", R.version$minor, ", gemtc ",
                  packageVersion("gemtc"), ", JAGS ", rjags::jags.version()),
  settings = list(n_chain = 4, n_adapt = N_ADAPT, n_iter = N_ITER, preferred_direction = "higher",
                  hy_prior = "var ~ dlnorm(-2.99, 1/1.74^2)", om_scale = OM_SCALE),
  random = list(
    om_scale = model$om.scale,
    effects = effects,
    sucra = lapply(names(sucra_scores), function(t) list(treatment = t, score = unname(sucra_scores[t]))),
    node_splits = node_splits,
    psrf = gelman.diag(result$samples, multivariate = FALSE)$psrf[, 1],
    sd = quantiles(result$samples[, "sd.d"])
  )
)
write_json(out, "tests/fixtures/gemtc/smoking-seed-priors.json", auto_unbox = TRUE, digits = NA,
           pretty = TRUE)
