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

## Real-world budget and schedule structure (from the owner's field experience; generic, no real data)
Use this shape for synthetic data. Never copy real company names, field or well names, or real amounts.
- **Budget (CBS) is a unit-price bill of quantities**, hierarchical: chapter `1.` -> sub-chapter `1.1` -> line item `1.1.1`. Each line item has: description, unit, quantity, unit price, total = quantity x unit price.
- **Line items are mostly resources**, not activities: heavy equipment by the hour (motoniveladora 140 HP, retroexcavadora 75 HP 4x4, excavadora 155 HP, camion volqueta 12 m3, cisterna, vibrocompactador, camion hidrogrua 5 Tn), crews by the day (cuadrilla vial, cuadrilla topografia, ayudante adicional), materials by volume (capa base m3, material de relleno m3), transport by ton-km or m3-km, plus specialist items (soldadura, END, prueba hidrostatica) for pipeline work.
- Typical chapters for well-pad and flowline projects: 1. Actividades preliminares (movilizacion de equipos), 2. Mantenimiento de camino y planchada, 3. Obras civiles, 4. Tendido de linea / instalaciones mecanicas, 5. Pruebas y puesta en marcha, 6. Desmovilizacion y limpieza.
- **Matching rule (scope decision)**: each Cost_Item is assigned to exactly ONE Work_Package, and the UI shows the top-3 candidates with scores. In real projects one resource line (e.g. a motor grader) can serve several schedule activities (many-to-many); this is acknowledged as a known limitation and is OUT OF SCOPE for this version (no cost splitting across packages). Realistic semantic scores are often 0.4-0.65; the platform must show this honestly (score + band + manual reassignment), not hide it.
- **Calendarized budget -> S-curve**: each budget line is spread over the dates of its matched activities; summing daily gives cumulative planned value (BCWS). Actual progress comes from periodic site reports (daily/weekly).
- **Change orders** modify the baseline: BAC_current = BAC_original + approved change orders.

## Daily site report (RDO) structure (from the owner's field experience; generic, no real data)
Real progress is reported daily in an RDO ("Reporte Diario de Obra") signed by the contractor's site manager and the owner's inspector (fiscal). Typical blocks:
- Header: project, service order, contract, contractor, report number and date, planned start/finish, days elapsed, approved change orders count.
- Weather conditions (sun, cloud, rain, strong wind, no activity, rest day, holiday) and ambient temperature/humidity.
- Progress table per activity: weight of the activity, planned % and actual % (cumulative), and the weighted project total "planned vs actual" (this pair, day after day, is the S-curve).
- Photo record: photos with a one-line comment each.
- Delay justification: incident description, date, justified days (half days allowed), total justified days.
- Activity log: zone/activity + budget resource used (same names as the CBS lines: excavadora 155 HP, retroexcavadora 75 HP, camion volqueta 12 m3, capa base m3, transporte m3-km, ayudante adicional, laboratorista, cuadrilla topografica) + quantity and unit ("por recurso" in hours/days, "por volumen" in m3 or m3-km) + equipment daily-sheet number.
- Next-day planned activities; HSE incidents; comments from contractor and from the inspector; signatures.
Implication for the platform: actual cost (AC) is the valuation of executed quantities, i.e. sum of (reported resource quantity x unit price from the CBS line). Each RDO resource line is a natural CBS->WBS link (resource used on an activity).
Never store or display real person names, vehicle plates, contract numbers or field names in synthetic data.
