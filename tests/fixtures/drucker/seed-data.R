# The Drucker 2024 Seed's own data preparation for its binary NMAs, run on its JAMA
# Dermatol 2024 Supplement 1, to check Seed loading (#10) against the Seed's code.
#
# Copied from the Seed's `gemtc` code (seed-sources/drucker-living-nma/
# eczematherapies-website/AD-NMA-Nov-2023-statistical-code.docx): "Prepare data for
# BINARY outcomes", the filter on adolescent trials, and `fpd()` with the arguments of
# the main analyses: fpd(DB, outc, SMD=F, TIM="s", AGE="A"). Only what the binary path
# needs is kept, written with dplyr instead of the tidyverse meta-package. Two changes,
# for this file only: Supplement 1's STUDIES and ARMS sheets start with a citation row
# (skip = 1), and its OUTCOMES sheet has more columns than the code's `col_types`.
#
# Run from the repository root: Rscript tests/fixtures/drucker/seed-data.R
# Needs R with dplyr, readxl and jsonlite. Writes tests/fixtures/drucker/seed-data.json.
suppressPackageStartupMessages({
  library(dplyr)
  library(readxl)
  library(jsonlite)
})

myfile <- "seed-sources/drucker-living-nma/jama-dermatol-2024-supplement/jamadermatol-e242192-s001.xlsx"
ds <- read_xlsx(myfile, sheet = "STUDIES", skip = 1) %>% filter(!is.na(study))
da <- read_xlsx(myfile, sheet = "ARMS", skip = 1) %>% filter(!is.na(study))
do <- read_xlsx(myfile, sheet = "OUTCOMES", col_types = "guess", guess_max = 10000) %>%
  mutate(subgroup = as.character(subgroup), include = as.character(include),
         time = as.character(time)) %>%
  filter(!is.na(study))
dc <- read_xlsx(myfile, sheet = "OutcomeCodes") %>% filter(!is.na(outcome))
ds$tainf <- tolower(ds$tainf)
ds$agegroup <- tolower(ds$agegroup)
ds$nlow <- apply(ds[, paste0("rob", c(1:7))], 1, function(x) sum(grepl("low", x, ignore.case = T)))

## Prepare data for BINARY outcomes (the Seed's code)
db <- filter(do, !is.na(cases)) %>%
  mutate(sampleSize = n, responders = round(cases)) %>%
  transmute(study, subgroup, include, treatment, outcome, time, weeks, sampleSize, responders) %>%
  filter(!is.na(sampleSize), !is.na(responders)) %>%
  left_join(da[, c("study", "treatment", "ref")], by = c("study", "treatment")) %>%
  left_join(ds[, c("study", "agegroup", "tainf", "nlow")], by = "study")
DB <- filter(db, !grepl("Adolescents", study))

## fpd(), binary path, as the Seed wrote it
fpd <- function(DO, OUT, AGE = "A|B", TIM = NULL) {
  if (!is.null(AGE)) DO <- filter(DO, grepl(AGE, include))
  if (!is.null(TIM)) DO <- filter(DO, tolower(time) %in% tolower(TIM))
  DO <- filter(DO, is.na(subgroup))
  DO <- mutate(DO, priority = match(outcome, OUT)) %>% filter(!is.na(priority)) %>%
    group_by(study, time, ref, treatment) %>%
    summarize(minpri = min(priority), outcome = outcome[priority == minpri],
              responders = responders[priority == minpri],
              sampleSize = sampleSize[priority == minpri], .groups = "drop")
  DO
}

analyses <- c("iga", "easi50", "easi75", "easi90", "sae", "wdr")
out <- list()
for (a in analyses) {
  outc <- arrange(filter(dc, !is.na(get(a))), get(a))$outcome
  d <- fpd(DB, outc, TIM = "s", AGE = "A")
  out[[a]] <- transmute(d, study, treatment, outcome, responders, sampleSize)
}
write_json(out, "tests/fixtures/drucker/seed-data.json", pretty = TRUE, digits = NA)
