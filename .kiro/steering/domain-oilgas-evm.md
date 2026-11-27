---
inclusion: always
---

# Domain rules: O&G capital projects and EVM

## Vocabulary
- **CBS (Cost Breakdown Structure):** hierarchical list of cost items (e.g. "Soldadura tubería 8in API 5L", "Movimiento de tierras km 4"). Each item has an amount and a cost account code.
- **WBS (Work Breakdown Structure):** hierarchical list of work packages (e.g. "3.2 Tendido y soldadura de ducto"). Each package has planned dates, budget and physical progress (%).
- **Project types in the demo:** pipelines (ductos), flowlines (líneas de flujo), compressor plants (plantas compresoras), separation batteries (baterías de separación), well pads.
- Text is mostly Spanish with technical abbreviations (Sold., Mov., Inst., Tub., km, in, API 5L, ASME). Matching must handle Spanish, abbreviations and units.

## EVM formulas (compute in Python, never in the LLM)
- BAC = budget at completion (sum of package budgets)
- PV = planned value to the status date
- EV = earned value = Σ (package budget × physical % complete)
- AC = actual cost (sum of CBS items matched to the project/package)
- CV = EV − AC ; SV = EV − PV
- CPI = EV / AC ; SPI = EV / PV
- EAC = BAC / CPI ; ETC = EAC − AC ; VAC = BAC − EAC
- TCPI = (BAC − EV) / (BAC − AC)
Guard against division by zero (AC = 0 or PV = 0 → metric is undefined, show "n/d").

## State thresholds (initial values, editable in config)
| State | Rule |
| --- | --- |
| Alive (vivo) | CPI ≥ 0.95 and SPI ≥ 0.95 |
| Zombie | min(CPI, SPI) between 0.85 and 0.95 |
| Flatline | min(CPI, SPI) < 0.85, or EAC > 1.15 × BAC |
Keep thresholds in one config file so they can be tuned without touching logic.

## CBS→WBS matching rules
- Use multilingual sentence embeddings + cosine similarity.
- Return top-1 package and score for every CBS item.
- Confidence bands: ≥ 0.80 high, 0.60-0.80 review, < 0.60 unmatched (flag for manual assignment).
- Never silently drop an unmatched item; its cost still counts in AC at project level.

## Photo analysis rules
- The vision model describes visible progress (e.g. open trench without pipe, pipe laid, welds visible, backfill done) and estimates visible % for the related package.
- Flag a **discrepancy** when visible % is more than 15 points below reported %.
- Treat photo results as evidence, not as a replacement for reported progress.

## Diagnosis rules
- One short paragraph per project in management language, Spanish by default, English optional.
- Must cite: state, CPI, SPI, EAC vs BAC, the WBS package driving most of the variance, and any photo discrepancy.
- End with one concrete recommended action (e.g. audit contractor progress certificates on package 3.2).
- No numbers that were not provided in the input context.

## Progress report (parte de avance) rules
- Fields: date, project, WBS package, reported % complete (0-100, cannot go down without a comment), comment, optional photo.
- On save: the package % is updated, EVM is recomputed, and if a photo is attached the vision check runs and its result is stored with the report.
- Keep the history of reports; never overwrite a previous report.

## Site report (reporte de obra) rules
- One report per project and period, in Spanish, structured as: 1) Estado general (state + CPI/SPI/EAC vs BAC), 2) Avance por paquete (top 5 by variance), 3) Hallazgos de inspección (photo discrepancies), 4) Partidas sin asignar (unmatched CBS items), 5) Acciones recomendadas (max 3).
- Every number comes from computed data passed in context; the LLM only writes the text.
- Footer: "Generado con datos sintéticos" while in demo mode.
