# Reference outputs for the walking-skeleton network, computed once with R netmeta.
# Regenerate with:  Rscript tests/fixtures/netmeta/skeleton.R
# The arm-level data below must match evidence/skeleton-demo/studies/*.yaml.
library(netmeta)
library(jsonlite)

arms <- data.frame(
  study     = c("DEMO-1", "DEMO-1", "DEMO-2", "DEMO-2", "DEMO-3", "DEMO-3", "DEMO-4", "DEMO-4"),
  treatment = c("placebo", "alfadrug", "placebo", "alfadrug", "placebo", "betadrug", "alfadrug", "betadrug"),
  events    = c(10, 14, 12, 48, 8, 18, 28, 22),
  total     = c(100, 100, 120, 118, 90, 92, 105, 100)
)

pw <- pairwise(treat = treatment, event = events, n = total, studlab = study,
               data = arms, sm = "OR")
nma <- netmeta(pw, reference.group = "placebo", common = TRUE, random = TRUE,
               method.tau = "DL")

effects <- function(model) {
  te <- if (model == "common") nma$TE.common else nma$TE.random
  se <- if (model == "common") nma$seTE.common else nma$seTE.random
  others <- setdiff(rownames(te), "placebo")
  lapply(others, function(t) list(
    treatment = t,
    log_or = te[t, "placebo"],
    se = se[t, "placebo"],
    lower = te[t, "placebo"] - qnorm(0.975) * se[t, "placebo"],
    upper = te[t, "placebo"] + qnorm(0.975) * se[t, "placebo"]
  ))
}

out <- list(
  source = paste0("R ", R.version$major, ".", R.version$minor, ", netmeta ", packageVersion("netmeta")),
  arms = arms,
  reference = "placebo",
  Q = nma$Q,
  df = nma$df.Q,
  tau2 = nma$tau2,
  common = effects("common"),
  random = effects("random")
)
write_json(out, "tests/fixtures/netmeta/skeleton.json", auto_unbox = TRUE, digits = NA,
           pretty = TRUE, dataframe = "rows")
