How to read this file. A fact is one value from the paper with its unit and what it measures. precision = share of the output facts that match the answer key; recall = share of the answer-key facts found; f1 = the harmonic mean of the two (0 to 1, higher is better). invented = output values whose quote is not on the cited page or does not contain the number (must be 0). *_confident = the same without supply, load, source impedance and temperature (docs/SCORING.md). val = the 10 tuning papers, eval = the 19 test papers. LLM arms: mean over runs, range in parentheses. Wins / losses: papers where an arm's f1 is above / below the baseline's.

| Arm | model | runs | f1 | precision | recall | role_agreement | invented | f1_confident | precision_confident | recall_confident | failed calls | quotes not found | values not in our text | cost $/paper (list) | s/call | tokens in / out |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| l0_rules | rules | 1 | 0.389 | 0.571 | 0.295 | 1.000 | 0.000 | 0.390 | 0.597 | 0.289 |  | 0.000 | 0.000 |  |  |  |
| l4_sonnet | sonnet | 3 | 0.491 (0.462–0.516) | 0.671 (0.658–0.694) | 0.388 (0.356–0.411) | 1.000 (1.000–1.000) | 173.667 (153.000–192.000) | 0.497 (0.466–0.524) | 0.723 (0.703–0.752) | 0.380 (0.349–0.403) | 3 | 119.667 (107.000–131.000) | 9.000 (7.000–10.000) | 0.3129 | 21 | 99491 / 3216 |

| Paper (F1, mean over runs) | l0_rules | l4_sonnet |
|---|---|---|
| 1015682 | 0.667 | 0.747 |
| 1158795 | 0.381 | 0.568 |
| 1201998 | 0.270 | 0.336 |
| 1208468 | 0.372 | 0.423 |
| 1214729 | 0.486 | 0.457 |
| 1225803 | 0.308 | 0.530 |
| 1233753 | 0.529 | 0.337 |
| 1253849 | 0.267 | 0.400 |
| 1302265 | 0.250 | 0.471 |
| 1362835 | 0.483 | 0.594 |
| 1388645 | 0.421 | 0.786 |
| 1408085 | 0.333 | 0.739 |
| 1424225 | 0.276 | 0.639 |
| 1435603 | 0.538 | 0.601 |
| 1522555 | 0.500 | 0.437 |
| 933463 | 0.275 | 0.330 |
| 987089 | 0.741 | 0.370 |
| ieee_10546477 | 0.163 | 0.423 |
| ieee_10596985 | 0.500 | 0.301 |

| Against l0_rules (paper mean F1) | wins | losses | ties |
|---|---|---|---|
| l4_sonnet | 14 | 5 | 0 |
