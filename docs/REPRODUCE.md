# How to reproduce

How to run the pipeline on the papers, and how to recreate every experiment result and figure. All commands run
from the repo root. What each file is: [REPO_LAYOUT.md](REPO_LAYOUT.md).

Terms used below:

- **val / eval**: val = the 10 tuning papers; eval = the 19 test papers with a PDF. The split is in `papers.csv`.
- **arm**: one configuration under test in an experiment.
- **L0–L4**: how much of the job the LLM does. L0 = rules only, no LLM; L1 = the LLM labels the facts the rules
  found; L2 = it also adds facts; L4 = the LLM reads the whole PDF.
- **rung**: model size: qwen (Qwen3-4B, local), haiku, sonnet, opus.
- **full / confident**: the two scoring procedures; the scorer always runs both ([SCORING.md](SCORING.md)).

## 1. Setup

1. Python 3.12, then `pip install -r requirements.txt`.
2. Clone RoCktNet next to this repo: `git clone https://github.com/xz-group/RoCktNet ../RoCktNet` (tested at commit
   `5877735`). The pipeline imports its `code/MetaDataExtraction/circuit_meta.py` for S1 metadata
   ([read.py](../partA/read.py)). To keep it somewhere else, set `ROCKTNET_DIR` to its path.
3. Put the papers in `datasets/part_a/pdfs/<paper_id>.pdf`. They are copyrighted, so they are not in the repo;
   [papers.csv](../datasets/part_a/papers.csv) gives each paper's IEEE Xplore link (`link`, and `doi` where known).
   One of the 30 papers, lmwc.2010.2056675, has no PDF and is left out of every run.

The table OCR is already in `datasets/part_a/table_ocr/`, so the pipeline needs no OCR. Rebuilding it needs
PaddleOCR in its own venv; the install and run commands are at the top of [tables.py](../partA/tables.py).

## 2. Run the pipeline and the scorer

```
python -m partA.run --split val        # or --split eval, --paper <paper_id>, --all
python -m partA.score --split val      # or --split eval, --paper <paper_id>
```

- `partA.run` writes `outputs/<paper_id>.json`, `outputs/simple/<paper_id>.json` and `outputs/report.csv`.
  `--shallow` limits it to the 5-paper quick set. The rules pipeline takes about 2.5 s per paper and uses no LLM.
- `partA.run --classifier haiku|sonnet|opus` runs L1 instead (the LLM labels the rules' facts, with the whole paper
  as context) and writes to `outputs/l1_<model>/`. It needs the LLM cache or LLM access (section 3).
- `partA.score` writes `score.csv` and `errors.csv` (full procedure) and `score_confident.csv` and
  `errors_confident.csv` (confident procedure). `--dir <folder>` scores another output folder and writes the
  results there. The scorer also reads the PDFs, to check quotes against the pages.

In `score.csv`: precision = share of the facts we output that match the answer key; recall = share of the
answer-key facts we found; F1 = their harmonic mean, 0 to 1, higher is better. `invented` (output values whose quote
is not on the cited page, or whose quote does not contain the number) must be 0. The answer key has 737 scored facts (262 on val papers, 475 on eval papers).

## 3. LLM access: replay from the cache

Every LLM reply the results were computed from is published, so the experiments can be rerun without any LLM:

1. Download `llm_cache.zip` from this repo's GitHub release (tag `v1.0`).
2. Unzip it in the repo root. It creates `cache/llm/` with 1,961 replies (reply text only; the prompts are left
   out because they contain paper text).
3. Set `LLM_CACHE_ONLY=1` (for example `export LLM_CACHE_ONLY=1`). A reply missing from the cache then raises an
   error instead of being sent.

A reply is found by a hash of its prompt, and the prompts are built from the PDFs. The L4 arms (X4 L4, X9,
`traceable`) name the PDF by a hash of its bytes. If your PDF copies differ from ours, those calls miss the cache.

To send new calls instead (no `LLM_CACHE_ONLY`): Claude Code must be installed and logged in, since every Claude
call goes through `claude -p` ([llm.py](../partA/llm.py)). The qwen arm of X3 needs Ollama running with `qwen3:4b`.

## 4. Recreate each experiment

X2 needs the `tesseract` binary on PATH. The runtimes are measured with `LLM_CACHE_ONLY=1`.

| Experiment | Question | Command | Runtime | Output in `experiments/out/` |
|---|---|---|---|---|
| X1 (does structure help?) | What do sections and tables add over plain page text? | `python experiments/structure.py` (runs X1 and X2) | ~6 min for both | `x1_structure/` |
| X2 (which table reader?) | No tables vs Tesseract vs PaddleOCR | (same command) | (with X1) | `x2_tables/` |
| X3 (labelling context) | What context does the labelling LLM need: C2 (the fact's sentence) or C4 (the whole paper)? | `python experiments/llm_ladder.py x3` | ~2 min | `x3_classify/` |
| X4 (how much should the LLM do?) | L1 vs L2 vs L4, all Sonnet | `python experiments/llm_ladder.py x4` | ~2 min | `x4_integration/` |
| X5 (how big a model?) | L1 with Haiku, Sonnet and Opus | `python experiments/llm_ladder.py x5` | ~2 min | `x5_models/` |
| X6 (test papers, rules and L1) | Do the val results hold on the eval papers? | `python experiments/llm_ladder.py x6` | ~2 min | `x6_final_eval/` |
| X7 (weak answer-key fields) | Can an LLM fill the fields the confident procedure leaves out (supply, load, temperature ...)? | `python experiments/weak_keys.py` | ~1 min | `x7_weak_keys/` |
| X8 (LLM as one stage), val | The LLM reads the table cells (arm t), the sentences (x) or both (tx) and must cite one | `python experiments/llm_blocks.py` | ~17 min | `x8_blocks/` |
| X8, test papers | Arm x on the eval papers | `python experiments/llm_blocks.py --split eval --arms x` | ~10 min | `x8_blocks_eval/` |
| X9 (test papers, L4) | L4 on the eval papers | `python experiments/llm_ladder.py x9` | ~2 min | `x9_l4_eval/` |
| L4 traceable (exploratory) | L4's score with its untraceable values removed (run after X4 and X9) | `python experiments/llm_ladder.py traceable` | ~2 min | `l4_traceable/` |
| Rule ablation (which rules matter?) | F1 with one hand-written rule group off at a time, val and eval. No LLM | `python experiments/rule_ablation.py` | ~30 min | `rule_ablation/` |

Each LLM arm runs 3 times; the summary gives the mean and the range. Besides the summary, every run writes
per-arm folders (each arm's outputs and scores) next to it; they are not in git.

The scripts can run in two parallel lanes, which takes about 1 h in total:

```
export LLM_CACHE_ONLY=1
# lane A
python experiments/structure.py
for x in x3 x4 x5 x6 x9 traceable; do python experiments/llm_ladder.py $x; done
python experiments/weak_keys.py
# lane B (in a second terminal, also with LLM_CACHE_ONLY=1)
python experiments/llm_blocks.py
python experiments/llm_blocks.py --split eval --arms x
python experiments/rule_ablation.py
```

Keep `traceable` after `x4` and `x9`: it re-scores their saved L4 outputs.

## 5. Check that the replay reproduced the results

The tracked `summary.*` and `compare.*` files are rewritten by every run. After a replay:

```
git status
git diff experiments/out
```

Neither may show a change to any `summary.*` or `compare.*` file. A change means a result differs from the one in
[RESULTS.md](RESULTS.md).

## 6. Figures

The figures read the per-arm folders, so run the experiments (section 4) first. Then:

```
python outputs/figures/failures.py --split eval   # -> outputs/figures/data/facts_eval.csv
python outputs/figures/failures.py --split val    # -> outputs/figures/data/facts_val.csv
python outputs/figures/figures.py                 # every figure -> outputs/figures/<name>.png
python outputs/figures/figures.py results_test_papers failures_by_cause   # only the figures named
```

The figures: `pipeline_overview`, `pipeline_rules_vs_llm`, `pipeline_one_fact`, `results_tuning_all_arms`,
`results_llm_labels`, `results_llm_reads_blocks`, `results_test_papers`, `results_rule_ablation`,
`failures_where_lost`, `failures_by_cause`, `failures_llm_recovery`, `failures_recall_by_fact_type`. Each one's
takeaway is in [outputs/figures/README.md](../outputs/figures/README.md).

`outputs/figures/timing.py` only measures run times (seconds per pipeline block) for the numbers in
[RESULTS.md](RESULTS.md); no figure uses it.
