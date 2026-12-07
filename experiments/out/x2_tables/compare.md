How to read this file. A fact is one value from the paper with its unit and what it measures. precision = share of the output facts that match the answer key; recall = share of the answer-key facts found; f1 = the harmonic mean of the two (0 to 1, higher is better). invented = output values whose quote is not on the cited page or does not contain the number (must be 0). *_confident = the same without supply, load, source impedance and temperature (docs/SCORING.md). val = the 10 tuning papers, eval = the 19 test papers. LLM arms: mean over runs, range in parentheses. Wins / losses: papers where an arm's f1 is above / below the baseline's.

| Measure (val, ALL) | none | tesseract | paddle |
|---|---|---|---|
| precision | 78/124 = 0.629 | 113/180 = 0.628 | 166/221 = 0.751 |
| recall | 78/262 = 0.298 | 113/262 = 0.431 | 166/262 = 0.634 |
| f1 | 0.404 | 0.511 | 0.687 |
| invented | 0 | 0 | 0 |
| precision_confident | 74/114 = 0.649 | 109/170 = 0.641 | 162/210 = 0.771 |
| recall_confident | 74/253 = 0.292 | 109/253 = 0.431 | 162/253 = 0.64 |
| f1_confident | 0.403 | 0.515 | 0.7 |
| recall:table | 32/141 = 0.227 | 61/141 = 0.433 | 110/141 = 0.78 |
| recall:objective | 57/144 = 0.396 | 89/144 = 0.618 | 111/144 = 0.771 |
| recall:constraint | 17/29 = 0.586 | 20/29 = 0.69 | 20/29 = 0.69 |
| recall:design_variable | 4/89 = 0.045 | 4/89 = 0.045 | 35/89 = 0.393 |

| Paper (F1) | none | tesseract | paddle |
|---|---|---|---|
| 1233757 | 0.541 | 0.681 | 0.851 |
| 1261293 | 0.571 | 0.593 | 0.667 |
| 1362834 | 0.5 | 0.63 | 0.711 |
| 1408078 | 0.148 | 0.289 | 0.471 |
| 1424228 | 0.638 | 0.638 | 0.773 |
| 1501990 | 0.409 | 0.583 | 0.583 |
| 1506898 | 0.6 | 0.476 | 0.571 |
| 974548 | 0.245 | 0.286 | 0.925 |
| 987079 | 0.0 | 0.444 | 0.593 |
| ieee_10398190 | 0.348 | 0.593 | 0.571 |

| Against paddle | wins | losses | ties |
|---|---|---|---|
| none | 1 | 9 | 0 |
| tesseract | 1 | 8 | 1 |
