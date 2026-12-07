# Worksheet reference

A script reads these worksheets. It only understands the names, values and units on this page.

## Six rules

1. **One row = one number, one unit, one part, one design.** Never put ` / ` or `;` in a Value cell.
2. **Copy the number exactly as printed.** Don't round it, convert units or calculate anything.
3. **Pick names, values and units from the lists below.** Everything else goes in Conditions or Notes.
4. **No number in the paper = no row.** Add a Section 9 row instead.
5. **Only what this paper states in its text or tables.** Nothing read off a plot, worked out, or from another paper.
6. **Every row has an Evidence ID** (`E1`, or `E3–E5` for several). Its quote is copied word for word.

Don't write the words `derived`, `disputed` or `ambiguous` in Conditions or Notes. The script reads them as flags.

## Fixes you will make most

| Before | After |
|---|---|
| Value `−6.7 / −8.8` | Two rows: `-6.7` and `-8.8` |
| Metric `STD / TW IIP3` | Two rows: `STD IIP3` and `TW IIP3` |
| Component `Cm1 / Cm2` or `M3a–M3e` | One row per part |
| Value `within 2` · `about 7` | `< 2` · `~7` |
| Value `Not stated` (Sections 3–7) | Delete the row; add a Section 9 row |
| Unit `as printed` · `ratio` · `dimensionless` | The real unit, or `—` if there is none |
| Unit `degrees` · `bits` · `MSPS` · `ohm` · `ppm/K` | `deg` · `bit` · `MS/s` · `Ω` · `ppm/°C` |
| Unit `µVrms` · `mVpp` · `pF each` | `µV` · `mV` · `pF`. Put `rms`, `peak-to-peak` or `each` in Conditions |
| Constraint `0.6-µm CMOS` | Two rows: `process` = `CMOS`, and `feature size` = `0.6` `µm` |
| Constraint `25 kΩ ∥ 120 pF load` | Two rows: `load resistance` `25` `kΩ`, and `load capacitance` `120` `pF` |
| Component `Input transformer windings` | The label printed on the schematic (`T1`). The description goes in Notes |
| Origin `fabricated` | `measured` |
| Temperature `0 to 100` | `Not stated`. Then in Other Conditions: `temperature sweep: 0 to 100 °C` |
| Quote `Table transcription: …` | `Row name | cell`, for example `Bandwidth | 860MHz` |

## Values

| Paper says | Write |
|---|---|
| A number | `38` · `-30` · `0.6` · `1.2e-3` |
| A range | `1.5 to 4.5` |
| less than, below, up to | `< 150` |
| more than, at least, above | `> -8.2` |
| about, roughly, ~ | `~2.0` |
| number ± spread | `0.550 ± 0.026` |
| transistor W/L | `20/0.35` (no spaces around the `/`), unit `µm` |
| a goal with no number (Section 3 only) | `minimize` or `maximize` |

## Units

A prefix is fine: `f p n µ m k M G T`. Write the unit in the Unit column only, never in Value.

- **Basic:** `V` `A` `W` `Hz` `F` `H` `Ω` `s` `m` `S`, with a prefix if needed (`mV` `µA` `MHz` `pF` `nH` `kΩ` `ns` `µm`)
- **Combined:** `V/µs` `mA/V` `nV/√Hz` `pA/√Hz` `mV/V` `mV/mA` `ppm/°C` `ppm/V` `MS/s` `kHz/V` `mm²`
- **Exactly as shown:** `dB` `dBm` `dBc` `dBc/Hz` `dBFS` `dBΩ` `V/V` `%` `LSB` `bit` `deg` `°C` `ppm`
- **No unit:** `—`

## Section by section

**0. Design Variant**
- One design: write one sentence, with no label.
- Several designs: write `LABEL: sentence.` for each one, for example `STD: standard LNA. TW: traveling-wave LNA.`
  - A label starts with a letter and has no spaces: `STD`, `TW`, `A`, `LDO1`.
- A row for one design starts with its label, then a space: `TW IIP3`, `A M1`. A row without a label applies to every design.
- Not separate designs: the same circuit tested two ways (with or without a capacitor, two loads), and circuits from other papers.

**1. Circuit Type**
- One of `op_amp` `ota` `ldo` `bandgap` `voltage_reference` `comparator` `lna` `pa` `mixer` `vco` `tia` `pga_vga` `filter` `adc` `dac` `pll` `other`.
- If the designs differ, write each label with its type: `A: ldo. B: bandgap.`

**2. Topology**
- Overall Architecture: one sentence naming the stages, for example `Two-stage Miller OTA with an NMOS input pair`.
- Schematic Reference: the one figure that shows the whole circuit, for example `Fig. 4`.
  - If there is no such figure, write `Not stated` and add the Section 9 row `topology: schematic`.

**3. Design Objectives and 7. Performance**
- Section 7 holds results the paper reports. Section 3 holds only targets the paper says it aims for. A reported result goes in 7 even if it meets a target.

| Column | Write |
|---|---|
| Metric | `[label ]` + a name from **Result names**. Example: `noise figure`, `TW IIP3` |
| Value | One value from **Values** |
| Unit | One unit from **Units** |
| Conditions | Short phrases separated by `;`. Example: `at 6 GHz; IOUT = 100 mA; worst case` |
| Origin (7 only) | `measured` or `simulated` |

- **One result printed several times** (best and average, or at two frequencies): one row each. Say what differs in Conditions.
- **A band and its width** ("22.1 GHz, from 51.6 to 73.7 GHz"): one row per printed number (`3-dB bandwidth 22.1 GHz` and `3-dB bandwidth 51.6 to 73.7 GHz`). Don't calculate the one that isn't printed.
- **Area:** only when an area is printed (`0.12 mm²`). Don't multiply the sides.

**4. Constraints**
- Use only these six names. Anything else that was fixed (output voltage, input voltage, load step) goes in Section 6, Other Conditions.

| Name | Value | Unit |
|---|---|---|
| `supply voltage` | `1.8` or `1.5 to 4.5` | `V` |
| `load capacitance` | `5` | `pF` (any F) |
| `load resistance` | `50` | `Ω` (any Ω) |
| `source impedance` | `50` | `Ω` |
| `process` | `CMOS` `SOI CMOS` `BiCMOS` `SiGe BiCMOS` `bipolar` `GaAs` `GaN` `InP` `other` | `—` |
| `feature size` | `0.18` | `µm` or `nm` |

- Words like "nominal" or "maximum rated" go in Conditions. Foundry and process details ("AMS", "four-metal") go in Notes.
- Skip properties nobody chose, such as threshold voltage or substrate resistivity.

**5. Design Variables**

| Column | Write |
|---|---|
| Variable | One of `transistor size`, `transistor width`, `capacitance`, `resistance`, `inductance`, `bias current`, `bias voltage`, or `other: <2–3 words>` |
| Component Ref. | The label printed in the paper: `M1`, `Mb1`, `Cm`, `Lg`, `R1`, `IB`. Exactly one part |
| Value / Unit | `transistor size` is `W/L` in `µm` or `nm`. Everything else is one value and one unit from the lists |

- **Parallel devices:** `2×(5.55/1.05)` becomes Variable `transistor size (2 in parallel)` with Value `5.55/1.05`.
- **Leave out:** ratios (`gm4/gm1 = 4`), equalities (`Cm2 = Cm1`), totals over several parts (`12 pF total`), and switch or mode settings.

**6. Simulation / Test Conditions**

| Field | Write |
|---|---|
| Source Type | `measured`, `simulated` or `both` |
| Temperature | A number only, in °C (`27`). "Room temperature" = `25`. If no temperature is given, write `Not stated` |
| Process Corner | `TT` `SS` `FF` `SF` `FS`, or `Not stated` |
| Analysis Type | Any of `dc` `ac` `tran` `noise` `pss` `sp`, separated by commas |
| Other Conditions | One per line: `name: value unit`. Example: `output voltage: 1.3 V` |

- Analysis type: `dc` = bias point or regulation · `ac` = frequency response or PSRR · `tran` = steps or settling · `pss` = oscillators or mixers · `sp` = S-parameters.

**8. Evidence Register**

| Column | Write |
|---|---|
| PDF Page | Page number in the PDF file, counting the first page as 1 (not the journal's printed page) |
| Section / Fig. / Table | One place: `Abstract`, `Sec. III`, `TABLE II`, `Fig. 4`, `Fig. 4 caption` |
| Original Quote | From text, one whole sentence exactly as printed. From a table, `Row name | cell` |

- If the same fact appears in two places, give it two Evidence IDs.

**9. Missing / Ambiguous Information**

| Column | Write |
|---|---|
| Field | `<section>: <item>`, one item per row. Sections are `objectives`, `constraints`, `design variables`, `test conditions` and `topology`. Example: `objectives: power`, `design variables: Cm1`, `test conditions: temperature` |
| Reason | `not_stated` (not given) · `ambiguous` (could mean two things) · `only_in_plot` (only on a graph) · `unsupported` (claimed but not shown) |

## Result names (Metric column, Sections 3 and 7)

Write the name as shown. Capital letters don't matter. Base units are in brackets, and any prefix is fine.
If nothing fits, write the closest plain name followed by `(not in list)`.

- **Gain:** dc gain (dB, V/V) · gain (dB, V/V) · power gain (dB) · maximum available gain (dB) · conversion gain (dB) · transimpedance gain (dBΩ, Ω) · vco gain (Hz/V) · gain range (dB) · gain error (dB, %) · transconductance (A/V)
- **Speed and frequency:** GBW (Hz) · 3-dB bandwidth (Hz) · fractional bandwidth (%) · cutoff frequency (Hz) · tuning range (Hz, %) · oscillation frequency (Hz) · slew rate (V/s) · settling time (s) · response time (s) · group delay (s) · group delay variation (s) · sample rate (Hz, S/s)
- **Power and current:** power (W) · supply current (A) · quiescent current (A) · current efficiency (%) · output current (A) · PAE (%) · drain efficiency (%)
- **Noise:** noise figure (dB) · minimum noise figure (dB) · input noise (V/√Hz, A/√Hz, V) · output noise (V/√Hz, V) · NEF (—) · phase noise (dBc/Hz)
- **Linearity and converters:** IIP3 (dBm) · OIP3 (dBm) · IIP2 (dBm) · IM3 (dB, dBc) · HD3 (dB, dBc) · input 1-dB compression point (dBm) · output P1dB (dBm) · PSAT (dBm) · output power (dBm, W) · EVM (dB, %) · THD (dB, %) · SNR (dB, dBc) · SNDR (dB, dBc) · SFDR (dB, dBc) · ENOB (bit) · DNL (LSB) · INL (LSB) · dynamic range (dB) · resolution (bit)
- **Matching and RF:** S11 (dB) · S22 (dB) · VSWR (—) · reverse isolation (dB) · stability factor (—) · input impedance (Ω) · stopband attenuation (dB) · crosstalk (dB)
- **Stability and accuracy:** phase margin (deg) · CMRR (dB) · PSRR (dB) · offset (V) · supply pushing (Hz/V, Hz) · line regulation (V/V, mV/V, %) · load regulation (V/A, mV/mA, %) · transient deviation (V) · dropout voltage (V) · reference voltage (V) · output variation (V, %, Hz) · temperature coefficient (ppm/°C) · supply dependence (V/V, ppm/V)
- **Ranges and size:** output swing (V) · input voltage range (V) · area (mm²)

## Before you tick "Values, units and classification checked"

- [ ] Several designs: each has a `LABEL:` in Section 0, and each of its rows starts with that label
- [ ] Circuit type is one word from the list
- [ ] No Value cell has ` / `, `;`, words, or `Not stated`
- [ ] Every Metric is a result name, and every constraint is one of the six
- [ ] Every Unit is spelled as in **Units**
- [ ] Process and feature size are two separate rows
- [ ] Every Component Ref. is one printed label
- [ ] Temperature is a number or `Not stated`. Origin is `measured` or `simulated`
- [ ] Every row has an Evidence ID, and every quote is exact with its PDF page
- [ ] Every Section 9 row has one item and one listed reason
