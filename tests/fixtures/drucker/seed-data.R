# The Drucker 2024 Seed's own data preparation for its main NMAs, run on its JAMA
# Dermatol 2024 Supplement 1, to check Seed loading (#10) against the Seed's code.
#
# The Seed's `gemtc` code (eczematherapies.com, AD-NMA-Nov-2023-statistical-code.docx) may
# not be redistributed, so it is not in the repository (ADR-0018) and this file holds none
# of it. The script reads the Maintainer's private copy of the docx and runs the Seed's own
# sections, found by their headings:
#
# - "ensure variables are in lower case" up to "Prepare data for BINARY outcomes": the
#   numeric columns and the continuous data (change scores: `mean`, `std.err`);
# - "Prepare data for BINARY outcomes" up to "Find subgroup of treatments": the binary data;
# - the `DN` and `DB` filters of the analysis script (adolescent trials, one study);
# - `fpd()`, called with the arguments of the main analyses: TIM = "s", AGE = "A".
#
# What this file adds is only how Supplement 1 is read: its STUDIES and ARMS sheets start
# with a citation row (skip = 1), and OUTCOMES is read with the column types the Seed's
# code gives it (its third column as text).
#
# Run from the repository root:
#   Rscript tests/fixtures/drucker/seed-data.R [path to the docx]
# The path defaults to $DRUCKER_GEMTC_CODE. Needs R with dplyr, readxl, jsonlite and
# dosresmeta (the Seed's code computes SMDs with `covar.smd`). Writes
# tests/fixtures/drucker/seed-data.json.
suppressPackageStartupMessages({
  library(dplyr)
  library(readxl)
  library(jsonlite)
  library(dosresmeta)
})

args <- commandArgs(trailingOnly = TRUE)
code_docx <- if (length(args) > 0) args[[1]] else Sys.getenv("DRUCKER_GEMTC_CODE")
if (!nzchar(code_docx) || !file.exists(code_docx)) {
  stop("Give the path to the Seed's AD-NMA-Nov-2023-statistical-code.docx")
}

# The docx as lines of R: one line per paragraph.
seed_code <- function(docx) {
  folder <- tempfile()
  unzip(docx, files = "word/document.xml", exdir = folder)
  xml <- paste(readLines(file.path(folder, "word/document.xml"), warn = FALSE), collapse = "")
  paragraphs <- regmatches(xml, gregexpr("<w:p[ >].*?</w:p>", xml, perl = TRUE))[[1]]
  text <- vapply(paragraphs, function(p) {
    runs <- regmatches(p, gregexpr("<w:t[^>]*>[^<]*</w:t>", p, perl = TRUE))[[1]]
    paste(gsub("<[^>]+>", "", runs), collapse = "")
  }, "", USE.NAMES = FALSE)
  entities <- c("&lt;" = "<", "&gt;" = ">", "&quot;" = "\"", "&apos;" = "'", "&amp;" = "&")
  for (e in names(entities)) text <- gsub(e, entities[[e]], text, fixed = TRUE)
  text
}

first <- function(lines, pattern, from = 1) {
  hits <- which(grepl(pattern, lines))
  hits <- hits[hits >= from]
  if (length(hits) == 0) stop("Not in the Seed's code: ", pattern)
  hits[[1]]
}

# Lines `from` (a heading) up to the line before `to`.
section <- function(lines, from, to) {
  start <- first(lines, from)
  lines[start:(first(lines, to, start + 1) - 1)]
}

code <- seed_code(code_docx)

myfile <- "seed-sources/drucker-living-nma/jama-dermatol-2024-supplement/jamadermatol-e242192-s001.xlsx"
ds <- read_xlsx(myfile, sheet = "STUDIES", skip = 1) %>% filter(!is.na(study))
da <- read_xlsx(myfile, sheet = "ARMS", skip = 1) %>% filter(!is.na(study))
do <- read_xlsx(myfile, sheet = "OUTCOMES", col_types = c("guess", "guess", "text", rep("guess", 45))) %>%
  filter(!is.na(study))
dt <- read_xlsx(myfile, sheet = "TreatmentCodes") %>% filter(!is.na(treatment))
dc <- read_xlsx(myfile, sheet = "OutcomeCodes") %>% filter(!is.na(outcome))

run <- function(lines) eval(parse(text = lines), envir = globalenv())
suppressMessages({
  run(section(code, "^## ensure variables are in lower case", "^## Prepare data for BINARY outcomes"))
  run(section(code, "^## Prepare data for BINARY outcomes", "^## Find subgroup of treatments"))
  run(code[c(first(code, "^DN <- filter\\(dn"), first(code, "^DB <- filter\\(db"))])
  run(section(code, "^fpd <- function", "^####"))
})

prepared <- function(data, analysis) {
  outc <- arrange(filter(dc, !is.na(get(analysis))), get(analysis))$outcome
  invisible(capture.output(d <- suppressMessages(fpd(data, outc, SMD = F, TIM = "s", AGE = "A"))))
  d
}

out <- list()
for (a in c("iga", "easi50", "easi75", "easi90", "sae", "wdr")) {
  out[[a]] <- transmute(prepared(DB, a), study, treatment, outcome, responders, sampleSize)
}
for (a in c("easi", "poem", "qol", "itch")) {
  out[[a]] <- transmute(prepared(DN, a), study, treatment, outcome, n, mean, std.err)
}
write_json(out, "tests/fixtures/drucker/seed-data.json", pretty = TRUE, digits = NA)
