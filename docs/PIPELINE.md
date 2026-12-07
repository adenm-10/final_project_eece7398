# Pipeline architecture (Part A)

How one paper PDF becomes a checked design-task JSON, which library does what, and where an LLM can replace a
block. Each rule-based step is explained in [RULE_BLOCKS.md](RULE_BLOCKS.md), each LLM block in
[LLM_BLOCKS.md](LLM_BLOCKS.md), and the output format in [SCHEMA.md](SCHEMA.md).

![Five stages from a paper PDF to a checked design task](../outputs/figures/pipeline_overview.png)

## The five stages

The code numbers its steps S1–S13 (S = step). The figure groups them into five stages. The numbers name what a
step does, not the order it runs in (S8 runs before S6, and S4 runs inside the post-processing).

| Stage | Steps (plain name) | What it hands on | Library |
|---|---|---|---|
| **Read** | S1 metadata, S2 text, S4 caption scan, S5 zones | `doc` dict: metadata, sections, figures, pages | PyMuPDF (`pymupdf`), RoCktNet `circuit_meta` |
| **Find** | S3 table regions, S8 table cells, S6 "this work" picks | `doc["tables"]` with rows of cells; `picks` | PyMuPDF, PaddleOCR (offline, cached) |
| **Extract** | S7 sentence scan; table and device-size cells to candidates | `cands`: candidate facts | Python `re` |
| **Normalize** | S9 normalize, S10 merge + evidence | `specs` (merged facts) + `evidence` | PyYAML (vocabulary) |
| **Assemble & check** | S11 classify, design variables, S12 assemble + missing information, S13 validate | `labels`, then `task` + `problems` | `jsonschema` |

- **PyMuPDF** reads the text layer, page by page, block by block ([../partA/read.py](../partA/read.py)). Older IEEE
  PDFs draw µ, Ω, ≤ as tiny images; [../partA/glyphs.csv](../partA/glyphs.csv) maps 104 such images back to
  characters.
- **RoCktNet** (`circuit_meta.analyze_pdf`, cloned next to the repo) gives the section headings and kinds, the figures
  with captions and roles, and fallback metadata. Its own section text is used only when a heading cannot be found.
- **PaddleOCR** (PP-OCRv6 medium models, 300 DPI) reads every table, because the tables are images. It runs once,
  in its own venv (`.venv_ocr`), and writes `datasets/part_a/table_ocr/`; the pipeline only reads that cache
  ([../partA/tables.py](../partA/tables.py)). **Tesseract** is used only in X2 (which table reader?), in
  [../experiments/structure.py](../experiments/structure.py), where it lost to PaddleOCR.
- The **metric vocabulary** is [../partA/metric_vocabulary.csv](../partA/metric_vocabulary.csv) (84 ids, metrics and
  constraints, with 284 synonyms) plus [../partA/metrics.yaml](../partA/metrics.yaml) (allowed units per id and the
  missing-information checklists per circuit type).
- **jsonschema** checks the task against [../partA/part_a.schema.json](../partA/part_a.schema.json) in S13.

## What passes between the blocks

| Object | Made by | Holds |
|---|---|---|
| `doc` | `run.read_with_tables` (S1–S3, S8), then S6 adds `designs` | `meta` (title, DOI, year, circuit type), `abstract`, `sections` (text, kind, paragraphs), `figures`, `tables` (region, header, rows, notes), `pages` and `body_pages` (text used for the quote check) |
| `cands` | S7 `scan_text`, `table_candidates`, `device_candidates` | One dict per printed value: `kind`, `metric`, `raw`, `numbers`, `unit_raw`, `conditions_raw`, `zone`, `design`, `quote`, `locator`, `source` (text or table) |
| `specs`, `evidence` | S9 + S10 (`normalize`, `merge`) | One spec per distinct fact: SI `value`, `unit`, `status`, `evidence_ids`; evidence items with `page`, `locator`, verbatim `quote` |
| `labels` | S11 `classify` | One `{role, origin, variant}` per spec |
| `task`, `problems` | S12 `assemble`, S13 `validate` | The design-task JSON, and a list of problem strings (S13 never edits the task) |

## One shared post-processing for every approach

`run.postprocess(doc, cands, vocab, classify)` ([../partA/run.py](../partA/run.py)) is the same for every arm (one
configuration under test): S9 normalize → S10 merge + evidence → classify (S11) → design variables → S12 assemble +
missing information → S13 validate. Rules, LLM labels, LLM-found facts and the LLM's own PDF reading all enter as
candidates and/or a `classify` function with the same signature. So arms differ only in the block they replace,
and every arm meets the same evidence check: S13 flags any value whose quote is not on the cited page (or in the
cited table) or whose quote does not contain the printed value. The scorer counts those values as **invented**
([SCORING.md](SCORING.md)); a usable arm has 0.

## Where an LLM can replace a block

L0–L4 are levels of how much the LLM does; X8 is the experiment where the LLM replaces one block. Prompts and
details: [LLM_BLOCKS.md](LLM_BLOCKS.md). Which stage each arm hands over:
[../outputs/figures/pipeline_rules_vs_llm.png](../outputs/figures/pipeline_rules_vs_llm.png).

| Arm | What the LLM does | Block it replaces |
|---|---|---|
| L0 | Nothing: the rules pipeline | — |
| L1 | Labels the facts the rules found (role, origin, design) | S11 classify |
| L2 | L1, and adds facts the rules missed, each with a verbatim quote | S11, and adds to the candidates |
| L4 | Reads the whole PDF itself and lists every fact with a quote | Everything before the post-processing that finds facts (S7, the table and device-size rules), and S11; `doc` (S1–S3, S8, S6 design labels) is still built, so S13 can check the LLM's quotes |
| X8 t / x / tx | Reads the table cells (t), the numbered sentences (x) or both (tx), and must cite a cell or sentence; the code builds the quote from the citation | t: S6 picks + table and device-size rules; x: S7 sentence scan |

Normalizing units and metric names stays code in every arm. L1 code: `experiments/llm_common.py`; L4:
`llm_common.pdf_task`; X8: [../experiments/llm_blocks.py](../experiments/llm_blocks.py). LLMs are called through
[../partA/llm.py](../partA/llm.py) (Claude Code headless, or Qwen3-4B through Ollama), and every reply is cached.

## One fact's path: IIP3 in paper 1015682

![One fact's journey](../outputs/figures/pipeline_one_fact.png)

Paper 1015682 (a 7-GHz CMOS LNA, a test paper) prints IIP3 in TABLE I ("Summary of measured results") on page 4. Values from
`outputs/1015682.json` and `datasets/part_a/ground_truth/1015682.json`:

1. **S3** finds the region under the caption "TABLE I"; **S8** turns PaddleOCR's boxes into a row labelled
   `IIP3[dBm]` with the cell `+8.4`. **S6** keeps the table: its caption says it is a performance summary.
2. Cells to candidates: the bracket `[dBm]` is the unit, `IIP3` matches the vocabulary id `iip3`, the quote is
   `IIP3[dBm] | +8.4`. **S7** also finds two sentences in Sec. III on page 3: "+8.4 dBm" and "+ 5.7 dBm"
   (the second is an expected value for another case).
3. **S9**: value 8.4, unit dBm (kept as printed). **S10** merges the three: the table value wins
   (tables rank above text), the 5.7 dBm value disagrees and is dropped into the evidence, so the fact gets
   `status: "ambiguous"` with evidence `e11` (TABLE I), `e12`, `e13` (Sec. III).
4. **S11**: kind `metric` → objective; no origin word before the value, and the result captions say
   "measured", so `origin: "measured"`. **S12** writes it to `objectives[]`; **S13** finds every part of the
   table quote in TABLE I's OCR text, and `+8.4` in the quote.
5. The answer key has IIP3 = 8.4 dBm (`raw` "+8.4 dBm"), so the scorer counts a match: value, unit and
   `metric_id` agree. Its `status` is "stated"; `status` is not scored.

## Entry points

`val` = the 10 tuning papers every rule was developed on; `eval` = the 19 test papers with a PDF.

| Call | What it does |
|---|---|
| `python -m partA.run --split val` (or `--split eval`, `--paper <id>`, `--all`) | Rules pipeline → `outputs/<paper_id>.json`, `outputs/simple/`, `outputs/report.csv` |
| `python -m partA.run --split val --classifier opus` | L1 (also `haiku`, `sonnet`) → `outputs/l1_<model>/` |
| `run.pipeline(row, vocab)` | One paper, rules; returns `doc`, `picks`, `cands`, `specs`, `labels`, `task`, `problems` |
| `run.postprocess(doc, cands, vocab, classify)` | The shared S9–S13 for any candidates and any `classify` |
| `python -m partA.score --split val` | Scores the outputs ([SCORING.md](SCORING.md)) |

The rules pipeline takes about 2.5 s per paper with no LLM ([RESULTS.md](RESULTS.md), finding 4), once the
RoCktNet and OCR caches exist.
