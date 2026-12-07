# RoCktNet extension, Part A: circuit papers → checked design tasks

EECE 7398 final project, Topic 1, Part A. This repo turns an analog-circuit research paper (PDF) into a JSON
**design task**: the performance the circuit reaches (objectives), the conditions it is fixed to (constraints),
the knobs the designer set (design variables) and the test conditions. Every value carries the page, locator and
verbatim quote it came from, and anything the paper does not state is listed as missing instead of guessed. The
experiments measure how much of this job an LLM should do, compared with hand-written rules.

## How to read the numbers

- A **fact** is one value from the paper together with its unit and what it measures (for example, noise figure
  = 1.8 dB). The answer key holds 737 hand-annotated facts.
- **Precision** = the share of the facts we output that match the answer key. **Recall** = the share of the
  answer-key facts we found. **F1** = the harmonic mean of the two: 0 to 1, higher is better.
- **Invented values** = output values whose quote is not on the cited page, or whose quote does not contain the
  number. A usable method must have 0.
- **Tuning papers** (`val` in the code, 10 papers): every rule and prompt was developed on them. **Test papers**
  (`eval`, 19 papers with a PDF): run once, after everything was frozen.

## Headline result

| Method | F1 (0–1, higher is better), 10 tuning papers | F1, 19 test papers | Invented values per run (tuning / test) |
|---|---|---|---|
| Rules pipeline, no LLM (L0) | 0.69 | 0.39 | 0 / 0 |
| + the LLM labels the facts the rules found (L1, Opus) | 0.71 | 0.40 | 0 / 0 |
| The LLM reads the sentences and must cite one (X8, Opus) | 0.72 | 0.45 | 0 / 0 |
| The LLM reads the whole PDF, no structure (L4, Sonnet) | 0.64 | 0.49 | 129 / 174 |

Structure (page order, sections, tables read as cells) does most of the work and keeps values traceable,
but the hand-written extraction rules overfit the papers they were written on. An LLM generalizes better than
those rules, and it meets the evidence requirement only when it does one local job inside the structure, not
when it is handed the whole paper. The reasoning and every number: [docs/RESULTS.md](docs/RESULTS.md).

## Where each Part A requirement is answered

| Handout requirement | Where |
|---|---|
| Select papers; identify circuit functions, topologies, performance goals, supply/load/test conditions, design variables | [datasets/part_a/papers.csv](datasets/part_a/papers.csv), [docs/PROBLEM.md](docs/PROBLEM.md) (scope), [docs/SCHEMA.md](docs/SCHEMA.md) |
| Link extracted items to pages, sections, tables or passages | `evidence[]` in every output file ([docs/SCHEMA.md](docs/SCHEMA.md)); the check is step S13 in [docs/RULE_BLOCKS.md](docs/RULE_BLOCKS.md) |
| A documented pipeline: parsing, identification, field extraction, unit normalization, serialization | [docs/PIPELINE.md](docs/PIPELINE.md), [docs/RULE_BLOCKS.md](docs/RULE_BLOCKS.md), [docs/LLM_BLOCKS.md](docs/LLM_BLOCKS.md) |
| Objectives vs constraints vs test conditions; unspecified or ambiguous items labelled, not filled in | [docs/SCHEMA.md](docs/SCHEMA.md) (`status`, `missing_information[]`) |
| Ground-truth annotation with source evidence | [datasets/part_a/ground_truth/](datasets/part_a/ground_truth/), [docs/ANNOTATION_GUIDE.md](docs/ANNOTATION_GUIDE.md) |
| Compare output with the reference; check values, units and meaning; document incorrect extractions | [docs/SCORING.md](docs/SCORING.md), [outputs/score.csv](outputs/score.csv), [outputs/errors.csv](outputs/errors.csv), [docs/RESULTS.md](docs/RESULTS.md) (failure modes) |
| Demonstrate the pipeline on the selected papers | [outputs/](outputs/): one `<paper_id>.json` per paper, and `outputs/simple/` in the handout's compact format |

## Quick start

Python 3.12, from this folder:

```
pip install -r requirements.txt
git clone https://github.com/xz-group/RoCktNet ../RoCktNet     # tested at commit 5877735
# put the papers in datasets/part_a/pdfs/<paper_id>.pdf (links in datasets/part_a/papers.csv)
python -m partA.run --split val       # pipeline -> outputs/<paper_id>.json
python -m partA.score --split val     # -> outputs/score.csv, outputs/errors.csv
```

To rerun the LLM experiments without any LLM access, download `llm_cache.zip` from this repo's GitHub release,
unzip it here, and set `LLM_CACHE_ONLY=1`. Every command, its runtime and how to check the result:
[docs/REPRODUCE.md](docs/REPRODUCE.md).

## Documentation

| Topic | File |
|---|---|
| **Repo organization** | [docs/REPO_LAYOUT.md](docs/REPO_LAYOUT.md): every folder and file, and what is not in the repo |
| | [docs/REPRODUCE.md](docs/REPRODUCE.md): run the pipeline and recreate each experiment |
| **Experiment setup** | [docs/EXPERIMENTS.md](docs/EXPERIMENTS.md): what each experiment tests and how it was set up |
| **Scientific documentation** | [docs/PROBLEM.md](docs/PROBLEM.md): problem, hypotheses, scope, terms |
| | [docs/PIPELINE.md](docs/PIPELINE.md): the pipeline architecture |
| | [docs/RULE_BLOCKS.md](docs/RULE_BLOCKS.md): how each rule-based step works |
| | [docs/LLM_BLOCKS.md](docs/LLM_BLOCKS.md): how each LLM step works, with its prompt |
| | [docs/SCHEMA.md](docs/SCHEMA.md): the design-task JSON |
| | [docs/SCORING.md](docs/SCORING.md): how outputs are scored |
| | [docs/ANNOTATION_GUIDE.md](docs/ANNOTATION_GUIDE.md): how the answer key was written |
| | [docs/RESULTS.md](docs/RESULTS.md): results, findings and limits |
| | [outputs/figures/README.md](outputs/figures/README.md): every figure and its takeaway |
| **Presentation** | [docs/partA_slides.pdf](docs/partA_slides.pdf): the slides (22 pages) |
