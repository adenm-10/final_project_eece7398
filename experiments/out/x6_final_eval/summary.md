How to read this file. A fact is one value from the paper with its unit and what it measures. precision = share of the output facts that match the answer key; recall = share of the answer-key facts found; f1 = the harmonic mean of the two (0 to 1, higher is better). invented = output values whose quote is not on the cited page or does not contain the number (must be 0). *_confident = the same without supply, load, source impedance and temperature (docs/SCORING.md). val = the 10 tuning papers, eval = the 19 test papers. LLM arms: mean over runs, range in parentheses. Wins / losses: papers where an arm's f1 is above / below the baseline's.

| Arm | model | runs | f1 | precision | recall | role_agreement | invented | f1_confident | precision_confident | recall_confident | failed calls | quotes not found | values not in our text | cost $/paper (list) | s/call | tokens in / out |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| l0_rules | rules | 1 | 0.389 | 0.571 | 0.295 | 1.000 | 0.000 | 0.390 | 0.597 | 0.289 |  | 0.000 | 0.000 |  |  |  |
| l1_opus | opus | 3 | 0.403 (0.403–0.403) | 0.680 (0.680–0.680) | 0.286 (0.286–0.286) | 1.000 (1.000–1.000) | 0.000 (0.000–0.000) | 0.404 (0.404–0.404) | 0.720 (0.720–0.720) | 0.281 (0.281–0.281) | 0 | 0.000 (0.000–0.000) | 0.000 (0.000–0.000) | 0.0598 | 4 | 11082 / 384 |
| l1_haiku | haiku | 3 | 0.401 (0.400–0.402) | 0.655 (0.652–0.662) | 0.288 (0.288–0.288) | 0.993 (0.993–0.993) | 0.000 (0.000–0.000) | 0.401 (0.401–0.402) | 0.705 (0.704–0.708) | 0.281 (0.281–0.281) | 0 | 0.000 (0.000–0.000) | 0.000 (0.000–0.000) | 0.0016 | 6 | 11107 / 1235 |

| Paper (F1, mean over runs) | l0_rules | l1_opus | l1_haiku |
|---|---|---|---|
| 1015682 | 0.667 | 0.696 | 0.696 |
| 1158795 | 0.381 | 0.381 | 0.381 |
| 1201998 | 0.270 | 0.233 | 0.260 |
| 1208468 | 0.372 | 0.381 | 0.381 |
| 1214729 | 0.486 | 0.505 | 0.500 |
| 1225803 | 0.308 | 0.388 | 0.333 |
| 1233753 | 0.529 | 0.562 | 0.562 |
| 1253849 | 0.267 | 0.320 | 0.297 |
| 1302265 | 0.250 | 0.296 | 0.293 |
| 1362835 | 0.483 | 0.429 | 0.483 |
| 1388645 | 0.421 | 0.433 | 0.421 |
| 1408085 | 0.333 | 0.357 | 0.357 |
| 1424225 | 0.276 | 0.348 | 0.293 |
| 1435603 | 0.538 | 0.538 | 0.538 |
| 1522555 | 0.500 | 0.600 | 0.575 |
| 933463 | 0.275 | 0.245 | 0.240 |
| 987089 | 0.741 | 0.800 | 0.767 |
| ieee_10546477 | 0.163 | 0.170 | 0.170 |
| ieee_10596985 | 0.500 | 0.529 | 0.529 |

| Against l0_rules (paper mean F1) | wins | losses | ties |
|---|---|---|---|
| l1_opus | 14 | 3 | 2 |
| l1_haiku | 13 | 2 | 4 |
