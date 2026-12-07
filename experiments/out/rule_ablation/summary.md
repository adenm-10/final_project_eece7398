How to read this file. A fact is one value from the paper with its unit and what it measures. precision = share of the output facts that match the answer key; recall = share of the answer-key facts found; f1 = the harmonic mean of the two (0 to 1, higher is better). invented = output values whose quote is not on the cited page or does not contain the number (must be 0). *_confident = the same without supply, load, source impedance and temperature (docs/SCORING.md). val = the 10 tuning papers, eval = the 19 test papers. LLM arms: mean over runs, range in parentheses. Wins / losses: papers where an arm's f1 is above / below the baseline's.

F1 change when one rule group is switched off (full score). Negative = the rules help.

| Rule group | What it does | ΔF1 tuning | ΔF1 test | Δrecall objectives (tuning / test) | Δrecall design variables (tuning / test) |
|---|---|---|---|---|---|
| all rules | the full rules pipeline | F1 0.687 | F1 0.389 | | |
| perf_tables | values read from performance tables | -0.169 | -0.073 | -0.333 / -0.111 | -0.022 / +0.000 |
| this_work_column | "this work" / not-cited column or row picked in comparison tables | -0.101 | -0.042 | -0.188 / -0.014 | -0.022 / +0.000 |
| device_tables | transistor sizes read from device tables | -0.064 | -0.011 | +0.000 / +0.000 | -0.326 / -0.035 |
| text_scan | number + unit + metric name found in sentences | -0.054 | -0.144 | -0.167 / -0.177 | -0.045 / +0.000 |
| glyph_map | symbols drawn as images (µ, Ω, ≤) mapped back to characters | -0.023 | -0.041 | -0.042 / -0.049 | -0.045 / +0.000 |
| unit_fixes | table unit spellings repaired ("V/μS" is V/µs, "sqrt Hz" is √Hz) | -0.019 | +0.000 | -0.049 / +0.000 | +0.000 / +0.000 |
| device_sentences | component values in sentences ("Lg = 1.4 nH", "W/L = 8/0.5") | -0.008 | +0.001 | +0.000 / +0.000 | -0.045 / +0.000 |
| references_cut | text after REFERENCES / ACKNOWLEDGMENT dropped | -0.004 | -0.002 | +0.000 / +0.000 | +0.000 / +0.000 |
| circuit_context | names read by circuit type (an LNA's "gain" is power gain) | -0.004 | -0.002 | +0.000 / +0.000 | +0.000 / +0.000 |
| header_footer | running headers and footers dropped from the text | +0.000 | +0.000 | +0.000 / +0.000 | +0.000 / +0.000 |
| list_pairing | "A, B and C are x, y and z (respectively)" paired in order | +0.002 | +0.000 | +0.000 / +0.000 | +0.000 / +0.000 |
| intro_filter | values in the introduction treated as prior work | +0.002 | -0.004 | +0.000 / +0.000 | +0.000 / +0.000 |
