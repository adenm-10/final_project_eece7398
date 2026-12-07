# Experiment design (Part A)

What each experiment asks, what its arms do, and how it is compared. Results and their meaning are in
[RESULTS.md](RESULTS.md); the LLM prompts in [LLM_BLOCKS.md](LLM_BLOCKS.md); the rule steps (S1–S13) in
[RULE_BLOCKS.md](RULE_BLOCKS.md); commands and run times in [REPRODUCE.md](REPRODUCE.md).

## Terms

- A **fact** is one value from the paper with its unit and what it measures. The answer key holds 737 scored
  facts: 262 on the tuning papers and 475 on the test papers.
- **Precision** = share of the facts we output that match the answer key; **recall** = share of the answer-key
  facts we found; **F1** = their harmonic mean, 0 to 1, higher is better. A value matches at 6 significant
  digits after SI conversion, no tolerance ([SCORING.md](SCORING.md)).
- **Tuning papers** (`val` in the code) = the 10 papers every rule and prompt was developed on. **Test papers**
  (`eval`) = the 19 papers with a PDF (one of the 20 has none), run only after everything was frozen.
- An **arm** is one configuration under test. A **rung** is one model size: qwen (Qwen3-4B, local), haiku,
  sonnet, opus (Claude, through Claude Code).
- **L0–L4** = how much of the job the LLM does: L0 the rules pipeline, no LLM; L1 the LLM labels the facts the
  rules found; L2 it also adds facts the rules missed; L4 it reads the whole PDF with no structure (no L3 was
  run). **C2 / C4** = the context the L1 LLM gets: the fact's own sentence, or that plus the whole paper.
- **X8 t / x / tx** = the LLM replaces one block and reads the table cells (t), the numbered sentences (x), or
  both (tx), and must cite the cell or sentence it used.
- **Full / confident** = the two scoring procedures. Confident drops supply voltage, load, source impedance and
  temperature, the fields one annotator could not settle reliably ([SCORING.md](SCORING.md)).

## The staged design

1. **Structure, no LLM** (X1, X2): what does each source of structure add?
2. **The LLM in one step** (X3): the LLM takes over S11 (label each value). How much context does it need?
3. **More of the job to the LLM** (X4): L1, L2, L4, one level at a time.
4. **Model size** (X5), then the **test run** (X6).
5. **Added after X6**: X7 (the answer key's weakest fields), X8 (the LLM replaces a reading block), X8 eval and
   X9 (the test papers for X8's sentence reader and for L4), the "traceable" rescoring and the rule ablation.

Each stage fixed its choice before the next started: the context C4 (picked from an early one-paper check;
see the X3 note), X4 the level (L1), X5 the
models for the test run (Opus, the best; Haiku, the cheapest good one). Every experiment except X6, X8 eval, X9,
the traceable rescoring and the ablation uses only the tuning papers. Rules and prompts were then frozen, and the test papers were run
once: X6 for the rules and L1. X8 was designed after seeing where X6 lost facts, so its test run (X8 eval) and
X9 (L4 on the test papers) each had a pass/fail rule written in [RESULTS.md](RESULTS.md) before the result
existed. Both rules passed. The rule ablation and the traceable rescoring are post-hoc analyses: nothing in them
was tuned.

## Measures and comparison

Every arm's output goes through the same postprocess (S9 normalize, S10 merge + evidence, S12 assemble, S13
validate) and the same scorer, under both procedures. The summaries report:

| Measure | Meaning |
|---|---|
| precision, recall, F1 | As defined above, pooled over all facts of all papers in the set |
| role_agreement | Of the matched facts, the share filed in the same role (objective / constraint / design variable) as the answer key |
| invented | Values per run whose quote is not on the cited page or does not contain the number (S13). Must be 0 |
| precision/recall/f1_confident | The same under the confident procedure |
| quotes not found, values not in our text | Two parts of the evidence check: a quote on no page; a printed number found nowhere in our text or table OCR (a weaker check, mainly for L4) |
| failed calls | Calls with no valid reply after one retry; that paper is scored as empty for that run |
| cost $/paper | The list-price estimate Claude Code reports for each call, not what was paid; Qwen is free |
| s/call | Seconds per LLM call (one call per paper for L1, L2, L4; one per table or text unit for X8) |

**Comparison.** Each arm is compared with the rules (L0) paper by paper: a win is a paper where the arm's F1
(mean over runs) is above the rules', a loss below. The summaries count wins, losses and ties; RESULTS.md gives
a two-sided sign test over the papers, ties dropped. With 10 tuning papers, F1 differences of about 0.02 are
close to noise, so small gains are not claimed.

**Why LLM arms run 3 times.** Claude models take no temperature setting, so the same prompt can give different
answers. Each arm is sent 3 times (the run number is part of the cache key, and Qwen's seed); each run is
scored on its own, and the summaries give the mean and the range. The rules pipeline is deterministic and runs
once.

All results are in `experiments/out/<folder>/summary.md` (X1, X2: `compare.md`). Below, "file" names that
folder.

## X1: does structure help?

- **Question.** How much does each source of structure add, with no LLM?
- **Arms.** `plain`: PyMuPDF text, one "section" per page. `pages`: our page text with symbols drawn as images
  (µ, °, ±) put back. `sections`: S2 sections (abstract, numbered sections with their kinds), no tables.
  `sections_tables`: S2 sections plus table OCR (S8) and the table rules = the full pipeline.
- **Papers, runs.** Tuning, 1 run. **Script.** `python experiments/structure.py`. **File.** `x1_structure`.
- **Result.** F1 0.306 (plain) → 0.389 (pages) → 0.404 (sections) → 0.687 (sections + tables); plain text also
  gives 55 invented values, the others 0.

## X2: which table reader?

- **Question.** Which OCR reads the table images best, end to end?
- **Arms.** `none` (X1's sections arm), `tesseract` (Tesseract 5), `paddle` (PaddleOCR = the pipeline). All read
  the same table regions (S3) at the same resolution; S8 turns either reader's boxes into cells the same way.
- **Papers, runs.** Tuning, 1 run. **Script.** `python experiments/structure.py`. **File.** `x2_tables`.
- **Result.** F1 0.404 / 0.511 / 0.687; recall of facts the answer key cites from a table 0.227 / 0.433 / 0.780.

## X3: what context does the labelling LLM need?

- **Question.** Can an LLM do S11 (label each value: role, origin, design variant) better than the rules, and
  does it need the whole paper?
- **Arms.** Rules vs L1 at C2 (Qwen, Haiku, Sonnet) and C4 (Haiku, Sonnet). Qwen3-4B has an 8k-token context,
  so it runs C2 only. The LLM only labels facts the rules found; it cannot add a value.
- **Papers, runs.** Tuning, 3 runs. **Script.** `python experiments/llm_ladder.py x3`. **File.** `x3_classify`.
- **Result.** Every LLM arm is at or above the rules' F1 0.687: C2 Qwen 0.691, C2 Haiku 0.700, C2 Sonnet 0.710,
  C4 Haiku 0.701, C4 Sonnet 0.694, all with 0 invented.
- **Note.** C4 was picked from an early one-paper check, before this full run. Here C2 and C4 tie for Haiku and
  C2 is higher for Sonnet; the choice was not revisited, and all later L1 arms use C4 (RESULTS.md, finding 5).

## X4: how much of the job should the LLM do?

- **Question.** Does widening the LLM's role help, and is the structured pipeline needed at all?
- **Arms** (all Sonnet; all outputs go through the same S9, S10, S13):

| Arm | The LLM does | The rules do |
|---|---|---|
| L0 | nothing | everything |
| L1 | labels the facts the rules found (C4) | reading, finding values, quotes |
| L2 | L1, and adds facts the rules missed, each with its own quote | reading, finding values |
| L4 | reads the PDF itself and lists every fact and design variable with a quote | only normalize, merge, the design-variable step and the checks |

- **Papers, runs.** Tuning, 3 runs. **Script.** `python experiments/llm_ladder.py x4`. **File.**
  `x4_integration`.
- **Result.** L1 F1 0.694 (6 wins, 1 loss, 0 invented); L2 0.692 (6 / 4) with 0.667 invented values per run;
  L4 0.639 (3 / 7) with 128.667 invented values per run. L1 is the only level with F1 up and 0 invented.

## X5: how big a model?

- **Question.** At L1 with C4, does a larger model label better, and at what cost?
- **Arms.** Rules; L1 with Haiku, Sonnet, Opus.
- **Papers, runs.** Tuning, 3 runs. **Script.** `python experiments/llm_ladder.py x5`. **File.** `x5_models`.
- **Result.** F1 Haiku 0.701, Sonnet 0.694, Opus 0.707 (rules 0.687), at $0.0019, $0.0311 and $0.0689 per paper:
  Haiku costs about 1/36 of Opus ($0.002 vs $0.069 per paper). Opus and Haiku go to the test run.

## X6: test papers, rules and L1

- **Question.** Do the frozen rules and the best L1 setups hold up on new papers?
- **Arms.** Rules; L1 (C4) with Opus and with Haiku. Nothing changed after X5.
- **Papers, runs.** Test, 3 runs, once. **Script.** `python experiments/llm_ladder.py x6`. **File.**
  `x6_final_eval`.
- **Result.** Rules F1 0.389 (precision 0.571, recall 0.295); L1 Opus 0.403 (precision 0.680, 14 wins, 3 losses);
  L1 Haiku 0.401 (13 / 2). Rules fall from 0.687 on the tuning papers.

## X7: can an LLM fill the answer key's weakest fields?

- **Question.** The confident score drops supply, load, source impedance and temperature, and corner, analysis
  type, function and topology are not scored. Can a plain LLM call fill them with a quoted value?
- **Arms.** Haiku and Opus, given the C4 context, return 9 fields, each a value and a word-for-word quote or
  "not stated". Not part of the pipeline; not scored.
- **Measures.** Filled; grounded (the quote, or every number of the value, is in the PDF text or ours); stable
  (all 3 runs agree); against the answer key within 2%. Checked automatically only; no person checked the values.
- **Papers, runs.** Tuning, 3 runs. **Script.** `python experiments/weak_keys.py`. **File.** `x7_weak_keys`.
- **Result.** Every filled value is grounded (supply: 27 of 27 for both models) and none differs from the
  answer key (0 "differs" in every field); corner is never filled (0 of 30).

## X8: the LLM replaces one block (tuning papers)

- **Question.** X6 lost most test facts in table picking, the device-size rules and the sentence scan. Can the
  LLM do one of those blocks if it must cite the cell or sentence each value comes from?
- **Arms** (Haiku and Opus). The table reader gets one table's cells, each addressed `r<row>c<col>`; the
  sentence reader gets one section's sentences, numbered. The code builds the quote from the cited cell or
  sentence and keeps a value only if its numbers are there, so nothing can be invented.

| Arm | Tables | Sentences |
|---|---|---|
| t | LLM (replaces S6, pick this work's columns, and the table and device-size rules) | rules (S7) |
| x | rules | LLM (replaces S7, find values in sentences) |
| tx | LLM | LLM |
| u | rules + LLM, merged by S10 | rules + LLM |
| txl | as tx, then L1 Opus relabels every fact | |

- **Papers, runs.** Tuning, 3 runs. **Script.** `python experiments/llm_blocks.py`. **File.** `x8_blocks`.
- **Result.** Only the sentence reader beats the rules: x Opus F1 0.715 (7 wins, 3 losses), x Haiku 0.697
  (6 / 4). The table reader is below the rules (t Opus 0.658, t Haiku 0.669; 1 / 6 each); keeping both
  (u) drops precision to 0.536 (Opus). All arms 0 invented.
- **Note.** "LLM facts dropped" is counted over both readers' calls, so it is the same for every arm of one
  model.

## X8 eval: the sentence reader on the test papers

- **Rule written before the run** (RESULTS.md): recall above the rules' 0.295 with 0 invented, and F1 above the
  rules on more test papers than below.
- **Arms.** Rules; arm x with Opus and with Haiku. **Papers, runs.** Test, 3 runs, once.
- **Script.** `python experiments/llm_blocks.py --split eval --arms x`. **File.** `x8_blocks_eval`.
- **Result.** Passed. x Opus F1 0.446, recall 0.434, 0 invented, 14 wins and 5 losses; x Haiku F1 0.435
  (16 / 3). Rules: F1 0.389, recall 0.295.

## X9: test papers, L4

- **Rule written before the run** (RESULTS.md): L4's F1 drop from tuning to test papers is smaller than the
  rules' drop, with untraceable values reported either way. Prompt unchanged from X4.
- **Arms.** Rules; L4 Sonnet. **Papers, runs.** Test, 3 runs, once. **Script.**
  `python experiments/llm_ladder.py x9`. **File.** `x9_l4_eval`.
- **Result.** Passed with the caveat: L4 F1 0.491 (14 wins, 5 losses; 0.639 on tuning), but 173.667 values per
  run fail the evidence check, and 3 calls gave no valid reply.

## Traceable rescoring of L4 (exploratory)

- **Question.** What is L4 worth if the evidence requirement is enforced?
- **Method.** The saved X4 and X9 L4 outputs, rescored with every value that fails the evidence check removed.
  Sends nothing. Not pre-registered.
- **Script.** `python experiments/llm_ladder.py traceable`. **File.** `l4_traceable`.
- **Result.** F1 0.639 → 0.263 on the tuning papers and 0.491 → 0.222 on the test papers (188 and 274 values
  out per run, 129 and 174 failing the check).

## Rule ablation

- **Question.** Which hand-written rule groups carry the score, and do they carry it on new papers?
- **Arms.** The rules pipeline 13 times: once complete, then with one of 12 rule groups switched off (for
  example performance-table values, the "this work" column pick, device-size tables, the sentence scan, the
  glyph map). No LLM; full procedure only.
- **Papers, runs.** Tuning and test, 1 run. **Script.** `python experiments/rule_ablation.py`. **File.**
  `rule_ablation`.
- **Result.** Performance-table values cost the most on the tuning papers (F1 −0.169, but −0.073 on test); the
  sentence scan costs the most on the test papers (−0.144, vs −0.054 on tuning). Groups that back each other up
  look less important than they are.

## Figures

In `outputs/figures/`: `results_tuning_all_arms` (every arm, tuning papers), `results_llm_labels` (L1),
`results_llm_reads_blocks` (X8), `results_test_papers` (X6, X8 eval, X9), `results_rule_ablation`, and
`failures_llm_recovery` (which missed test facts L1, X8 and L4 recover). Takeaways:
[../outputs/figures/README.md](../outputs/figures/README.md).
