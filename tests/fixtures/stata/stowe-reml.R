# Reference output of R metafor for the Stata-style multivariate REML model (#7) on
# continuous data (#31), computed once.
# Regenerate from the repository root with:  Rscript tests/fixtures/stata/stowe-reml.R
# Run tests/fixtures/netmeta/continuous.R first: its stowe-md.json holds the arm data.
# Needs R with metafor, numDeriv and jsonlite. R is never a runtime dependency (ADR-0002).
#
# The contrasts are built as Stata `network setup` (version 1.4.1, network_setup.ado) builds
# them in the "standard" format, each study's arms vs its first arm in network order:
#   md:  mean differences, each arm's own SD (default sdpool(off));
#        Var = sd_t^2/n_t + sd_b^2/n_b, Cov = sd_b^2/n_b.
#   smd: Hedges' g with the SD pooled over all of the study's arms (default sdpool(on)) and
#        df = sum(n - 1); J and K exact (White & Thomas 2005, equations 9 and 14):
#        g = J (m_t - m_b) / s, Var = 1/n_t + 1/n_b + K g^2, Cov = 1/n_b + K g_t g_u.
# The model and the coefficient covariance (allowing for tau^2 uncertainty, as Stata mvmeta
# does) are as in migraine-reml.R.
library(metafor)
library(jsonlite)

source <- fromJSON("tests/fixtures/netmeta/stowe-md.json")
reference <- source$reference
arms <- source$arms
treatments <- c(reference, sort(setdiff(unique(arms$treatment), reference)))
arms$rank <- match(arms$treatment, treatments)

J <- function(x) exp(lgamma(x / 2) - log(sqrt(x / 2)) - lgamma((x - 1) / 2))
K <- function(x) 1 - (x - 2) / (x * J(x)^2)

set_up <- function(s, measure) {
  s <- s[order(s$rank), ]
  base <- s[1, ]
  others <- s[-1, ]
  if (measure == "MD") {
    y <- others$mean - base$mean
    S <- matrix(base$sd^2 / base$total, nrow(others), nrow(others)) +
      diag(others$sd^2 / others$total, nrow(others))
  } else {
    df <- sum(s$total - 1)
    pooled_sd <- sqrt(sum((s$total - 1) * s$sd^2) / df)
    y <- J(df) * (others$mean - base$mean) / pooled_sd
    S <- matrix(1 / base$total, nrow(others), nrow(others)) +
      diag(1 / others$total, nrow(others)) + K(df) * outer(y, y)
  }
  list(rows = data.frame(study = base$study, treatment = others$treatment,
                         base = base$treatment,
                         contrast = paste(others$treatment, base$treatment, sep = " vs "),
                         yi = y),
       S = S, P = 0.5 * (diag(nrow(others)) + matrix(1, nrow(others), nrow(others))))
}

fit_reml <- function(measure) {
  setups <- lapply(split(arms, factor(arms$study, levels = unique(arms$study))), set_up,
                   measure = measure)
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
                    "), rho = 1/2; covariance allows for tau^2 uncertainty"),
    reference = reference, measure = measure,
    contrasts = data.frame(study = dat$study, treatment = dat$treatment, versus = dat$base,
                           estimate = dat$yi, variance = diag(V)),
    tau2 = model$tau2, league = league)
}

for (measure in c("MD", "SMD")) {
  write_json(fit_reml(measure),
             paste0("tests/fixtures/stata/stowe-reml-", tolower(measure), ".json"),
             auto_unbox = TRUE, digits = NA, pretty = TRUE, dataframe = "rows")
}
