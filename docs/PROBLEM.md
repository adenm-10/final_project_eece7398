# Problem, motivation and scope (Part A)

## Problem statement

Given an analog-circuit paper (PDF), produce a **structured design task**: the circuit, the performance it
reaches (objectives), the conditions it is fixed to (constraints), the knobs the designer set (design variables)
and the test conditions. Every value carries a link to where the paper prints it. Anything the paper does not
state is labelled missing, never guessed.

**Research question.** Does giving structure to the paper help an LLM extract design information better? More
precisely: how much of the job should deterministic structure do (sections, tables as cells, units, a metric
vocabulary), and how much should an LLM do?

**Hypothesis.** Structure does most of the work and keeps values checkable. An LLM helps most when it is given
a narrow job inside that structure, and helps less (and invents values) when it is given the whole paper.

## Motivation

- Design information is scattered across text, tables and figure captions, in each author's own format.
- Turning papers into tasks by hand is slow, and the result is what datasets, benchmarks and design-automation
  tools need as input.
- Numbers are the risky part: a lost "µ" changes a value by 10⁶. So every value must be traceable to a quote on
  a page, and the score requires zero invented values.

## Scope

| In | Out |
|---|---|
| 30 papers: 26 IEEE JSSC, the 3 handout examples, 1 IEEE MWCL; 15 circuit types (LNA, op amp, LDO, PA, TIA, VCO, ADC, mixer, bandgap, …) | Values read off plots (labelled `only_in_plot` instead) |
| 10 tuning papers (all development) and 20 test papers (run once, after a freeze; 19 have a PDF); an answer key of 737 hand-annotated facts (262 tuning, 475 test) | Netlists, simulation, checking whether the paper's claims are true |
| Values in body text, tables and captions | Part B (block diagrams) |
| A rules-only pipeline, and LLM setups that take over more or less of its job (L0–L4 and X8, defined under Terms) | Fine-tuning a model |

## Terms

| Term | Meaning |
|---|---|
| **Fact** | One valued item from the paper (a metric, a constraint or a design variable). |
| **Objective** | A performance result the design is judged on: gain, noise figure, power. |
| **Constraint** | A fixed condition the design works within: supply, load, process. |
| **Design variable** | A knob the designer sets: W/L, bias current, a capacitor. |
| **Test condition** | The conditions of the measurement or simulation: temperature, corner. |
| **Evidence** | The page, locator ("TABLE I", "Sec. III") and verbatim quote behind a fact. |
| **Invented value** | A value whose quote or number cannot be found in the paper. Must be 0. |
| **Precision / recall / F1** | Precision = share of the facts we output that match the answer key; recall = share of the answer-key facts we found; F1 = their harmonic mean, 0 to 1, higher is better. |
| **Answer key** | The hand-annotated facts of each paper (`datasets/part_a/ground_truth/`), also called ground truth. |
| **Arm** | One configuration under test (e.g. "rules", "L1 Opus"). |
| **X1–X9** | The experiments (X1 does structure help, X2 which table reader, … ; see [EXPERIMENTS.md](EXPERIMENTS.md)). |
| **S1–S13** | The steps of the rules pipeline, from reading the PDF (S1) to the evidence check (S13); see [RULE_BLOCKS.md](RULE_BLOCKS.md). |
| **L0–L4** | How much of the pipeline the LLM does: L0 none, L1 labels the facts the rules found, L2 also adds facts, L4 reads the PDF itself. |
| **C2 / C4** | Context the L1 LLM gets: the fact's sentence, or the whole paper. |
| **X8 t / x / tx** | The LLM replaces a block: reads the table cells, the sentences, or both, and must cite the cell or sentence. |
| **Tuning / test papers** | `val` / `eval` in the code. Rules were developed on tuning papers only. |
| **Full / confident** | Two scoring procedures; confident drops the answer-key fields we trust least (see SCORING.md). |
