How to read this file. A fact is one value from the paper with its unit and what it measures. precision = share of the output facts that match the answer key; recall = share of the answer-key facts found; f1 = the harmonic mean of the two (0 to 1, higher is better). invented = output values whose quote is not on the cited page or does not contain the number (must be 0). *_confident = the same without supply, load, source impedance and temperature (docs/SCORING.md). val = the 10 tuning papers, eval = the 19 test papers. LLM arms: mean over runs, range in parentheses. Wins / losses: papers where an arm's f1 is above / below the baseline's.

| Arm | model | runs | f1 | precision | recall | role_agreement | invented | f1_confident | precision_confident | recall_confident | failed calls | quotes not found | values not in our text | cost $/paper (list) | s/call | tokens in / out |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| rules | rules | 1 | 0.687 | 0.751 | 0.634 | 1.000 | 0.000 | 0.700 | 0.771 | 0.640 |  | 0.000 | 0.000 |  |  |  |
| c2_qwen | qwen | 3 | 0.691 (0.691–0.691) | 0.750 (0.750–0.750) | 0.641 (0.641–0.641) | 0.988 (0.982–0.994) | 0.000 (0.000–0.000) | 0.698 (0.694–0.700) | 0.773 (0.769–0.778) | 0.636 (0.632–0.640) | 0 | 0.000 (0.000–0.000) | 0.000 (0.000–0.000) | 0.0000 | 53 | 1838 / 570 |
| c2_haiku | haiku | 3 | 0.700 (0.700–0.701) | 0.772 (0.771–0.774) | 0.641 (0.641–0.641) | 1.000 (1.000–1.000) | 0.000 (0.000–0.000) | 0.712 (0.712–0.713) | 0.796 (0.795–0.799) | 0.644 (0.644–0.644) | 0 | 0.000 (0.000–0.000) | 0.000 (0.000–0.000) | 0.0010 | 6 | 3116 / 1318 |
| c2_sonnet | sonnet | 3 | 0.710 (0.709–0.712) | 0.796 (0.792–0.800) | 0.641 (0.641–0.641) | 1.000 (1.000–1.000) | 0.000 (0.000–0.000) | 0.721 (0.720–0.721) | 0.818 (0.815–0.819) | 0.644 (0.644–0.644) | 0 | 0.000 (0.000–0.000) | 0.000 (0.000–0.000) | 0.0126 | 5 | 3095 / 523 |
| c4_haiku | haiku | 3 | 0.701 (0.701–0.701) | 0.774 (0.774–0.774) | 0.641 (0.641–0.641) | 0.996 (0.994–1.000) | 0.000 (0.000–0.000) | 0.712 (0.711–0.713) | 0.798 (0.798–0.799) | 0.641 (0.640–0.644) | 0 | 0.000 (0.000–0.000) | 0.000 (0.000–0.000) | 0.0019 | 6 | 12153 / 1381 |
| c4_sonnet | sonnet | 3 | 0.694 (0.690–0.698) | 0.794 (0.785–0.802) | 0.617 (0.615–0.618) | 0.998 (0.994–1.000) | 0.000 (0.000–0.000) | 0.702 (0.698–0.707) | 0.811 (0.804–0.822) | 0.618 (0.617–0.621) | 0 | 0.000 (0.000–0.000) | 0.000 (0.000–0.000) | 0.0311 | 4 | 12132 / 482 |

| Paper (F1, mean over runs) | rules | c2_qwen | c2_haiku | c2_sonnet | c4_haiku | c4_sonnet |
|---|---|---|---|---|---|---|
| 1233757 | 0.851 | 0.851 | 0.870 | 0.876 | 0.883 | 0.889 |
| 1261293 | 0.667 | 0.667 | 0.667 | 0.667 | 0.667 | 0.667 |
| 1362834 | 0.711 | 0.711 | 0.720 | 0.727 | 0.720 | 0.731 |
| 1408078 | 0.471 | 0.471 | 0.482 | 0.488 | 0.476 | 0.488 |
| 1424228 | 0.773 | 0.756 | 0.762 | 0.779 | 0.785 | 0.595 |
| 1501990 | 0.583 | 0.583 | 0.605 | 0.609 | 0.605 | 0.609 |
| 1506898 | 0.571 | 0.600 | 0.600 | 0.621 | 0.600 | 0.632 |
| 974548 | 0.925 | 0.925 | 0.925 | 0.925 | 0.925 | 0.925 |
| 987079 | 0.593 | 0.667 | 0.675 | 0.741 | 0.667 | 0.699 |
| ieee_10398190 | 0.571 | 0.571 | 0.571 | 0.571 | 0.571 | 0.571 |

| Against rules (paper mean F1) | wins | losses | ties |
|---|---|---|---|
| c2_qwen | 2 | 1 | 7 |
| c2_haiku | 6 | 1 | 3 |
| c2_sonnet | 7 | 0 | 3 |
| c4_haiku | 7 | 0 | 3 |
| c4_sonnet | 6 | 1 | 3 |
