# How outputs are scored, in plain English

The code is `partA/score.py` (`python -m partA.score --split val`); its docstring states the same rules.

1. **Grounding gate.** Every output value must be traceable: its quote is on the cited page and contains the
   number. Values that fail are counted as **invented**. A usable setup must have 0.
2. **Fact F1.** A **fact** is one value from the paper with its unit and what it measures. **Precision** = share
   of the facts we output that match the answer key; **recall** = share of the answer-key facts we found;
   **F1** = their harmonic mean, 0 to 1, higher is better. An output fact matches an answer-key fact only when
   all three agree:
   - **value**, after SI conversion, to 6 significant digits (no tolerance);
   - **unit**;
   - **identity**: `metric_id` for objectives, `parameter` for constraints, component and kind for design
     variables, temperature for test conditions.

   (The 2% tolerance in `partA/normalize.py` is only used inside the pipeline, to merge near-duplicate values;
   the scorer never uses it.) Identity is not checked when the answer key has none. Matching is one-to-one (the Hungarian algorithm,
   `scipy.optimize.linear_sum_assignment`): the most matches first, then the fewest role differences, then the
   fewest design-variant differences. Before facts are matched, the output's designs are paired with the answer
   key's (by the pairing that matches the most objectives), so an output "Design 1" can take the label "STD".
   Precision, recall and F1 are pooled over all facts of all papers in the set.
3. **Role agreement.** Of the matched facts, the share filed under the same role (objective / constraint /
   design variable) as in the answer key.
4. **Error table.** Every answer-key and output fact gets one label: `correct`, `role_differs`, `wrong_value`,
   `wrong_unit`, `missed`, `extra` or `invented` (`errors.csv` per arm).

## Two procedures

| Procedure | What is scored |
|---|---|
| **Full** | Every fact in the answer key. |
| **Confident** | Drops supply voltage, load capacitance, load resistance, source impedance and temperature from both the output and the answer key, because one annotator could not settle them reliably (experiment X7, "can an LLM fill the answer key's weakest fields?", checks them separately with an LLM). |

## Comparing arms

- LLM arms are run 3 times; the mean and range are reported.
- An **arm** is one setup under test (for example the rules pipeline, or Opus labelling the rules' facts). Arms
  are compared with the rules pipeline paper by paper (wins / losses / ties of each paper's F1), with a two-sided
  sign test over the papers.
- Costs are list-price estimates from the token counts; latency is seconds per call.

## Not scored (stated as a limitation)

`origin`, `conditions`, `variant`, `designs`, the wording of `missing_information`, and which evidence page was
cited. These are judgment calls that one annotator cannot make reliably enough to score.
