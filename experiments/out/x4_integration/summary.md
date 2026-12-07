How to read this file. A fact is one value from the paper with its unit and what it measures. precision = share of the output facts that match the answer key; recall = share of the answer-key facts found; f1 = the harmonic mean of the two (0 to 1, higher is better). invented = output values whose quote is not on the cited page or does not contain the number (must be 0). *_confident = the same without supply, load, source impedance and temperature (docs/SCORING.md). val = the 10 tuning papers, eval = the 19 test papers. LLM arms: mean over runs, range in parentheses. Wins / losses: papers where an arm's f1 is above / below the baseline's.

| Arm | model | runs | f1 | precision | recall | role_agreement | invented | f1_confident | precision_confident | recall_confident | failed calls | quotes not found | values not in our text | cost $/paper (list) | s/call | tokens in / out |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| l0_rules | rules | 1 | 0.687 | 0.751 | 0.634 | 1.000 | 0.000 | 0.700 | 0.771 | 0.640 |  | 0.000 | 0.000 |  |  |  |
| l1_sonnet | sonnet | 3 | 0.694 (0.690–0.698) | 0.794 (0.785–0.802) | 0.617 (0.615–0.618) | 0.998 (0.994–1.000) | 0.000 (0.000–0.000) | 0.702 (0.698–0.707) | 0.811 (0.804–0.822) | 0.618 (0.617–0.621) | 0 | 0.000 (0.000–0.000) | 0.000 (0.000–0.000) | 0.0311 | 4 | 12132 / 482 |
| l2_sonnet | sonnet | 3 | 0.692 (0.689–0.694) | 0.757 (0.755–0.759) | 0.637 (0.634–0.641) | 1.000 (1.000–1.000) | 0.667 (0.000–1.000) | 0.702 (0.700–0.704) | 0.784 (0.783–0.785) | 0.636 (0.632–0.640) | 0 | 0.333 (0.000–1.000) | 0.000 (0.000–0.000) | 0.0547 | 8 | 16663 / 1104 |
| l4_sonnet | sonnet | 3 | 0.639 (0.583–0.667) | 0.765 (0.741–0.784) | 0.550 (0.481–0.588) | 1.000 (1.000–1.000) | 128.667 (117.000–142.000) | 0.646 (0.587–0.677) | 0.793 (0.761–0.820) | 0.545 (0.478–0.581) | 1 | 101.333 (94.000–108.000) | 6.333 (4.000–8.000) | 0.3266 | 27 | 116708 / 3989 |

| Paper (F1, mean over runs) | l0_rules | l1_sonnet | l2_sonnet | l4_sonnet |
|---|---|---|---|---|
| 1233757 | 0.851 | 0.889 | 0.827 | 0.384 |
| 1261293 | 0.667 | 0.667 | 0.621 | 0.571 |
| 1362834 | 0.711 | 0.731 | 0.784 | 0.649 |
| 1408078 | 0.471 | 0.488 | 0.490 | 0.318 |
| 1424228 | 0.773 | 0.595 | 0.620 | 0.595 |
| 1501990 | 0.583 | 0.609 | 0.605 | 0.828 |
| 1506898 | 0.571 | 0.632 | 0.686 | 0.554 |
| 974548 | 0.925 | 0.925 | 0.926 | 0.950 |
| 987079 | 0.593 | 0.699 | 0.619 | 0.637 |
| ieee_10398190 | 0.571 | 0.571 | 0.529 | 0.403 |

| Against l0_rules (paper mean F1) | wins | losses | ties |
|---|---|---|---|
| l1_sonnet | 6 | 1 | 3 |
| l2_sonnet | 6 | 4 | 0 |
| l4_sonnet | 3 | 7 | 0 |
