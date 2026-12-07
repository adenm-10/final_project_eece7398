How to read this file. A fact is one value from the paper with its unit and what it measures. precision = share of the output facts that match the answer key; recall = share of the answer-key facts found; f1 = the harmonic mean of the two (0 to 1, higher is better). invented = output values whose quote is not on the cited page or does not contain the number (must be 0). *_confident = the same without supply, load, source impedance and temperature (docs/SCORING.md). val = the 10 tuning papers, eval = the 19 test papers. LLM arms: mean over runs, range in parentheses. Wins / losses: papers where an arm's f1 is above / below the baseline's.

| Arm | model | runs | f1 | precision | recall | role_agreement | invented | f1_confident | precision_confident | recall_confident | failed calls | quotes not found | values not in our text | cost $/paper (list) | s/call | tokens in / out |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| l0_rules | rules | 1 | 0.389 | 0.571 | 0.295 | 1.000 | 0.000 | 0.390 | 0.597 | 0.289 |  | 0.000 | 0.000 |  |  |  |
| x_haiku | haiku | 3 | 0.435 (0.434–0.436) | 0.460 (0.457–0.464) | 0.413 (0.408–0.417) | 0.995 (0.995–0.995) | 0.000 (0.000–0.000) | 0.440 (0.439–0.442) | 0.484 (0.482–0.488) | 0.403 (0.398–0.407) | 0 |  |  | 0.0082 | 8 | 6029 / 1831 |
| x_opus | opus | 3 | 0.446 (0.442–0.451) | 0.458 (0.455–0.462) | 0.434 (0.429–0.440) | 0.995 (0.995–0.995) | 0.000 (0.000–0.000) | 0.447 (0.443–0.453) | 0.474 (0.469–0.479) | 0.424 (0.420–0.430) | 0 |  |  | 0.1754 | 5 | 5989 / 539 |

| Paper (F1, mean over runs) | l0_rules | x_haiku | x_opus |
|---|---|---|---|
| 1015682 | 0.667 | 0.730 | 0.730 |
| 1158795 | 0.381 | 0.414 | 0.473 |
| 1201998 | 0.270 | 0.323 | 0.295 |
| 1208468 | 0.372 | 0.363 | 0.318 |
| 1214729 | 0.486 | 0.521 | 0.538 |
| 1225803 | 0.308 | 0.479 | 0.394 |
| 1233753 | 0.529 | 0.617 | 0.672 |
| 1253849 | 0.267 | 0.366 | 0.403 |
| 1302265 | 0.250 | 0.326 | 0.306 |
| 1362835 | 0.483 | 0.500 | 0.470 |
| 1388645 | 0.421 | 0.447 | 0.509 |
| 1408085 | 0.333 | 0.418 | 0.526 |
| 1424225 | 0.276 | 0.437 | 0.474 |
| 1435603 | 0.538 | 0.557 | 0.579 |
| 1522555 | 0.500 | 0.452 | 0.426 |
| 933463 | 0.275 | 0.357 | 0.343 |
| 987089 | 0.741 | 0.667 | 0.667 |
| ieee_10546477 | 0.163 | 0.269 | 0.267 |
| ieee_10596985 | 0.500 | 0.506 | 0.488 |

| Against l0_rules (paper mean F1) | wins | losses | ties |
|---|---|---|---|
| x_haiku | 16 | 3 | 0 |
| x_opus | 14 | 5 | 0 |

| Arm | LLM facts dropped (value not in the cited cell or sentence), per run |
|---|---|
| x_haiku | 51, 55, 55 |
| x_opus | 12, 8, 10 |
