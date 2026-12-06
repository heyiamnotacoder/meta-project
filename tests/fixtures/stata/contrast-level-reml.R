# Reference outputs of R metafor for the Stata-style multivariate REML model (#7) on
# networks mixing arm-level and contrast-level studies (#33), computed once.
# Regenerate from the repository root with:  Rscript tests/fixtures/stata/contrast-level-reml.R
# Run tests/fixtures/netmeta/contrast-level.R first: its contrast-level-*.json hold the data.
# Needs R with metafor, numDeriv and jsonlite. R is never a runtime dependency (ADR-0002).
#
# Arm-level studies are set up as in migraine-reml.R (log odds ratios, 0.5 added to every cell
# of a study with a zero cell) and stowe-reml.R (mean differences; Hedges' g). A
# contrast-level study's effects vs its baseline arm, e_k with standard errors se_k, and the
# baseline arm's standard error se_b (the covariance of two contrasts is se_b^2) are the same
# data as independent arms with means 0 and e_k and variances se_b^2 and se_k^2 - se_b^2, so
# it is set up exactly like an arm-level study: each arm vs the first in network order.
# The model and the coefficient covariance (allowing for tau^2 uncertainty, as Stata mvmeta
# does) are as in migraine-reml.R.
library(metafor)
library(jsonlite)

J <- function(x) exp(lgamma(x / 2) - log(sqrt(x / 2)) - lgamma((x - 1) / 2))
K <- function(x) 1 - (x - 2) / (x * J(x)^2)

# One study as (treatment, effect, variance) per arm, sorted in network order, for y and S.
set_up_arms <- function(study, treatments, effect, variance, extra = NULL) {
  order <- order(match(study$treatment, treatments))
  m <- effect[order]
  v <- variance[order]
  k <- length(m) - 1
  list(rows = data.frame(study = study$study[1], treatment = study$treatment[order][-1],
                         base = study$treatment[order][1],
                         contrast = paste(study$treatment[order][-1],
                                          study$treatment[order][1], sep = " vs "),
                         yi = m[-1] - m[1]),
       S = matrix(v[1], k, k) + diag(v[-1], k) + (if (is.null(extra)) 0 else extra(m[-1] - m[1])),
       P = 0.5 * (diag(k) + matrix(1, k, k)))
}

arm_level <- function(s, treatments, measure) {
  if (measure == "OR") {
    zero_cell <- any(s$events == 0 | s$events == s$total)
    increment <- if (zero_cell) 0.5 else 0
    events <- s$events + increment
    non_events <- s$total - s$events + increment
    return(set_up_arms(s, treatments, log(events / non_events), 1 / events + 1 / non_events))
  }
  if (measure == "MD") {
    return(set_up_arms(s, treatments, s$mean, s$sd^2 / s$total))
  }
  df <- sum(s$total - 1)
  pooled_sd <- sqrt(sum((s$total - 1) * s$sd^2) / df)
  set_up_arms(s, treatments, J(df) * s$mean / pooled_sd, 1 / s$total,
              extra = function(g) K(df) * outer(g, g))
}

contrast_level <- function(study, treatments) {
  missing <- is.null(study$baseline_se) || is.na(study$baseline_se)
  b <- if (missing) 0 else study$baseline_se^2
  arms <- data.frame(study = study$study, treatment = c(study$baseline, study$contrasts$treatment))
  set_up_arms(arms, treatments, c(0, study$contrasts$estimate),
              c(b, study$contrasts$se^2 - b))
}

fit_reml <- function(fixture, measure) {
  reference <- fixture$reference
  arms <- fixture$arms
  arms <- arms[ave(arms$treatment, arms$study, FUN = length) >= 2, ]
  contrast_studies <- fixture$contrast_studies
  all_treatments <- unique(c(arms$treatment, unlist(lapply(seq_len(nrow(contrast_studies)),
    function(i) c(contrast_studies$baseline[i], contrast_studies$contrasts[[i]]$treatment)))))
  treatments <- c(reference, sort(setdiff(all_treatments, reference)))

  setups <- c(
    lapply(split(arms, factor(arms$study, levels = unique(arms$study))), arm_level,
           treatments = treatments, measure = measure),
    lapply(seq_len(nrow(contrast_studies)), function(i) contrast_level(list(
      study = contrast_studies$study[i], baseline = contrast_studies$baseline[i],
      baseline_se = contrast_studies$baseline_se[[i]],
      contrasts = contrast_studies$contrasts[[i]]), treatments)))
  dat <- do.call(rbind, lapply(setups, `[[`, "rows"))
  V <- bldiag(lapply(setups, `[[`, "S"))
  P <- bldiag(lapply(setups, `[[`, "P"))
  X <- sapply(treatments[-1], function(t) (dat$treatment == t) - (dat$base == t))

  model <- rma.mv(yi, V, mods = X, intercept = FALSE, random = ~ contrast | study,
                  rho = 1 / 2, struct = "CS", method = "REML", data = dat,
                  control = list(optimizer = "optim", optmethod = "BFGS", reltol = 1e-14))

  restricted_log_likelihood <- function(theta) {
    b <- theta[-length(theta)]
    W <- solve(V + theta[length(theta)] * P)
    r <- dat$yi - X %*% b
    -0.5 * (determinant(V + theta[length(theta)] * P)$modulus +
            determinant(t(X) %*% W %*% X)$modulus + t(r) %*% W %*% r)[1]
  }
  p <- ncol(X)
  covariance <- if (model$tau2 > 1e-8) {
    theta <- c(as.vector(coef(model)), model$tau2)
    information <- -numDeriv::hessian(restricted_log_likelihood, theta)
    solve(information)[1:p, 1:p]
  } else {
    vcov(model)  # tau^2 on the boundary: no uncertainty term, as in Stata
  }
  beta <- c(0, as.vector(coef(model)))
  covariance <- rbind(0, cbind(0, covariance))
  names(beta) <- treatments
  z <- qnorm(0.975)
  league <- list()
  for (a in seq_along(treatments)) for (b in seq_along(treatments)) if (a != b) {
    estimate <- beta[a] - beta[b]
    se <- sqrt(covariance[a, a] + covariance[b, b] - 2 * covariance[a, b])
    league[[length(league) + 1]] <- list(
      treatment = treatments[a], versus = treatments[b], estimate = unname(estimate),
      lower = unname(estimate - z * se), upper = unname(estimate + z * se))
  }
  list(
    source = paste0(R.version.string, ", metafor ", packageVersion("metafor"),
                    ": rma.mv REML on Stata network setup contrasts (", tolower(measure),
                    ") and contrast-level studies, rho = 1/2; covariance allows for tau^2 ",
                    "uncertainty"),
    reference = reference, measure = measure, tau2 = model$tau2, league = league)
}

for (measure in c("OR", "MD", "SMD")) {
  name <- paste0("contrast-level-", tolower(measure), ".json")
  fixture <- fromJSON(file.path("tests/fixtures/netmeta", name), simplifyDataFrame = TRUE)
  write_json(fit_reml(fixture, measure),
             file.path("tests/fixtures/stata", paste0("contrast-level-reml-", tolower(measure),
                                                      ".json")),
             auto_unbox = TRUE, digits = NA, pretty = TRUE, dataframe = "rows")
}
