# Reference Extraction sign-off, 2026-12-11 (#98)

Dhruvik answered the 14 calls below in the project chat on 2026-12-11: "do recommended for rest", and for call 13 "do as dose not reported". Call 1 was asked about first: both trials give a spread with the IGA score (ATI-1777 an SE of the mean change, NTR6679 interquartile ranges), but a score can't give the share clear or almost clear, so the recommended label stands. Each answer is a `by: Dhruvik` line in `<pilot>/extraction-verdicts.jsonl`; the other 78 differences were settled by an agent (`by: agent`), and a fixed random sample of 20 of those was sent to Dhruvik to spot-check (`sign-off-extraction --check`); he found nothing wrong ("looks fine to me", 2026-12-11).

### Trial-specific calls

1. **IGA given only as a mean or median score** (ATI-1777; NTR6679, potent vs mild steroids in children). Record it as "IGA reported but not usable" **(recommended)**, or as "IGA not reported"?
2. **Arm sizes not printed with the result.**
   - Japanese tapinarof trial: "216 randomised 2:1" with percentages only. Enter counts out of 144 vs 72 **(recommended)**, or treat as not usable?
   - SNG100 hydrocortisone trial, withdrawals: the arm sizes would be guesses that don't add up to the 60 randomised. Not usable **(recommended)**, or enter the guesses?
3. **Crisaborole children's trial with three arms** (crisaborole, its vehicle, and Aquaphor emollient in identical packs). Pool Aquaphor with vehicle as the placebo arm **(recommended)**, or use vehicle only?
4. **Ruxolitinib cream in face/neck eczema.** Use head-and-neck EASI-75, the trial's primary outcome **(recommended)**, or whole-body EASI-75, whose numbers don't add up?
5. **Children's DLQI** (dupilumab preschool trial; baricitinib paediatric trial). Count it as the DLQI outcome **(recommended)**, or as not usable?
6. **Rocatinlimab phase 3 (ROCKET trials)** gives an extra dose at week 2. Make new nodes "150 mg and 300 mg q4w with a week-2 dose" **(recommended)**, or put the 150 mg arm in the existing "150 mg q4w" node from phase 2b?
7. **Serious adverse events counted only over 24 weeks, or over treatment plus follow-up** (ROCKET trials, amlitelimab STREAM-AD, JNJ-67484703, GSK1070806, SAR444656). Enter them, with the period noted **(recommended)**, or leave those trials with no safety data? Strict reading of the 8–16 week window would leave them out.

### Rules both agents followed that the procedure doesn't spell out

8. **Visit after treatment ended.** AMTX-100 (4 weeks of treatment): both used Day 42, two weeks after stopping, because it is closer to 12 weeks than Day 28. OK?
9. **3-point itch responders** used when no 4-point responder rate is given (AMTX-100; benvitimod). OK?
10. **Registry spread with no label.** Read as an SE for least-squares means and as an SD otherwise, judged by which gives a plausible SD. OK?
11. **Two separately randomised cohorts** (with and without topical steroids) combined into one comparison (lebrikizumab phase 3; ROCKET-ASTRO). OK?
12. **The same dose without its loading dose** becomes its own node (lebrikizumab 250 mg q2w; amlitelimab 250 mg q4w). OK?
13. **Dupilumab at an unreported dose** becomes its own "dose not reported" node rather than assuming the label dose. OK?
14. **Rescue steroids allowed in every arm of a topical trial** are ignored, as background treatment is for systemic trials. OK?

### Trials not extracted (please confirm)

- **Seed trials** (31 systemic, 18 topical): already in the evidence, so the Seed covers them.
- **9 systemic trials reported only in joint articles** with other trials: each study here is one record.
- **7 trials with no readable text** (3 systemic, 4 topical): no posted results, no open full text, and no abstract the daily run can read.

Left for the tuning run: 54 systemic studies (9 held out) and 23 topical studies (4 held out).
