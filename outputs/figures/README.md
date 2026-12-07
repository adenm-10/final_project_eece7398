# Figures

Every PNG in this folder is drawn by `figures.py` from the experiment results. How the scores are read:
a **fact** is one value from the paper with its unit and what it measures; **precision** = share of the facts we
output that match the answer key; **recall** = share of the answer-key facts we found; **F1** = their harmonic
mean, 0 to 1, higher is better. "Tuning papers" are the 10 `val` papers every rule and prompt was written on;
"test papers" are the 19 `eval` papers with a PDF, run once at the end.

```
python outputs/figures/failures.py --split eval     # data/facts_eval.csv: failure mode of every missed test fact
python outputs/figures/failures.py --split val      # data/facts_val.csv: the same for the tuning papers
python outputs/figures/figures.py                   # every PNG below
python outputs/figures/figures.py results_rule_ablation failures_by_cause    # only the figures named
python outputs/figures/timing.py                    # data/timing.csv: seconds per pipeline step, every paper
```

The figures read `experiments/out/`, including the per-arm folders, which are not in git: rerun the experiments
first ([docs/REPRODUCE.md](../../docs/REPRODUCE.md)). `pipeline_one_fact` also crops a table from the paper's PDF.
`timing.py` only gives the run-time numbers quoted in the docs; no figure uses it (`timing.py ocr` times
PaddleOCR per table and needs the OCR environment described in `partA/tables.py`).

Experiment codes used below: L1 = the LLM labels the facts the rules found; X8 = the LLM replaces one step and
reads the table cells or the sentences, citing one; L4 = the LLM reads the whole PDF with no structure. Details:
[docs/EXPERIMENTS.md](../../docs/EXPERIMENTS.md).

| File | What it shows, and its takeaway |
|---|---|
| **How the pipeline works** | |
| `pipeline_overview.png` | Five stages from PDF to checked JSON, the library each stage uses, and where each LLM level comes in |
| `pipeline_rules_vs_llm.png` | Which stages each experiment arm (one setup under test) hands to the LLM |
| `pipeline_one_fact.png` | One real fact (IIP3, paper 1015682) from table crop to JSON with its evidence |
| **How well each setup scores** | |
| `results_tuning_all_arms.png` | One F1 bar per arm, every experiment, tuning papers: structure takes F1 from 0.31 to 0.69; every LLM arm inside the structure lands within 0.05 of the rules |
| `results_llm_labels.png` | Rules vs Haiku labels vs Opus labels (L1): precision up, recall unchanged |
| `results_llm_reads_blocks.png` | Rules vs the LLM reading tables vs the LLM reading sentences (X8): sentences raise recall |
| `results_test_papers.png` | Rules, L1, X8 sentences and L4 on the 19 test papers: the LLM arms lose less than the rules; L4's untraceable values are noted |
| `results_rule_ablation.png` | F1 lost when one rule group is switched off: the table rules carry most of the value on the tuning papers, the generic sentence scan on the test papers |
| **Where and why facts are missed** | |
| `failures_where_lost.png` | Tuning vs test papers: where each answer-key fact ends up (correct, missed in a table, missed in a sentence, …); test: 29% correct, 40% missed in a table |
| `failures_by_cause.png` | The causes of the 309 test-paper misses, with an example of each |
| `failures_llm_recovery.png` | Share of the rules' missed test facts that L1, X8 and L4 recover, by where the fact is (table / sentence / figure) |
| `failures_recall_by_fact_type.png` | Recall by fact type, tuning vs test: design-variable recall falls from 0.39 to 0.04 |

`data/` holds the per-fact and timing tables the figures and docs are computed from.
