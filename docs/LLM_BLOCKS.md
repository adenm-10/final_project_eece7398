# The LLM steps: how each one works, with its prompt

Each LLM job in this repo: the pipeline step it replaces, its exact prompt, and how its reply is checked. Rule
steps: [RULE_BLOCKS.md](RULE_BLOCKS.md); the pipeline: [PIPELINE.md](PIPELINE.md); experiment design:
[EXPERIMENTS.md](EXPERIMENTS.md); results: [RESULTS.md](RESULTS.md).

Terms: a **fact** is one value from the paper with its unit and what it measures. **Precision** = share of the
facts we output that match the answer key; **recall** = share of the answer-key facts we found; **F1** = their
harmonic mean, 0 to 1, higher is better. **Invented** = an output value whose quote is not on the cited page or
does not contain the number (checked by S13, validate); it must be 0. An **arm** is one configuration under
test; a **rung** is one model size. **Tuning papers** (`val`) = the 10 papers every rule and prompt was written
on; **test papers** (`eval`) = the 19 papers with a PDF, run once after the freeze. **L0–L4** = how much of the
job the LLM does: L0 none (the rules pipeline), L1 labels the facts the rules found, L2 also adds facts, L4
reads the PDF itself (there is no L3). **X1–X9** are the experiments ([EXPERIMENTS.md](EXPERIMENTS.md)).

## How every call is made

Every job calls `ask(rung, system, user, schema, run)` in [../partA/llm.py](../partA/llm.py); the experiment
code does not know which route answered.

| Rung | Route | Model id (`MODELS`) |
|---|---|---|
| qwen | `ollama`: Qwen3-4B, local, through Ollama on a 4 GB laptop GPU | `qwen3:4b` |
| haiku | `claude_code`: Claude Code headless (`claude -p`) on a Claude subscription, no API key | `claude-haiku-5-5` |
| sonnet | `claude_code` | `claude-sonnet-5-5` |
| opus | `claude_code` | `claude-opus-5-5` |

- **`claude_code`**: tools off (only L4 gets `Read`), our own system prompt, user and project settings ignored,
  no saved session, run from one fixed empty folder outside the project, background calls and auto-update off,
  effort at the model's default. Claude Code still adds about 600 tokens we did not write: a "Claude agent"
  line, the folder, the OS, the model name, the date, account details and a note on untrusted files. That text
  changes with the Claude Code version, so the version is logged with every call (`harness` column).
- **`ollama`**: context capped at 8192 tokens (1024 kept for the reply); a longer prompt is refused, not cut,
  so Qwen3-4B only ran the short C2 prompt. Thinking mode off; Ollama also forces the reply into the schema.
- **Reply format.** The job's system prompt is followed by the text below. The reply is stripped of code
  fences, parsed and validated against the schema. If that fails, the call is sent once more with
  `Your previous reply could not be used: {error}` / `Reply again with only one JSON object that matches the
  JSON Schema.` added to the user message. A reply still invalid gives no output for that paper (scored as
  empty); nothing is filled in.

  ```
  Reply with only one JSON object that matches this JSON Schema. No other text, no code fences.
  JSON Schema:
  {schema}
  ```
- **Cache.** Every answer is saved as `cache/llm/<rung>/<key>.json`; key = hash of route, model, prompts,
  schema, effort, run number (and tools, if any). A rerun with the same prompt sends nothing. With
  `LLM_CACHE_ONLY=1` a reply missing from the cache raises an error instead of being sent: this replays the
  published cache without LLM access ([REPRODUCE.md](REPRODUCE.md)). Every call, cached or not, adds a row to
  `cache/llm/calls.csv` (tokens, cost, seconds, version).
- **Runs.** Each LLM arm is sent 3 times. Claude models take no temperature, so the run number n goes into the
  cache key (and is the seed for Qwen): three independent answers, reported as mean and range.
- **Cost.** The list-price estimate Claude Code reports per call (`total_cost_usd`), not what the subscription
  charged. Qwen is free.

## Shared prompt parts ([../experiments/llm_common.py](../experiments/llm_common.py))

`TASK_TEXT` opens every prompt:

```
You help turn a published circuit design paper into a design task: the circuit the paper proposes,
the performance it reaches (objectives) and the fixed conditions it is designed for (constraints).
```

`ROLE_TEXT` defines the labels (used by L1, L2, L4 and X8):

```
role
- objective: a performance figure of the circuit proposed in this paper (gain, bandwidth, noise, linearity,
  power consumption, area, ...), measured, simulated or a design target.
- constraint: a fixed design condition of the proposed circuit: supply voltage, process technology, feature
  size, load capacitance or resistance.
- test_condition: the temperature or process corner at which the paper's results were obtained.
- discard: anything else, for example a figure of prior work or of another design the paper only compares
  with (often in the introduction or in a comparison table), a value of one transistor or sub-block, a number
  from an equation or an example, or a value that is not a property of the proposed circuit.
origin (objectives only; null for every other role)
- measured, simulated, target_stated (a goal or specification the design had to meet), or null when the paper
  does not say.
variant: {variants}
```

`{variants}` is `always "main" (the paper proposes one design).`, or for a multi-design paper `the design label
({labels}) when the value belongs to that design only, "all" when it holds for every design.` Design labels
always come from the rules (S6, pick this work's table columns).

Inserts in the user messages: `{paper_text}` is our structured text (`paper_text()`): `=== Abstract ===`, then
`=== Sec. III: <title> ===` and each section, then each table (`=== TABLE I === <caption>`, a `columns:` line,
one `row label | cell | ...` line per row), then `=== Figure captions ===`. `{metric_list}` is
`Metric list (id: description [units]):` and one line per metric id from `partA/metric_vocabulary.csv`.

## L1: label the facts the rules found

Replaces S11 (label each value). Code: `label_request()`, `label_task()`. Tested in X3 (C2 vs C4; Qwen, Haiku,
Sonnet), X4 (Sonnet), X5 (Haiku, Sonnet, Opus), X6 (test papers, Opus, Haiku), and X8 arm txl. Also available
as `python -m partA.run --classifier opus`. Context: **C2** = each fact with its own sentence; **C4** = C2 plus
the whole paper. (Only these two context levels were run.)

System = `TASK_TEXT` + `A rule-based extractor found the numbered specifications listed by the user. Label every
one of them.` + `ROLE_TEXT`. User (the `Paper text` part only for C4):

```
Paper: "{title}"

Paper text:
{paper_text}

Specifications (id | metric | value | conditions | where | sentence, or for a table value 'column | row | cell'):
s1 | {metric} | {value} | {conditions or -} | {locator} | "{quote}"
...
```

**Reply:** `{"labels": {"s1": {role, origin, variant}, ...}}`, exactly one entry per id. **Check:** the LLM only
labels; values, units and quotes stay the rules'. The same postprocess (S9 normalize, S10 merge, S12 assemble,
S13 validate) reruns with these labels instead of `rules.classify`; facts labelled `discard` are dropped. So L1
cannot invent a value, and it can only keep facts the rules found (it may keep some the rules discard, such as
introduction values about the proposed circuit). Device sizes keep the rules' handling.

## L2: label, and add the facts the rules missed

Replaces S11 and adds to S7 (find values in sentences) and S8 (table cells). Code: `add_request()`,
`add_task()`. Tested in X4 only (Sonnet). System = the L1 system prompt, then:

```
Then add the specifications the extractor missed: every objective, constraint and test temperature of the
proposed circuit that the paper states with a number (or, for the process, as text) and that is not in the list
already. Do not add sizes or values of individual components (transistors, resistors, capacitors, inductors).
For each added specification:
- metric: one id from the metric list in the user message.
- value_as_printed: the value exactly as printed, copied from the quote (e.g. "52.3 dB", "0.18-µm", "1.2").
- numbers: the number(s) in it as printed ("-97"); two numbers for a range; none for a process name.
- unit: the unit as printed ("MHz", "dBm", "µm"); "" if none.
- conditions: the conditions printed with it ("at 1 MHz"), else "".
- where: the section or table name exactly as written in a === header of the paper text ("Sec. III", "Abstract",
  "TABLE II").
- quote: for a value in the text, the sentence that holds it, copied character for character from the paper text
  above (keep its hyphens and odd characters); for a value in a table, "<column header> | <row label> | <cell>"
  copied from that table. value_as_printed must appear in the quote.
- role, origin, variant: as above.
```

User: `Paper: "{title}"`, `Paper text:` `{paper_text}`, `{metric_list}`, then the L1 `Specifications` list.
**Reply:** L1's `labels` plus `added: [{metric, value_as_printed, numbers, unit, conditions, where, quote, role,
origin, variant}]` (role without `discard`). **Check:** each added item becomes an ordinary candidate
(`added_candidate()`) and goes through S9, S10 and S13 with the rules' candidates. The quote is the LLM's own,
so S13 can fail it (value not in the quote, or quote on no page): those count as invented.

## L4: read the whole PDF

Replaces all value finding (S6 table picking, S7 sentence scan, S8 table cells and the table rules) and S11;
only S9, S10, the design-variable step, S12 and S13 still run. Our reading of the PDF is used only for the
evidence check, and the design labels still come from the rules. Code:
`pdf_request()`, `pdf_task()`. Tested in X4 and X9 (Sonnet) and the "traceable" rescoring. The model reads the
PDF with Claude Code's `Read` tool, at most 8 turns. System = `TASK_TEXT` +

```
Read the whole paper with the Read tool (the PDF named in the user message), then list:
1. specs: every objective, constraint and test temperature of the proposed circuit that the paper states with a
   number (or, for the process, as text).
2. design_variables: every size or value of a component of the proposed circuit that the paper prints
   (transistor W/L, resistor, capacitor, inductor, bias current or voltage of a named element).
```

then `ROLE_TEXT` with the discard line as `- (leave out) anything else, ...`, then:

```
For each item:
- metric (specs only): one id from the metric list in the user message.
- component (design variables only): the component's name as printed ("M1", "Lg", "R3").
- value_as_printed: the value exactly as printed, copied from the quote.
- numbers: the number(s) in it as printed; two for a range, or W then L for a transistor size; none for a
  process name.
- unit: the unit as printed ("MHz", "dBm", "µm"); "" if none.
- conditions: the conditions printed with it ("at 1 MHz"), else "".
- where: where it is printed: "Abstract", "Sec. III" (the section number), or the table's label ("TABLE II").
- quote: the sentence or table row that holds it, copied character for character from the paper.
  value_as_printed must appear in the quote.
```

User: `The paper is the PDF file files/{hash}.pdf.` (name = hash of the PDF's bytes), `It reports these
designs: {labels}.` (multi-design papers only), then `{metric_list}`. **Reply:** `specs` (items as in L2) and
`design_variables` (`component` instead of metric and role). **Check:** every item goes through S9, S10 and
S13. The quotes are copied from the PDF as the model sees it, so S13 fails many (paraphrased, characters
changed, table cells joined); those count as invented. A weaker count, "values not in our text"
(`values_not_in_text()`), flags facts whose number appears nowhere in our PDF text or table OCR.

## X8: replace one block, cite a cell or a sentence

Two readers in [../experiments/llm_blocks.py](../experiments/llm_blocks.py), one call per table or per text unit
(the abstract or one section). Both prompts are `TASK_TEXT` + a reader-specific opening + `WHAT_TEXT` +
`ROLES_TEXT` (`ROLE_TEXT` with the discard line as `- (leave out of specs) anything else, ...` and the line
`(Component sizes and values are not specs: they go in design_variables.)`) + `ITEM_TEXT`:

```
1. specs: every value that is an objective, constraint or test temperature of the circuit this paper
   proposes (or, for the process, the process name).
2. design_variables: every size or value of a component of the proposed circuit (transistor W/L, resistor,
   capacitor, inductor, bias current or voltage of a named element). A line naming several components
   ("M1, M2") gives one item per component.
Leave out values of other designs (prior work, references, circuits the paper only compares with), numbers
from equations or examples, and anything that is not a property of the proposed circuit.

For each item:
- at: {at}
- metric (specs only): one id from the metric list in the user message.
- component (design variables only): the component's name as printed ("M1", "Lg", "R3").
- value_as_printed: the value exactly as printed there ("52.3 dB", "0.18-µm", "800/4").
- numbers: the number(s) of the value as printed ("-97"); two for a range, or W then L for a transistor size;
  none for a process name.
- unit: the unit as printed; when the value itself has none, the unit given in its row label, column header
  or caption ("dB", "µm"); "" if there is none.
- conditions: the conditions printed with it ("at 1 MHz"), else "".
- role, origin, variant: as defined above.
```

Every user message starts with `Paper: "{title}"`, `Abstract: {abstract}`, `The paper reports these designs:
{labels}.` (multi-design only) and `{metric_list}`. **Reply:** `specs` and `design_variables` as in L4, but with
`at` in place of `where` and `quote`: the code builds the quote from the cited cell or sentence, so no quote can
be invented. LLM facts keep the LLM's labels, rules facts the rules'; all go through S9, S10, S12, S13.

**Table reader (arm t).** Replaces S6 (pick this work's table columns or rows) and the table and device-size
rules. Tested in X8 arms t, tx, u, txl (tuning papers). Opening:

```
The user message shows one table of the paper, read by OCR. Every cell has an address r<row>c<column>;
c0 is the row label. A column or row counts as the proposed circuit's when it reports that circuit, whatever
it is called. From this table only, list:
```

`{at}` = `the address of the one cell that holds the value ("r3c2").` The user message adds the table:
`{label}: {caption}`, `header: c0: {h0} | c1: {h1} | ...`, one `r{i}: c0: {row label} | c1: {cell} | ...` line
per row, and `note:` lines. **Check:** the address must exist; every number of the value must be in the cited
row (W and L often sit in two cells); if the printed form is not in the cell, the cell becomes the value; the
quote is `<column header> | <row label> | <cell>`. Failures are dropped and counted.

**Sentence reader (arm x).** Replaces S7 (find number + unit + metric name in sentences). Tested in X8 arms x,
tx, u, txl (tuning papers) and X8 eval (arm x, test papers). Opening:

```
The user message gives the paper's title and abstract for context, then one part of the paper split into
numbered sentences. From the numbered sentences only, list:
```

`{at}` = `the number of the one sentence that states the value.` The user message adds `=== {locator} ===` and
`{sentences}`, one `[k] sentence` per line (S7's sentence split). **Check:** the sentence must exist, every
number of the value must be in it, and a value equal to the whole sentence is rejected; the quote is that
sentence. Failures are dropped and counted ("LLM facts dropped" in the X8 summaries).

## X7: the weak-key reader

Not a pipeline step: it asks whether an LLM can fill the fields the answer key is least sure of (the fields the
confident score drops, plus four unscored ones). Code: [../experiments/weak_keys.py](../experiments/weak_keys.py).
Tested in X7 (Haiku, Opus, tuning papers). User: `Paper: "{title}"`, `Paper text:`, `{paper_text}` (the C4
context). System = `TASK_TEXT` +

```
From the paper text in the user message, report these facts about the circuit this paper proposes (not prior work,
not a sub-block). Use only what the paper states; never infer or compute a value.
- supply: the supply voltage(s) the proposed circuit runs from (VDD, VCC, dual supplies).
- load_capacitance, load_resistance: the load the circuit drives in its reported results.
- source_impedance: the source or port impedance it is driven from or matched to.
- temperature: the temperature(s) at which the results were measured or simulated.
- corner: the process corner(s) named for the results ("TT", "SS and FF").
- analysis: the kinds of analysis or measurement behind the results, as ids from: dc, ac, tran, noise, pss
  (periodic steady state), sp (S-parameters).
- function: what the proposed circuit is for, in one short phrase.
- topology: the circuit's structure (stages, architecture), in one short phrase.
For each field:
- stated: false when the paper does not state it; then give "" and [] for the rest.
- value_as_printed: the value exactly as printed ("1.8 V", "±1 V", "25 °C", "0 to 70 °C"); for analysis the ids,
  comma-separated; for corner, function and topology a short phrase, copied from the paper where possible.
- numbers: the number(s) in the value as printed, without a sign symbol such as ±; two for a range; [] for text.
- unit: the unit as printed ("V", "pF", "kΩ", "°C"); "" for text.
- quote: the sentence that states it, copied character for character from the paper text; for a table,
  "<column header> | <row label> | <cell>" copied from that table. A printed value must appear in the quote.
```

**Reply:** the 9 fields, each `{stated, value_as_printed, numbers, unit, quote}`. **Check:** automatic only; no
person checked the values. A filled field is "grounded" when its quote is in the PDF text or our text (case,
spaces and line-break hyphens ignored; each part of a table quote), or else every number of its value is.
Numeric fields are compared with the answer key within 2% (S10's merge tolerance, not the scorer's 6-digit
rule): match, partial, differs, missed or no key. "Stable" = all 3 runs give the same value. X7 values are not
scored and do not enter any output file.
