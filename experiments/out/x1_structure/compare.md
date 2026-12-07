How to read this file. A fact is one value from the paper with its unit and what it measures. precision = share of the output facts that match the answer key; recall = share of the answer-key facts found; f1 = the harmonic mean of the two (0 to 1, higher is better). invented = output values whose quote is not on the cited page or does not contain the number (must be 0). *_confident = the same without supply, load, source impedance and temperature (docs/SCORING.md). val = the 10 tuning papers, eval = the 19 test papers. LLM arms: mean over runs, range in parentheses. Wins / losses: papers where an arm's f1 is above / below the baseline's.

| Measure (val, ALL) | plain | pages | sections | sections_tables |
|---|---|---|---|---|
| precision | 58/117 = 0.496 | 77/134 = 0.575 | 78/124 = 0.629 | 166/221 = 0.751 |
| recall | 58/262 = 0.221 | 77/262 = 0.294 | 78/262 = 0.298 | 166/262 = 0.634 |
| f1 | 0.306 | 0.389 | 0.404 | 0.687 |
| invented | 55 | 0 | 0 | 0 |
| precision_confident | 54/107 = 0.505 | 73/121 = 0.603 | 74/114 = 0.649 | 162/210 = 0.771 |
| recall_confident | 54/253 = 0.213 | 73/253 = 0.289 | 74/253 = 0.292 | 162/253 = 0.64 |
| f1_confident | 0.3 | 0.39 | 0.403 | 0.7 |
| recall:objective | 45/144 = 0.312 | 58/144 = 0.403 | 57/144 = 0.396 | 111/144 = 0.771 |
| recall:constraint | 13/29 = 0.448 | 19/29 = 0.655 | 17/29 = 0.586 | 20/29 = 0.69 |
| recall:design_variable | 0/89 = 0.0 | 0/89 = 0.0 | 4/89 = 0.045 | 35/89 = 0.393 |
| recall:test_condition |  |  |  |  |
| role_agreement | 58/58 = 1.0 | 77/77 = 1.0 | 78/78 = 1.0 | 166/166 = 1.0 |

| Paper (F1) | plain | pages | sections | sections_tables |
|---|---|---|---|---|
| 1233757 | 0.242 | 0.486 | 0.541 | 0.851 |
| 1261293 | 0.429 | 0.552 | 0.571 | 0.667 |
| 1362834 | 0.246 | 0.407 | 0.5 | 0.711 |
| 1408078 | 0.115 | 0.148 | 0.148 | 0.471 |
| 1424228 | 0.556 | 0.582 | 0.638 | 0.773 |
| 1501990 | 0.4 | 0.439 | 0.409 | 0.583 |
| 1506898 | 0.286 | 0.5 | 0.6 | 0.571 |
| 974548 | 0.213 | 0.245 | 0.245 | 0.925 |
| 987079 | 0.174 | 0.167 | 0.0 | 0.593 |
| ieee_10398190 | 0.417 | 0.417 | 0.348 | 0.571 |

| Against sections_tables | wins | losses | ties |
|---|---|---|---|
| plain | 0 | 10 | 0 |
| pages | 0 | 10 | 0 |
| sections | 1 | 9 | 0 |
