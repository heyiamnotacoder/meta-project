# Reference outputs of R netmeta for the full frequentist NMA (#6), computed once.
# Regenerate from the repository root with:  Rscript tests/fixtures/netmeta/full-nma.R
# Needs R with netmeta 3.7-0 and jsonlite (see README). R is never a runtime dependency.
#
# Writes one JSON file per network:
#   migraine.json    BMJ 2024 acute migraine NMA, pain freedom at 2 hours, individual drugs
#                    (Karlsson et al. 2024; seed-sources/migraine-bmj-2024). Same-drug dose
#                    arms are summed within each study before fitting, as the authors did.
#   edge-cases.json  a small made-up network: a multi-arm trial with a zero-event arm and a
#                    two-arm trial with no events in either arm.
library(netmeta)
library(jsonlite)

out_dir <- "tests/fixtures/netmeta"

fit_network <- function(arms, reference, better) {
  pooled <- arms[ave(arms$treatment, arms$study, FUN = length) >= 2, ]
  pw <- pairwise(treat = treatment, event = events, n = total, studlab = study,
                 data = pooled, sm = "OR")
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
        treatment = a, versus = b, log_or = te[a, b],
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
        direct = list(log_or = direct$TE[i], lower = direct$lower[i], upper = direct$upper[i]),
        indirect = list(log_or = indirect$TE[i], lower = indirect$lower[i],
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
                    packageVersion("netmeta")),
    reference = reference,
    better = better,
    arms = arms,
    pooled_treatments = rownames(nma$TE.common),
    Q = nma$Q, df = nma$df.Q, I2 = nma$I2, tau2 = nma$tau2,
    common = model_output("common"),
    random = model_output("random")
  )
}

write_fixture <- function(fixture, file) {
  write_json(fixture, file.path(out_dir, file), auto_unbox = TRUE, digits = NA,
             pretty = TRUE, dataframe = "rows")
}

# BMJ 2024 migraine, pain freedom at 2 hours, individual drugs, inverse variance
migraine <- readRDS(file.path(
  "seed-sources/migraine-bmj-2024/repo/results/1. primary outcomes",
  "Pain freedom at 2 hours/df.main - df.rds"))
migraine <- migraine[migraine$eligibility == 1, ]
migraine <- aggregate(cbind(events = r, total = n) ~ id + individual_drug,
                      data = migraine, FUN = sum)
names(migraine)[1:2] <- c("study", "treatment")
migraine <- migraine[order(migraine$study, migraine$treatment), ]
rownames(migraine) <- NULL
write_fixture(fit_network(migraine, "placebo", "higher"), "migraine.json")

# Made-up edge cases: S1 is a three-arm trial with a zero-event arm; S5 has no events at all.
edge <- data.frame(
  study     = c("S1", "S1", "S1", "S2", "S2", "S3", "S3", "S4", "S4", "S5", "S5"),
  treatment = c("placebo", "a", "b", "placebo", "a", "a", "b", "placebo", "b", "placebo", "a"),
  events    = c(0, 6, 9, 5, 15, 10, 14, 3, 12, 0, 0),
  total     = c(40, 40, 42, 60, 58, 50, 52, 45, 47, 30, 30)
)
write_fixture(fit_network(edge, "placebo", "lower"), "edge-cases.json")
