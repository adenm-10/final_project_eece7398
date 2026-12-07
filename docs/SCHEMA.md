# The design-task JSON, in plain English

One file per paper. The authoritative definition is [`partA/part_a.schema.json`](../partA/part_a.schema.json).
Pipeline output and the answer key use the same schema. Every key is always present (`null` or `[]` when empty).

| Key | What it holds |
|---|---|
| `source` | `paper_id`, `title`, `doi`, `year`. |
| `designs[]` | Each design in the paper: `variant` label, `role` (proposed / comparison / subcircuit), `description`, `circuit_type`, `function`, `topology_ref` (the schematic figure). |
| `objectives[]` | Performance results: `metric` as printed, `metric_id` from the [metric vocabulary](../partA/metric_vocabulary.csv), `operator`, `value`, `unit`, `raw` (printed text), `conditions`, `origin`, `status`, `evidence_ids`. |
| `constraints[]` | Fixed conditions: `parameter` (vdd, process, load_capacitance, …), `operator`, `value`, `unit`, `raw`, `status`, `evidence_ids`. |
| `design_variables[]` | Designer's knobs: `name`, `kind`, `component_ref` (M1, R2, …), `value`, `unit`, `raw`, `status`, `evidence_ids`. |
| `simulation_conditions` | `source_type` (measured / simulated / both), `corner`, `temperature_C`, `analysis`, `other`, `evidence_ids`. |
| `evidence[]` | `id`, `page`, `pages`, `locator` ("TABLE I", "Sec. III", "Fig. 5"), verbatim `quote`. |
| `missing_information[]` | Each gap: `field`, `reason`, `note`. |

## Allowed values

| Field | Values |
|---|---|
| `value` | a number, a range `{"min", "max"}`, or `null`; always in SI units (6.9 mA → 0.0069 A; dB, dBm and % are kept) |
| `operator` | `=`, `>=`, `<=`, `range`, `minimize`, `maximize`, or `null` |
| `status` | `stated`, `derived`, `ambiguous` (uncertain items are marked, never guessed) |
| `origin` | `measured`, `simulated`, `target_stated` |
| design `role` | `proposed`, `comparison`, `subcircuit` |
| design-variable `kind` | `transistor_W_L`, `bias_current`, `bias_voltage`, `resistance`, `capacitance`, `inductance`, `other` |
| missing `reason` | `not_stated`, `ambiguous`, `only_in_plot`, `unsupported` |
| `circuit_type` | `op_amp`, `ota`, `ldo`, `bandgap`, `voltage_reference`, `comparator`, `lna`, `pa`, `mixer`, `vco`, `tia`, `pga_vga`, `filter`, `adc`, `dac`, `pll`, `other` |

Optional keys: `approximate` and `tolerance` on values, `trace` (how the pipeline found the fact, for debugging),
`review` and `annotation` (answer key only). `outputs/simple/` prints each task in the handout's compact format.
