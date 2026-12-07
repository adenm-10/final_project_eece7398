# Results and what they mean (Part A)

Numbers come from `experiments/out/*/summary.md`; figures from `outputs/figures/` (each named in brackets).

How to read them:

- A **fact** is one value from the paper with its unit and what it measures. The answer key holds 737 of them
  (262 on the tuning papers, 475 on the test papers).
- **Precision** = share of the facts we output that match the answer key; **recall** = share of the answer-key
  facts we found; **F1** = their harmonic mean, 0 to 1, higher is better.
- **Invented values** = output values whose quote is not on the cited page or does not contain the number.
- **Tuning papers** (`val` in the code) = the 10 papers every rule and prompt was developed on; **test papers**
  (`eval`) = the 19 papers with a PDF, run once after everything was frozen.
- An **arm** is one setup under test. **L0** = the rules pipeline, no LLM; **L1** = the LLM labels the facts the
  rules found; **L2** = it also adds facts; **L4** = the LLM reads the whole PDF with no structure. **X8** = the
  LLM replaces one step: it reads the table cells (X8 t) or the numbered sentences (X8 x) and must cite one.
- **X1–X9** are the experiments: X1 does structure help, X2 which table reader, X3 what context the labelling
  LLM needs, X4 how much of the job the LLM should do, X5 how big a model, X6 the test papers (rules and L1),
  X7 the answer key's weakest fields, X8 the LLM as one step, X9 the test papers (L4). Their design:
  [EXPERIMENTS.md](EXPERIMENTS.md).
- LLM arms are the mean of 3 runs. "Sign test" is a two-sided sign test over papers (ties dropped): it asks
  whether an arm beats the rules on more papers than chance would give. The scripts write the win / loss / tie
  counts; the p-values here were computed by hand from those counts.

Other terms: [PROBLEM.md](PROBLEM.md); scoring: [SCORING.md](SCORING.md).

## The claim in one sentence

Structure does most of the work and is what keeps every value traceable, but its hand-written parts overfit
the papers they were written on; an LLM generalizes better than those rules, and it meets the evidence
requirement only when it does one local job inside the structure (labelling facts, reading sentences and citing
one), not when it is handed the whole paper.

## Hypothesis, and what we found

**Hypothesis.** Structure plus an LLM beats either alone: structure makes values findable and checkable; the
LLM supplies judgment.

| Part of the hypothesis | Verdict | Evidence |
|---|---|---|
| Structure does most of the work | **Supported** | F1 0.31 on plain text → 0.69 with page order, sections and OCR'd tables (X1) |
| Structure keeps values checkable | **Supported** | Every arm inside the structure invents 0 values, except L2 (the LLM adds facts with its own quotes): 1 value in 2 of its 3 runs (X4). The LLM reading the PDF alone (L4) has 129 (tuning) and 174 (test) values per run that fail the evidence check, about 2 in 3 of its values |
| The structure generalizes | **Partly** | Reading generalizes (285 of the 309 missed test values are in sentences or tables the pipeline reads; 17 are only inside figures, 7 in cells the OCR left empty or similar). Hand-written extraction rules do not: F1 0.69 → 0.39; the ablation shows the table rules lose most of their value (see 2) |
| An LLM on a narrow job helps | **Supported on new papers** | Labelling (L1): precision +0.11 on test papers, better F1 than the rules on 14 of 19 (p = 0.01). Reading sentences (X8): recall 0.30 → 0.43, F1 0.39 → 0.45, 0 invented, better on 14 of 19 with Opus (p = 0.06) and 16 of 19 with Haiku (p = 0.004). On the tuning papers both gain at most 0.03 |
| An LLM given the whole paper helps | **Generalizes, but not traceable** | L4 has the best raw test F1 (0.49) and the smallest drop from tuning (0.64 → 0.49), but counting only values that pass the evidence check its F1 is 0.22 |

## The five findings, with why

### 1. Structure gets you most of the way (X1, X2; `results_tuning_all_arms`)
Plain PDF text loses glyphs (a lost "µ" makes a value wrong by 10⁶), mixes columns and flattens tables. Fixing
page order and glyphs, splitting sections, and reading tables as cells takes F1 from 0.31 to 0.69 with no LLM.
The largest single step is tables (+0.28): most design-task values live in a performance table. The tables
are images, and PaddleOCR reads them better than Tesseract (F1 0.69 vs 0.51, X2).

### 2. Hand-written rules overfit, and the ablation shows which (rule ablation; `results_rule_ablation`, `failures_where_lost`, `failures_by_cause`, `failures_recall_by_fact_type`)
F1 drops from 0.69 to 0.39 on the test papers. The drop is not in reading: 285 of the 309 missed test values
are in sentences (96) or table cells (189) the pipeline reads; only 17 are printed inside a figure, and 7 are in
cells the OCR left empty, formula cells or places with no locator. It is in the
extraction rules. Switching off one rule group at a time
(`experiments/rule_ablation.py`) shows where:

| Rule group | F1 lost, tuning (0–1 scale) | F1 lost, test |
|---|---|---|
| Values read from performance tables | 0.169 | 0.073 |
| "This work" column or row picked in comparison tables | 0.101 | 0.042 |
| Transistor sizes read from device tables | 0.064 | 0.011 |
| Number + unit + metric name found in sentences | 0.054 | **0.144** |
| Glyph map (µ, Ω, ≤ drawn as images) | 0.023 | 0.041 |
| Table unit spellings repaired | 0.019 | 0.000 |
| Six other groups (header/footer, references cut, list pairing, intro filter, circuit-type names, device sizes in sentences) | < 0.01 each | < 0.01 each |

The three most valuable groups on the tuning papers are the layout-specific table rules, and they keep only
a sixth to a half of their value on new papers. The generic rules go the other way: the sentence scan is the
most valuable group on the test papers, and the glyph map doubles. The same pattern by fact type:

| Fact type | Recall, tuning → test | Why |
|---|---|---|
| Constraints (supply, load, process) | 0.69 → 0.70 | Short, standard patterns ("VDD = 1.8 V") |
| Objectives | 0.77 → 0.36 | Comparison tables in new layouts; "this work" column not recognised |
| Design variables | 0.39 → 0.04 | Device-size tables and W/L sentences each written their own way |

Why this is hard to avoid: every rule is written to fix a failure seen on a tuning paper, so the tuning set is
the rules' training set. Paper formats are a long tail, and a rule matches a layout exactly or not at all.
Five test papers hold 181 of the 309 misses: each brought a layout no rule had seen.

### 3. An LLM helps when the job is local, and the gain shows on new papers (X3–X6, X8; `results_llm_labels`, `results_llm_reads_blocks`, `results_test_papers`, `failures_llm_recovery`)

| Test papers (19) | F1 (0–1, higher is better) | Precision | Recall | Invented | Better than rules on | Cost / paper |
|---|---|---|---|---|---|---|
| Rules (L0) | 0.389 | 0.571 | 0.295 | 0 | — | free |
| L1 Opus: labels the rules' facts | 0.403 | 0.680 | 0.286 | 0 | 14 of 19, 3 worse (p = 0.01) | $0.06 |
| L1 Haiku | 0.401 | 0.655 | 0.288 | 0 | 13 of 19, 2 worse (p = 0.007) | $0.002 |
| X8 Opus: reads sentences, cites one | 0.446 | 0.458 | 0.434 | 0 | 14 of 19, 5 worse (p = 0.06) | $0.18 |
| X8 Haiku | 0.435 | 0.460 | 0.413 | 0 | 16 of 19, 3 worse (p = 0.004) | $0.008 |

- **As a filter** (L1): precision up, recall capped by what the rules found. The precision gain grew from
  +0.04 on the tuning papers to +0.11 on the test papers, because deciding whether a value is the proposed
  circuit's objective is judgment, not layout. Haiku does this as well as Opus at about 1/36 of the cost ($0.002 vs $0.069 per paper, X5).
- **As a finder** (X8): the LLM reads each section's numbered sentences and must cite one; the code builds the
  quote from the cited sentence, so nothing can be invented. On the tuning papers it gained only +0.03 F1,
  because the rules had been fitted there. On the test papers recall rises from 0.30 to 0.43 and F1 from 0.39 to
  0.45. Precision falls (0.57 → 0.46): it also returns values the answer key does not count.
- **Reading tables** (X8 t) did not help on the tuning papers (F1 0.658 with Opus and 0.669 with Haiku, vs the rules' 0.687). The LLM read the cells correctly; some
  of its table values were lost in our own code, whose unit parser rejects spellings the LLM copied from
  the paper (`V/μS`, `µV/sqrt Hz`). Once an LLM is in the loop, the code that receives its answers becomes the
  weak point.

### 4. An LLM handed the whole paper generalizes, but its values cannot be traced (X4, X9; `results_test_papers`)

| | Rules, tuning | L4 Sonnet, tuning | Rules, test | L4 Sonnet, test |
|---|---|---|---|---|
| F1 (0–1, higher is better) / precision / recall | 0.69 / 0.75 / 0.63 | 0.64 / 0.77 / 0.55 | 0.39 / 0.57 / 0.30 | 0.49 / 0.67 / 0.39 |
| Values out per run / failing the evidence check | — / 0 | 188 / 129 | — / 0 | 274 / 174 |
| F1 counting only values that pass the check | 0.69 | 0.26 | 0.39 | 0.22 |
| Better than rules on | | 3 of 10 papers | | 14 of 19 papers (p = 0.06) |
| Cost, time per paper | free, ~2.5 s | $0.33, 27 s | free, ~2.5 s | $0.31, 21 s |

L4 needs no layout rules, so it holds up on new papers better than the rules do: its F1 drop (0.15) is half the
rules' (0.30). But one reply must list about 26 facts from about 100k tokens. The model summarises instead of
listing (PSRR at three frequencies becomes one value), and over a long document it paraphrases quotes, changes
characters (μ for µ) or joins table cells, so about 2 in 3 of its values fail the check that the quote is on the
cited page and the number is in the quote. A score that counts those values rewards output we cannot verify.
The traceable-only F1 is an exploratory rescoring (`llm_ladder.py traceable`), not a pre-registered test.
L4 also had failed calls (no usable reply after the retry): 1 over its 3 runs on the tuning papers and 3 on the
test papers. A failed call counts that paper as empty output for that run.

### 5. Model size and context matter little for local jobs (X3, X5, X7)
For labelling on the tuning papers, Haiku, Sonnet and Opus land within 0.015 F1 of each other (0.694–0.707, X5);
the local Qwen3-4B adds almost nothing over the rules (0.691 vs 0.687, X3).

The labeller's context matters little too. X4–X6 give it C4 (the fact's sentence plus the whole paper), chosen
from an early one-paper check. The full X3 run does not favour C4 over C2 (the fact's sentence only): Sonnet
scores 0.710 with C2 and 0.694 with C4, Haiku 0.700 and 0.701 (`x3_classify`). The later experiments were not
rerun with C2; the gap is the size of the run-to-run and model-to-model spread, so no conclusion changes.

X7 asked Haiku and Opus for the condition fields the answer key is least sure of (supply, load, source impedance,
temperature, corner): every value they gave was grounded in the text, and none contradicted the key. The
"confident" score drops these fields; every result above holds under both scores.

## Answer to the research question

*Does giving structure to the paper help an LLM extract design information?* Yes. Inside the structure, every
LLM value is traceable, and the local jobs (labelling, sentence reading) gain more on new papers than on the
papers we tuned on. Without structure, the LLM generalizes too, but it misses details and about 2 in 3 of its
values cannot be traced. Structure built from hand-written extraction rules does not generalize past the papers
it was built on. The design we can defend is **code for reading and checking, the LLM for local judgment inside
each block**. The rules' layout-specific table and device-size extraction is the part to hand to the LLM next.

## Pre-registered rules for the test runs, and the outcomes

Both rules were written in this file before either result existed.

**X8 on the test papers** (`x8_blocks_eval`, the sentence reader with Opus). Rule: recall above the rules' 0.295
with 0 invented values, and F1 above the rules' 0.389 on more test papers than it is below. **Passed:** recall
0.434, 0 invented, F1 higher on 14 papers and lower on 5.

**L4 on the test papers** (`x9_l4_eval`, Sonnet, 3 runs, prompt unchanged from X4). Rule: its F1 drop from tuning
to test papers is smaller than the rules' drop of 0.298, with untraceable values reported either way.
**Passed, with the stated caveat:** the drop is 0.148 (0.639 → 0.491), and 174 values per run fail the evidence
check, so the result reads "generalizes, but cannot meet the evidence requirement".

## Limits

- 10 tuning papers: F1 differences of about 0.02 are close to noise; we report paper-by-paper wins and losses
  with a sign test instead of claiming small gains.
- One annotator wrote the answer key; the "confident" score drops the fields we trust least, and every result
  above holds under both scores.
- Prompts were also written while looking at the tuning papers, so the LLM arms are not free of overfitting,
  only less exposed (a few paragraphs vs hundreds of rules).
- The ablation switches off one group at a time; groups that back each other up (two rules finding the same
  value) look less important than they are.
- One model family (Claude, through Claude Code) plus one small local model (Qwen3-4B, X3); values read off
  plots are out of scope.
