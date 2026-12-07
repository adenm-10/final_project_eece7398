How to read this file. A fact is one value from the paper with its unit and what it measures. precision = share of the output facts that match the answer key; recall = share of the answer-key facts found; f1 = the harmonic mean of the two (0 to 1, higher is better). invented = output values whose quote is not on the cited page or does not contain the number (must be 0). *_confident = the same without supply, load, source impedance and temperature (docs/SCORING.md). val = the 10 tuning papers, eval = the 19 test papers. LLM arms: mean over runs, range in parentheses. Wins / losses: papers where an arm's f1 is above / below the baseline's.

Exploratory. L4 (Sonnet reads the PDF) scored as reported, and with every value that fails the evidence check removed. Mean over runs.

| Papers | as reported: F1 / P / R | values out | fail the check | traceable only: F1 / P / R |
|---|---|---|---|---|
| tuning papers (X4) | 0.639 / 0.765 / 0.550 | 188 | 129 | 0.263 / 0.715 / 0.162 |
| test papers (X9) | 0.491 / 0.671 / 0.388 | 274 | 174 | 0.222 / 0.639 / 0.135 |
