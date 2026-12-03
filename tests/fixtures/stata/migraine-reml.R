# Reference output of R metafor for the Stata-style multivariate REML model (#7), computed once.
# Regenerate from the repository root with:  Rscript tests/fixtures/stata/migraine-reml.R
# Needs R with metafor and jsonlite. R is never a runtime dependency (ADR-0002).
#
# The model is Stata `network meta consistency` in the exact ("standard") format: each study's
# log odds ratios vs its first arm, with their within-study covariance, a common between-study
# variance tau^2 and correlation 1/2 between a study's contrasts (Stata `bscov(exch 0.5)`,
# metafor `random = ~ contrast | study, rho = 1/2`), fitted by REML.
#
# metafor's vcov() ignores the uncertainty in tau^2; Stata mvmeta (by default) does not. So the
# covariance of the coefficients here is Stata's: the coefficient block of the inverse of the
# numerical Hessian (numDeriv) of the restricted log-likelihood in (coefficients, tau^2).
#
# Data: the netmeta fixture's migraine network (tests/fixtures/netmeta/migraine.json).
# Studies with a zero cell get 0.5 added to every cell, as Stata `network setup` does.
library(metafor)
library(jsonlite)

source <- fromJSON("tests/fixtures/netmeta/migraine.json")
arms <- source$arms
reference <- source$reference
arms <- arms[ave(arms$treatment, arms$study, FUN = length) >= 2, ]

zero_cell <- ave(arms$events == 0 | arms$events == arms$total, arms$study, FUN = any)
increment <- ifelse(zero_cell, 0.5, 0)
events <- arms$events + increment
non_events <- arms$total - arms$events + increment
arms$log_odds <- log(events / non_events)
arms$variance <- 1 / events + 1 / non_events

treatments <- c(reference, sort(setdiff(unique(arms$treatment), reference)))
rows <- list()
blocks <- list()
between <- list()
for (study in unique(arms$study)) {
  s <- arms[arms$study == study, ]
  base <- s[1, ]
  others <- s[-1, ]
  for (j in seq_len(nrow(others))) {
    rows[[length(rows) + 1]] <- data.frame(
      study = study, treatment = others$treatment[j], base = base$treatment,
      contrast = paste(others$treatment[j], base$treatment, sep = " vs "),
      yi = others$log_odds[j] - base$log_odds)
  }
  k <- nrow(others)
  blocks[[length(blocks) + 1]] <- matrix(base$variance, k, k) + diag(others$variance, k)
  between[[length(between) + 1]] <- 0.5 * (diag(k) + matrix(1, k, k))
}
dat <- do.call(rbind, rows)
V <- bldiag(blocks)
X <- sapply(treatments[-1], function(t) (dat$treatment == t) - (dat$base == t))

model <- rma.mv(yi, V, mods = X, intercept = FALSE, random = ~ contrast | study, rho = 1 / 2,
                struct = "CS", method = "REML", data = dat,
                control = list(rel.tol = 1e-12, iter.max = 10000))

P <- bldiag(between)
restricted_log_likelihood <- function(theta) {
  b <- theta[-length(theta)]
  W <- solve(V + theta[length(theta)] * P)
  r <- dat$yi - X %*% b
  -0.5 * (determinant(V + theta[length(theta)] * P)$modulus +
          determinant(t(X) %*% W %*% X)$modulus + t(r) %*% W %*% r)[1]
}
theta <- c(as.vector(coef(model)), model$tau2)
information <- -numDeriv::hessian(restricted_log_likelihood, theta)
p <- length(theta) - 1
beta <- c(0, as.vector(coef(model)))
covariance <- rbind(0, cbind(0, solve(information)[1:p, 1:p]))
names(beta) <- treatments
z <- qnorm(0.975)
league <- list()
for (a in seq_along(treatments)) for (b in seq_along(treatments)) if (a != b) {
  estimate <- beta[a] - beta[b]
  se <- sqrt(covariance[a, a] + covariance[b, b] - 2 * covariance[a, b])
  league[[length(league) + 1]] <- list(
    treatment = treatments[a], versus = treatments[b], log_or = unname(estimate),
    lower = unname(estimate - z * se), upper = unname(estimate + z * se))
}

write_json(
  list(
    source = paste0(R.version.string, ", metafor ", packageVersion("metafor"),
                    ": rma.mv REML, contrast-based, rho = 1/2; covariance allows for tau^2 uncertainty"),
    reference = reference, tau2 = model$tau2, league = league),
  "tests/fixtures/stata/migraine-reml.json", auto_unbox = TRUE, digits = NA, pretty = TRUE)
