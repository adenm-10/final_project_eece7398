# Repo layout

What every tracked folder and file is, and who writes it. "Hand-made" means written by a person; everything else
names the command that writes it. All commands run from the repo root. How to run them: [REPRODUCE.md](REPRODUCE.md).

Terms used below:

- **val / eval**: val = the 10 tuning papers (every rule and prompt was developed on them); eval = the 19 test
  papers with a PDF (run once, after everything was frozen). The split of each paper is in `papers.csv`.
- **arm**: one configuration under test in an experiment (for example "rules only" or "Opus labels the facts").
- **full / confident**: the two scoring procedures. Full scores every fact in the answer key; confident leaves
  out supply, load, source impedance and temperature. See [SCORING.md](SCORING.md).
- **L0–L4**: how much of the job the LLM does. L0 = rules only, no LLM; L1 = the LLM labels the facts the rules
  found; L2 = it also adds facts; L4 = the LLM reads the whole PDF.
- **S1–S13**: the pipeline steps, see [RULE_BLOCKS.md](RULE_BLOCKS.md).

## Top level

| Path | What it is | Written by |
|---|---|---|
| [README.md](../README.md) | Project summary, headline result, links to every doc | Hand-made |
| [requirements.txt](../requirements.txt) | Python packages for the pipeline, scorer, experiments and figures | Hand-made |
| [.gitignore](../.gitignore) | Keeps out caches, PDFs, worksheets and per-arm experiment folders (see "Not in this repo") | Hand-made |

## `partA/`: the pipeline and the scorer

| Path | What it is | Written by |
|---|---|---|
| [run.py](../partA/run.py) | Runs the pipeline on one paper, a split or all papers (`python -m partA.run`) | Hand-made |
| [score.py](../partA/score.py) | The scorer: compares outputs with the answer key (`python -m partA.score`) | Hand-made |
| [read.py](../partA/read.py) | S1 metadata and S2 text: PDF to sections, via RoCktNet and PyMuPDF | Hand-made |
| [tables.py](../partA/tables.py) | S6 table picking and S8 table cells; also the PaddleOCR run that builds `table_ocr/` | Hand-made |
| [extract.py](../partA/extract.py) | S7: finds number + unit + metric name in sentences and captions | Hand-made |
| [normalize.py](../partA/normalize.py) | S9 unit and name normalization, S10 merge | Hand-made |
| [rules.py](../partA/rules.py) | The rule-based labelling: objective, constraint or design variable | Hand-made |
| [build.py](../partA/build.py) | S12 assembles the JSON, S13 checks every value against its quote and page | Hand-made |
| [llm.py](../partA/llm.py) | One `ask()` for every LLM: Claude Code headless (`claude -p`) or Ollama; caches every reply in `cache/llm/` | Hand-made |
| [part_a.schema.json](../partA/part_a.schema.json) | JSON Schema of a design task (explained in [SCHEMA.md](SCHEMA.md)) | Hand-made |
| [metric_vocabulary.csv](../partA/metric_vocabulary.csv) | The single list of metric ids and their synonyms | Hand-made |
| [metrics.yaml](../partA/metrics.yaml) | Units and default roles for the metric ids | Hand-made |
| [glyphs.csv](../partA/glyphs.csv) | Symbols the PDFs draw as images (µ, Ω, ≤ ...) mapped back to characters | Hand-made |
| `__init__.py` | Makes `partA` a package | Hand-made |

## `datasets/part_a/`: papers and answer key

| Path | What it is | Written by |
|---|---|---|
| [papers.csv](../datasets/part_a/papers.csv) | The 30 papers: title, DOI, IEEE Xplore link, circuit type, split (val/eval), PDF status | Hand-made |
| [README.txt](../datasets/part_a/README.txt) | Short notes on the dataset and the page offset of paper 1435603 | Hand-made |
| `ground_truth/<paper_id>.json` (30 files) | The answer key: 737 scored facts (262 on val papers, 475 on eval papers), each with page, locator and quote. How it was written: [ANNOTATION_GUIDE.md](ANNOTATION_GUIDE.md) | Generated from the hand-filled worksheets by a converter that is not in this repo |
| `table_ocr/<paper_id>__<TABLE label>.json` (50 files) | PaddleOCR boxes of every table (the tables are pictures). The pipeline reads only this cache | `.venv_ocr/bin/python -m partA.tables ocr --all` |

## `experiments/`: one script per experiment family

| Path | What it is |
|---|---|
| [structure.py](../experiments/structure.py) | X1 (does structure help?) and X2 (which table reader?). No LLM |
| [llm_ladder.py](../experiments/llm_ladder.py) | How much of the job the LLM does (levels L0–L4, see Terms): X3 (what context does the labelling LLM need?), X4 (which level?), X5 (how big a model?), X6 (test papers: rules and L1), X9 (test papers: L4), and `traceable` (L4 with untraceable values removed) |
| [weak_keys.py](../experiments/weak_keys.py) | X7 (can an LLM fill the answer key's weakest fields?) |
| [llm_blocks.py](../experiments/llm_blocks.py) | X8 (the LLM takes over one pipeline stage: it reads table cells or sentences and must cite one) |
| [rule_ablation.py](../experiments/rule_ablation.py) | The rule ablation (which rules matter? one rule group off at a time). No LLM |
| [common.py](../experiments/common.py), [llm_common.py](../experiments/llm_common.py) | Shared code: run and score an arm; the LLM prompts and the 3-run summary |

Details of every experiment: [EXPERIMENTS.md](EXPERIMENTS.md).

### `experiments/out/<experiment>/`: results

Each script writes into one folder per experiment. Only the summary files are tracked:

- `summary.md` / `summary.csv` (or `compare.md` / `compare.csv` for X1 and X2): the result tables. These are
  what [RESULTS.md](RESULTS.md) quotes. They are rewritten on every run, so `git diff` shows whether a rerun
  reproduced them.
- Per-arm folders (`rules/`, `l1_opus_r1/`, `x_haiku_r2/` ...: each arm's outputs and scores, one folder per run)
  are gitignored. Rerunning the experiment from the LLM cache rebuilds them. The figures read them.

| Code and plain name | Folder | Tracked files |
|---|---|---|
| X1 (does structure help?) | `x1_structure/` | compare.md, compare.csv |
| X2 (which table reader?) | `x2_tables/` | compare.md, compare.csv |
| X3 (what context does the labelling LLM need? C2 = the fact's sentence, C4 = the whole paper) | `x3_classify/` | summary.md, summary.csv |
| X4 (how much of the job should the LLM do? L1, L2, L4) | `x4_integration/` | summary.md, summary.csv |
| X5 (how big a model? each size is a "rung": qwen, haiku, sonnet, opus) | `x5_models/` | summary.md, summary.csv |
| X6 (test papers: rules and L1) | `x6_final_eval/` | summary.md, summary.csv |
| X7 (can an LLM fill the weakest answer-key fields?) | `x7_weak_keys/` | summary.md, replies.csv (every reply field) |
| X8 (the LLM reads table cells or sentences and must cite one; arms t / x / tx = tables / sentences / both), val | `x8_blocks/` | summary.md, summary.csv |
| X8, test papers, arm x only | `x8_blocks_eval/` | summary.md, summary.csv |
| X9 (test papers: L4) | `x9_l4_eval/` | summary.md, summary.csv |
| L4 with its untraceable values removed (exploratory) | `l4_traceable/` | summary.md |
| Rule ablation (which rules matter?) | `rule_ablation/` | summary.md, summary.csv |

## `outputs/`: the pipeline's results on every paper

| Path | What it is | Written by |
|---|---|---|
| `<paper_id>.json` (29 files) | The design task of each paper with a PDF, every value with page, locator and quote ([SCHEMA.md](SCHEMA.md)) | `python -m partA.run --all` |
| `simple/<paper_id>.json` (29 files) | The same task in the handout's compact format | `python -m partA.run` (same run) |
| `report.csv` | One row per paper of the last run: counts of facts, missing fields, check problems | `python -m partA.run` |
| `score.csv`, `errors.csv` | Full procedure: scores, and one row per fact (correct, missed, wrong value ...) | `python -m partA.score --split val` |
| `score_confident.csv`, `errors_confident.csv` | The same for the confident procedure | `python -m partA.score` (same run) |

The tracked `report.csv` and score files are for the val papers.

### `outputs/figures/`

| Path | What it is | Written by |
|---|---|---|
| [figures.py](../outputs/figures/figures.py) | Makes every figure below from `experiments/out/` | Hand-made |
| [failures.py](../outputs/figures/failures.py) | Sorts every missed answer-key fact by where it was lost and why | Hand-made |
| [timing.py](../outputs/figures/timing.py) | Times each pipeline block; for the run-time numbers in [RESULTS.md](RESULTS.md) only, no figure uses it | Hand-made |
| [README.md](../outputs/figures/README.md) | Every figure and its takeaway | Hand-made |
| `data/facts_eval.csv`, `data/facts_val.csv` | Every answer-key fact with its rules label and failure cause | `python outputs/figures/failures.py --split eval` / `--split val` |
| `data/timing.csv`, `data/timing_ocr.csv` | Seconds per pipeline block; seconds per table for PaddleOCR | `python outputs/figures/timing.py`; `.venv_ocr/bin/python outputs/figures/timing.py ocr` |
| `pipeline_overview.png`, `pipeline_rules_vs_llm.png`, `pipeline_one_fact.png` | How the pipeline works | `python outputs/figures/figures.py` |
| `results_tuning_all_arms.png`, `results_llm_labels.png`, `results_llm_reads_blocks.png`, `results_test_papers.png`, `results_rule_ablation.png` | How well each arm scores | `python outputs/figures/figures.py` |
| `failures_where_lost.png`, `failures_by_cause.png`, `failures_llm_recovery.png`, `failures_recall_by_fact_type.png` | Where and why facts are missed | `python outputs/figures/figures.py` |

## `docs/`

All hand-made: [PROBLEM.md](PROBLEM.md) (problem, hypotheses, scope, terms), [PIPELINE.md](PIPELINE.md) (architecture),
[RULE_BLOCKS.md](RULE_BLOCKS.md) (each rule-based step, S1–S13), [LLM_BLOCKS.md](LLM_BLOCKS.md) (each LLM step and
its prompt), [SCHEMA.md](SCHEMA.md) (the JSON), [SCORING.md](SCORING.md), [ANNOTATION_GUIDE.md](ANNOTATION_GUIDE.md),
[EXPERIMENTS.md](EXPERIMENTS.md), [RESULTS.md](RESULTS.md), this file and [REPRODUCE.md](REPRODUCE.md).
[partA_slides.pdf](partA_slides.pdf) is the presentation, exported from the slide deck (the only PDF the
`.gitignore` lets in).

## Not in this repo

These are kept out on purpose (the `.gitignore` points here):

| What | Why, and where to get it |
|---|---|
| Paper PDFs (`datasets/part_a/pdfs/`) | Copyrighted. `papers.csv` gives each paper's IEEE Xplore link and DOI; save them as `<paper_id>.pdf` |
| Annotation worksheets (`datasets/part_a/annotations/`) | Annotated copies of the papers, so also copyrighted. `ground_truth/` holds everything they contain that the scorer uses |
| `cache/llm/`: the LLM replies | Published as `llm_cache.zip` on the repo's GitHub release (tag v1.0): 1,961 replies, the reply text only. The prompts are left out because they contain paper text |
| `cache/rocktnet/` | RoCktNet's scratch files; rebuilt on the first pipeline run |
| Per-arm experiment folders (`experiments/out/*/*/`) | Rebuilt by rerunning the experiment from the cache, with no LLM calls |
| `outputs/l1_<model>/` | Output of `python -m partA.run --classifier haiku/sonnet/opus`; rebuilt by rerunning |
| Development tests, earlier plans and earlier scorer versions | Not needed to reproduce the results |
| The converter that built `ground_truth/` from the worksheets | It reads the worksheets, which are not published |
