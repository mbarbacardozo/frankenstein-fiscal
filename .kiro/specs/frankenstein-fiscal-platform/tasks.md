# Implementation Plan: Frankenstein Fiscal Platform

## Overview

Implementation language: Python (Streamlit, pandas, Plotly, sentence-transformers, boto3, pytest, Hypothesis), as fixed by the design.

The plan builds Tier 1 end to end first (tasks 1 to 10), stops at a Tier 1 checkpoint (task 11), then adds Tier 2 (tasks 12 to 15) and ends with a final checkpoint (task 16). Where the design differs from older requirement wording, the design wins: one private in-memory Data_Store per Streamlit session (Property 30), and a Diagnosis_Validator that checks only monetary amounts, percentages and CPI/SPI/TCPI, while allowing numbers that appear in WBS codes, package names and cost descriptions.

Revision note (owner decisions on the revised requirements, including Req 25 to 27 and the revised Req 1, 3, 4, 7, 11, 19, 21): the BOQ-shaped CBS, AC from weekly snapshots, the calendarized PV with a configurable distribution, Change_Orders by date (deductive allowed), the top-3 matching with accuracy metrics, the optional `scope_description` and the shared abbreviation normalizer invalidate the deliverables of several completed tasks (2.1, 2.2, 3.1, 4.1, 4.8, 5.1 and the tests 4.2, 4.3, 5.4). Those tasks keep their completed checkboxes. Each one has an explicit, not completed rework sub-task: 2.6, 2.7, 3.15, 4.14, 4.17, 5.5, 4.18, 4.19 and 5.6. Tests 4.9 and 4.10 stay valid because `band_for_score` is unchanged; only their fixtures change (inside 4.17). Parent tasks 4 and 5 are unchecked again because they now contain open rework sub-tasks.

Sequencing notes:
- Task 2.3 (Output_Cache photo checks) stays on hold until the credentials of the selected LLM_Provider are set (`GEMINI_API_KEY` for the default `gemini`, or the AWS keys once Bedrock is activated).
- `src/matching.py` is first built as pure logic (task 4). Persistence wiring comes after the per-session store exists (task 6.1).
- The dataset generator (task 2) sets project parameters by construction. The test that confirms the Alive/Zombie/Flatline counts (2.4) runs after the EVM engine exists.
- The output cache script is created in task 2.3 (photo checks and file schema). Its diagnosis section is filled in task 8.6 and its site report section in task 14.3.
- Each test sub-task writes its own test module under `tests/tier1/` or `tests/tier2/`, so test tasks do not collide on files.

## Tasks

- [x] 1. Project scaffolding and configuration
  - [x] 1.1 Create project structure, Threshold_Config and shared record types
    - Create `app/`, `app/pages/`, `src/`, `scripts/`, `tests/tier1/`, `tests/tier2/`, `data/synthetic/cache/`, `data/photos/`, `.streamlit/`
    - Write `src/config.py` with thresholds 0.95/0.85/1.15, band limits 0.80/0.60, discrepancy margin 15, Session_Rate_Limit, `MAX_SESSIONS`=20, `SESSION_TTL_SECONDS`=1800, `SESSION_DB_MODE`, Embedding_Model name, Bedrock provider and model ids, default Status_Date 2026-11-30
    - Write `src/models.py` with dataclasses for the project, work package, cost item, match, metrics and photo check records used across modules
    - Add `pytest.ini` (markers for tier1/tier2) and keep `data/app.db`, `.env` and `.streamlit/secrets.toml` in `.gitignore`
    - _Requirements: 9.7, 14.6, 16.3, 16.5, 19.6, 19.7_

  - [x] 1.2 Create shared Hypothesis strategies
    - Write `tests/strategies.py` with `percent()`, `money()`, `date_pair()`, `work_package()`, `cost_item()`, `project_inputs()`, `match_score()`
    - Register a Hypothesis profile with 100 examples and no network access
    - _Requirements: 17.2, 17.9_

  - [x] 1.3 Extend Threshold_Config and shared records for the revised requirements (follow-up to 1.1)
    - In `src/config.py` add `PV_DISTRIBUTION` ("linear" default), `TOP3_ACCURACY_TARGET` = 0.85 (never lowered), the `AbbreviationEntry` dataclass and the `ABBREVIATIONS` list (at least Sold., Mov., Inst., Tub., END with case-sensitive matching, Ing.), and `validate_abbreviations` that raises `ConfigError` naming an entry whose expansion contains an abbreviation of the list; call it at import
    - In `src/models.py` add `CbsRow` (code, parent_code, row_type, description, unit, quantity, unit_price, total, amount), `Candidate`, `ChangeOrderRecord` (negative `amount_usd` allowed), `SnapshotRecord`, and the optional `scope_description` (empty string when absent) on the work package record; extend `MatchRecord` with `candidates`
    - Keep existing completed code of 1.1 working; this task only adds fields and constants
    - _Requirements: 1.2, 1.20, 4.3, 4.10, 7.12, 25.1, 26.1, 27.2, 27.5_

  - [x] 1.4 Extend shared Hypothesis strategies (follow-up to 1.2)
    - Add to `tests/strategies.py`: `scope_description()` (blank and non-blank), `boq_hierarchy()` (chapters, sub-chapters and line items with consistent totals, plus a defect injector), `change_orders()` (additive, deductive, approved, pending, dates before and after the Status_Date), `snapshot_history()` (non-decreasing percent and cost, weekly dates), `pv_distribution()`, `abbreviation_text()`, `score_vector()`
    - _Requirements: 17.2, 17.15, 17.16, 17.17, 17.18_

- [ ] 2. Synthetic dataset generator and caches
  - [x] 2.1 Implement the Dataset_Generator and photo metadata handling
    - Write `scripts/generate_synthetic.py` with a fixed seed: 10 projects (pipelines, flowlines, compressor plants, separation batteries), WBS and CBS CSV files, USD amounts, Currency "USD", Status_Date 2026-11-30 stored with the dataset
    - Write Spanish Cost_Item descriptions with abbreviations ("Sold.", "Mov.", "Inst.", "Tub.") and a ground-truth mapping file
    - Choose project parameters so the portfolio has at least 2 Flatline, 3 Zombie and 1 Alive project
    - Read `data/photos/metadata.json`; stop with a clear message if it is missing or has no entry with project and `wbs_code`; set each linked package `percent_complete` to the entry's `reported_progress`, unchanged (project ids P01-P10 so P01, P03, P05, P07 match the metadata)
    - Add the Photo_Metadata_File with the required fields (file, source, license, ai_generated, project_id, wbs_code, visible_progress as the human expert ground truth, reported_progress as the synthetic contractor report, description) and a README note for adding at least one Demo_Photo manually
    - Use synthetic data only
    - _Requirements: 3.1, 3.2, 3.3, 3.4, 3.5, 3.6, 3.7, 3.8, 3.9, 3.10, 3.11, 3.12, 3.13_

  - [x] 2.2 Write the Embedding_Cache and match cache script
    - Write `scripts/generate_caches.py` that embeds Demo_Portfolio Cost_Items and Work_Package names with the Embedding_Model on CPU and writes embeddings and `matches.json` (one record per Cost_Item with Work_Package code, Match_Score and band) to `data/synthetic/cache/`
    - Read band limits from Threshold_Config
    - Call it from the end of the Dataset_Generator through an optional flag (Req 3.14)
    - _Requirements: 3.14, 4.11, 19.1, 19.6, 19.11_

  - [x] 2.3 Create the Output_Cache script skeleton and photo checks
    - ON HOLD: do not start until the LLM_Credentials of the selected provider are set in the environment or Streamlit secrets (the photo checks call the real vision model of that provider). No other task depends on it before the Tier 2 inspection page (12.4), which shows the cached checks
    - The `photo_checks` entries must include `provider` and `model_id` (see the PHOTO_CHECK data model); diagnoses and site reports record them too
    - Write `scripts/generate_output_cache.py` with sections `diagnoses`, `photo_checks`, `site_reports` and the JSON file layouts keyed by `project_id` (plus `wbs_code` for photo checks)
    - Implement the `photo_checks` section so that, for each Demo_Photo, it calls the real vision model (`llm.analyze_image`) and stores the real AI Visible_Progress, description, provider, model id and the discrepancy flag computed with `is_discrepancy(reported, AI value)`
    - Integrity rule: never copy `visible_progress` from the Photo_Metadata_File into the cache; the script records the model id with each entry
    - Label cached photo checks as "Synthetic demo scenario"
    - Leave `diagnoses` and `site_reports` to tasks 8.6 and 14.3
    - _Requirements: 13.1, 20.12, 20.14, 20.15_

  - [x] 2.4 Write unit tests for the dataset generator output
    - Test 10 projects, at least 2 Flatline, at least 3 Zombie, at least 1 Alive, with P03 Flatline, at 2026-11-30 using the EVM engine with BAC_current (approved Change_Orders dated on or before the Status_Date) and Threshold_Config
    - Test fixed output for a fixed seed, USD currency, Status_Date value, Spanish abbreviations present, ground truth covers every Cost_Item and maps each Work_Package to its Construction_Stage
    - Test that each photo-linked Work_Package `percent_complete` equals `reported_progress` in the metadata (no Discrepancy required for every photo) and that the metadata file is unchanged
    - Runs after the generator rework (2.6)
    - _Requirements: 17.7, 17.12, 3.4, 3.5, 3.7, 3.11, 3.12, 3.23, 3.25_

  - [x] 2.5 Write unit tests for the caches
    - Test exactly one match record per Demo_Portfolio Cost_Item in the Embedding_Cache, each with up to 3 candidates in descending order whose first entry is the top-1
    - Test that every cached band equals `band_for_score(score)`
    - Test that each photo check entry has an AI Visible_Progress that is present and within 0-100, carries the model id, and has a discrepancy flag equal to `is_discrepancy(reported, AI value, margin)`; do not assert equality with the metadata `visible_progress` (skipped while 2.3 is on hold)
    - The accuracy figures are tested in 2.9, not here
    - _Requirements: 17.11, 19.12, 4.3, 4.5, 20.12, 20.14_

  - [x] 2.6 Rework the Dataset_Generator for the revised requirements (rework of completed 2.1)
    - Task 2.1 stays marked complete; this task replaces its CBS, WBS, and ground-truth output in `scripts/generate_synthetic.py`
    - CBS as a BOQ hierarchy: chapters such as preliminary activities, road and pad maintenance, civil works, pipeline laying or mechanical installations, testing and commissioning, demobilization; resource lines (heavy equipment in hours, crews in days, materials in m3, transport in ton-km or m3-km) and, for pipelines and flowlines, welding, NDT and hydrostatic test lines; `total = quantity x unit_price`, chapter totals as the sum of children, sum of Cost_Item totals equal to BAC_original within 0.01 USD; Spanish descriptions with abbreviations
    - WBS with a non-empty `scope_description` for each package, realistic names, never renamed to raise a Match_Score
    - Dates precedence by Construction_Stage (Engineering, Procurement, Civil, Installation, Welding_NDT, Hydro_Test: start and finish non-decreasing, overlaps allowed, independent of code order); percent precedence at the Status_Date with the photo-linked values as fixed inputs; stop with a message naming project, package and rule when impossible
    - Weekly snapshots: 12 to 20 per package, 7 days apart, last dated on the Status_Date, non-decreasing percent and cost, last percent equal to `percent_complete` (photo-linked too), sum of last costs equal to the project AC
    - Change_Orders: `change_orders.csv` with at least one project with approved orders (one deductive with negative `amount_usd`, one dated after the Status_Date) and one project with pending orders, each referring to an existing `wbs_code`
    - Ground truth: Cost_Item to `wbs_code`, and `wbs_code` to Construction_Stage
    - Recompute states with the reworked EVM engine and BAC_current; keep at least 1 Alive, 3 Zombie, 2 Flatline and P03 Flatline; leave photo values and `data/photos/` unchanged
    - Write the files with the reworked `io.py` printers
    - _Requirements: 3.1, 3.4, 3.5, 3.6, 3.7, 3.15, 3.16, 3.17, 3.18, 3.19, 3.20, 3.21, 3.22, 3.23, 3.24, 3.25_

  - [x] 2.7 Rework the cache generation script (rework of completed 2.2)
    - Task 2.2 stays marked complete; this task rewrites `scripts/generate_caches.py`
    - Build embedding texts only with `package_embedding_text` (normalized name followed by normalized scope, name alone when the scope is empty) and `item_embedding_text`, the same functions the live Matcher calls; embed on CPU
    - Write `matches.json` with one record per Cost_Item (top-1 code, Match_Score, band, Top3_Candidates with scores), `embeddings.npz`, and `accuracy.json` (n, top1, top3, target, meets_target) computed by `compute_accuracy` against the ground truth
    - Rewrite the README block between `<!-- ACCURACY:START -->` and `<!-- ACCURACY:END -->` (create the markers at the end of the README when they do not exist) with the measured Top1 and Top3 and the 85 percent target
    - If Top3 is below 85 percent: print the shortfall and the measured values; first improve the generator Scope_Descriptions and the abbreviation list in `config.py` and rerun; never lower the target; if still below, keep the measured figures in the cache and README
    - _Requirements: 3.14, 4.2, 4.3, 4.10, 4.12, 4.13, 4.16, 4.17, 19.1, 19.13, 27.3_

  - [x] 2.8 Write unit tests for generated snapshots, Change_Orders and precedence
    - Per package: 12 to 20 snapshots, 7-day spacing, last date equals the Status_Date, non-decreasing percent and cost, last percent equals `percent_complete` (photo-linked included), sum of last costs equals the project AC
    - Planned-date precedence and percent precedence per Construction_Stage from the ground-truth stage file; at least one approved deductive Change_Order, one approved Change_Order dated after the Status_Date, one project with pending Change_Orders
    - _Requirements: 17.19, 3.18, 3.19, 3.21, 3.22_

  - [x] 2.9 Write the accuracy figures test
    - Recompute Top1 and Top3 with `compute_accuracy` from `matches.json` and the ground truth; assert equality with `accuracy.json` and with the README block; assert `TOP3_ACCURACY_TARGET` equals 0.85
    - When Top3 is below the target, mark the test `xfail` with the measured value in the reason; never lower the target; Top1 is asserted to be computed with no minimum
    - _Requirements: 17.14, 4.10, 4.12, 4.13, 4.17_

  - [x] 2.10 Rework the cache script and `AccuracyReport` for name-only accuracy (follow-up to completed 2.2, 2.7 and 4.17)
    - Tasks 2.2, 2.7 and 4.17 stay marked complete; this task edits `scripts/generate_caches.py` and `src/matching.py`
    - Extend `AccuracyReport` with `name_only_top1`, `name_only_top3` and `name_only_meets_target`, and `compute_accuracy(matches, ground_truth, name_only_matches)`; the name-only matches use `package_embedding_text(name, None)`
    - In `scripts/generate_caches.py` match every Cost_Item a second time against name-only package texts, write the four figures to `accuracy.json` (existing keys unchanged) and print the name-only shortfall next to the main one
    - Extend the README block between `<!-- ACCURACY:START -->` and `<!-- ACCURACY:END -->` with two labeled pairs: name plus scope, and name only, with the 85 percent Top3 target beside both
    - Do not edit data, Work_Package names, Scope_Descriptions or the abbreviation list to raise either pair; regenerate the cache and keep the measured figures
    - _Requirements: 4.19, 4.20, 4.21, 19.14, 4.13_

  - [x] 2.11 Rework the accuracy figures test for name-only figures (follow-up to 2.9)
    - New module `tests/tier1/test_accuracy_name_only.py`; recompute name-only Top1 and Top3 from the ground truth with the normalized name only; assert equality with `accuracy.json` and the README block; assert `TOP3_ACCURACY_TARGET` equals 0.85
    - Mark `xfail` with the measured value when the name-only Top3 is below the target; never lower the target
    - _Requirements: 17.25, 4.19, 4.20, 4.21_

- [ ] 3. EVM engine with required tests
  - [x] 3.1 Implement project and package metrics in `src/evm.py`
    - Pure, typed functions: `compute_package_metrics`, `compute_project_metrics` with BAC, PV (linear, clamped 0 to 1), EV, AC (matched per package, unmatched in project AC), CV, SV, CPI, SPI, EAC, ETC, VAC, TCPI
    - Return `None` for every Undefined_Metric and never raise on zero denominators
    - Raise `ValueError` naming the field for negative amounts or percent outside 0 to 100
    - _Requirements: 7.1, 7.2, 7.3, 7.4, 7.5, 7.6, 7.7, 8.1, 8.2, 8.3, 8.4, 8.7, 8.8_

  - [x] 3.2 Implement classification and variance selection in `src/evm.py`
    - `classify_state` using min(CPI, SPI), single defined value fallback, Undetermined when both undefined, EAC > 1.15 x BAC is Flatline, thresholds read from Threshold_Config
    - `main_variance_driver` and `top_k_by_variance` by absolute CV
    - _Requirements: 9.1, 9.2, 9.3, 9.4, 9.5, 9.6, 9.7, 9.8, 11.3, 23.5_

  - [x] 3.3 Write unit tests for every EVM function
    - Hand-computed expected values for each metric, each Undefined_Metric case, invalid input errors, `main_variance_driver` and `top_k_by_variance`
    - Written against the reworked engine (3.15): AC taken from the latest snapshot, BAC_current at the Status_Date, a deductive and a future-dated Change_Order, `compute_weekly_series` (3.16) values for a small project
    - _Requirements: 7.8, 8.1, 8.2, 8.3, 8.4, 8.7, 17.1, 25.6, 26.5_

  - [x] 3.4 Write unit tests for threshold boundaries
    - Test min(CPI, SPI) at 0.95 and 0.85 and EAC at exactly 1.15 x BAC, and a changed Threshold_Config value
    - _Requirements: 9.8, 9.12_

  - [x] 3.5 Write property test for EVM algebraic identities
    - **Property 12: EVM algebraic identities**
    - **Validates: Requirements 7.9**

  - [x] 3.6 Write property test for EV aggregation
    - **Property 13: EV aggregation**
    - **Validates: Requirements 7.10, 7.11**

  - [x] 3.7 Write property test for zero denominators
    - **Property 14: No crash on zero denominators**
    - **Validates: Requirements 8.1, 8.2, 8.3, 8.4, 8.8**

  - [x] 3.8 Write property test for classification totality and idempotence
    - **Property 16: Classification totality and idempotence**
    - **Validates: Requirements 9.9, 9.11**

  - [x] 3.9 Write property test for classification monotonicity
    - **Property 17: Classification monotonicity**
    - **Validates: Requirements 9.10**

  - [ ]* 3.10 Write property test for invalid input rejection
    - **Property 15: Invalid numeric input is rejected with a named field**
    - **Validates: Requirements 8.7**

  - [ ]* 3.11 Write property test for top-k variance selection
    - **Property 19: Top-k variance driver selection**
    - **Validates: Requirements 11.3, 23.5**

  - [ ]* 3.12 Write property test for budget split consistency
    - **Property 20: Budget split consistency**
    - **Validates: Requirements 11.4**

  - [x] 3.13 Implement the calendarized PV module `src/pv.py`
    - Pure functions: `cdf` for `linear`, `front_loaded` (1-(1-t)^2), `back_loaded` (t^2), `s_curve` (3t^2-2t^3); `fraction_at` (0 before the interval, F(k/N) inside, 1 after); `spread_amount` (daily amounts that sum to the total within 0.01 USD, either sign); `project_pv` (matched totals per package over package dates, Unmatched totals over the project duration, approved Change_Order amounts added in full as a step on the Change_Order date, never multiplied by `fraction_at` and never spread, so `PV(d)` is the calendarized budget PV plus the sum of approved amounts dated on or before d); `pv_series` (daily cumulative PV)
    - Read `PV_DISTRIBUTION` from Threshold_Config; no I/O
    - _Requirements: 7.6, 7.12, 7.13, 7.14, 7.16, 7.17, 7.18, 5.7_

  - [x] 3.14 Implement Change_Order budget functions in `src/evm.py`
    - `bac_current(bac_original, change_orders, on)` and `current_budget(package, change_orders, on)`: only approved orders with `date` on or before `on`; negative amounts allowed; pending and later-dated orders ignored
    - Return `BAC_current` equal to `BAC_original` when there are no Change_Orders
    - _Requirements: 25.6, 25.7, 25.8, 7.18_

  - [x] 3.15 Rework project and package metrics in `src/evm.py` (rework of completed 3.1)
    - Task 3.1 stays marked complete; this task replaces its PV and AC logic and signatures
    - AC of a package is the `actual_cost_usd` of its latest snapshot at or before the Status_Date (0 without one, so CPI is undefined); project AC is the sum
    - BAC is BAC_current at the Status_Date; package budget is the current budget at the Status_Date; EV uses current budgets; PV comes from `pv.project_pv` including Unmatched Cost_Items over the project duration; Chapter_Rows contribute nothing
    - Extend `ProjectMetrics` with `bac_original`, `approved_total` (may be negative), `pending_total` and `pv_unmatched`; keep `None` for Undefined_Metrics and the `ValueError` rules (Change_Order amounts are the only signed input)
    - _Requirements: 7.1, 7.2, 7.3, 7.4, 7.5, 7.6, 7.13, 7.14, 7.17, 7.18, 8.1, 8.2, 8.3, 8.4, 8.7, 8.8, 25.6, 25.7, 26.6_

  - [x] 3.16 Implement the weekly series in `src/evm.py`
    - `compute_weekly_series` returns, for each snapshot date of a project, BAC_current at that date, PV, EV, AC, CPI and SPI, using each package's latest snapshot on or before the date (0 percent and 0 USD without one) and its current budget at that date
    - Return an empty list for a project with no snapshots, with AC 0 at the Status_Date
    - _Requirements: 26.5, 26.6, 26.9, 26.10_

  - [x] 3.17 Write unit tests for PV spreading and the Change_Order step
    - Hand-computed: a 10-day line of 1000 USD gives 100 per day under `linear`; cumulative values at day 5 are 500, 750, 250 and 500 for `linear`, `front_loaded`, `back_loaded` and `s_curve`; a 500 USD Change_Order dated on day 5 of a 10-day package steps PV by the full 500 USD on that date (not 500 x F(5/10)) and stays in PV afterwards; a deductive order of -200 USD steps PV down by 200 on its date; an Unmatched item spreads over the project duration; a Chapter_Row adds nothing
    - Approved order dated after the Status_Date and a pending order leave the Status_Date metrics unchanged
    - _Requirements: 7.12, 7.13, 7.18, 17.17, 17.21_

  - [x] 3.18 Write property test for PV distribution conservation
    - **Property 34: PV distribution conservation**
    - **Validates: Requirements 7.12, 7.16**

  - [x] 3.19 Write property test for PV Change_Order steps, monotonicity without deductive orders and convergence
    - **Property 35: Cumulative PV steps with Change_Orders and converges to BAC_current**
    - Assert `PV(d2) - PV(d1) >= sum of deductive approved amounts dated in (d1, d2]` (monotonic non-decreasing only when no deductive order), PV(d) equals calendarized PV plus approved amounts dated on or before d, and PV equals BAC_current on and after the latest planned finish
    - **Validates: Requirements 7.14, 7.15, 7.17**

  - [x] 3.20 Write property test for BAC_current by date
    - **Property 36: BAC_current by date**
    - **Validates: Requirements 25.6, 25.8, 25.11**

  - [x] 3.21 Write property test for ineffective Change_Orders
    - **Property 37: Ineffective Change_Orders leave Status_Date metrics unchanged**
    - **Validates: Requirements 7.18, 25.7, 25.11**

  - [ ]* 3.22 Write property test for weekly series consistency
    - **Property 40: Weekly series consistency**
    - **Validates: Requirements 26.5, 26.9, 26.10**

- [ ] 4. File I/O and semantic matching
  - [x] 4.1 Implement Schema_Validator, File_Parser and File_Printer in `src/io.py`
    - `validate_wbs`, `validate_cbs` (known project ids), `parse_wbs_file`, `parse_cbs_file` for CSV and .xlsx, `print_wbs`, `print_cbs`
    - Return the complete error list with row, column and message; reject non-CSV/.xlsx files with a message naming accepted formats
    - _Requirements: 1.1, 1.2, 1.3, 1.4, 1.5, 1.6, 1.7, 1.8, 1.10, 1.12_

  - [x] 4.2 Write property test for parse-print round trip
    - **Property 6: Parse-print round trip**
    - **Validates: Requirements 1.9, 1.10, 1.11**

  - [x] 4.3 Write unit tests for the Schema_Validator
    - One test per error type: missing column, wrong type, out-of-range, date order, unknown project id, wrong file format
    - _Requirements: 1.4, 1.6, 1.7, 1.8, 1.12, 17.6_

  - [ ]* 4.4 Write property test for numeric range acceptance
    - **Property 2: Numeric range acceptance**
    - **Validates: Requirements 1.5**

  - [ ]* 4.5 Write property test for date-order rejection
    - **Property 3: Date-order rejection**
    - **Validates: Requirements 1.6**

  - [ ]* 4.6 Write property test for malformed-row error shape
    - **Property 4: Malformed-row error shape**
    - **Validates: Requirements 1.7**

  - [ ]* 4.7 Write property test for unknown project_id detection
    - **Property 5: Unknown project_id detection**
    - **Validates: Requirements 1.8**

  - [x] 4.8 Implement matching core in `src/matching.py`
    - `band_for_score` from Threshold_Config; cosine top-1 matcher over in-memory records; one `MatchRecord` per Cost_Item; no packages means all Unmatched; manual matches preserved
    - Lazy `st.cache_resource` Embedding_Model loader on CPU, imported only on the live path
    - Cache path reads the Embedding_Cache without importing `sentence_transformers`, and marks matching pending when a cache entry is missing
    - Model load failure returns a pending state instead of raising
    - _Requirements: 4.2, 4.3, 4.5, 4.8, 4.9, 4.11, 5.1, 5.2, 5.3, 5.4, 6.4, 19.2, 19.4, 19.5, 19.6, 19.8, 19.9_

  - [x] 4.9 Write unit tests for Confidence_Band limits
    - Test scores 0.80, 0.7999, 0.60, 0.5999, 0 and 1
    - _Requirements: 5.1, 5.2, 5.3, 17.5_

  - [x] 4.10 Write property test for confidence band boundaries
    - **Property 9: Confidence band boundaries**
    - **Validates: Requirements 5.1, 5.2, 5.3, 5.4**

  - [ ]* 4.11 Write property test for matcher totality and shape
    - **Property 7: Matcher totality and shape**
    - Covers one record per Cost_Item, no record for Chapter_Rows, Top3_Candidates in descending order with the top-1 first
    - **Validates: Requirements 4.3, 4.4, 4.5, 4.18**

  - [ ]* 4.12 Write property test for no packages means all unmatched
    - **Property 8: No packages means all unmatched**
    - **Validates: Requirements 4.9**

  - [ ]* 4.13 Write property test for manual reassignment surviving re-matching
    - **Property 10: Manual reassignment survives re-matching**
    - **Validates: Requirements 6.3, 6.4, 6.5, 6.7**

  - [x] 4.14 Rework the Schema_Validator, File_Parser and File_Printer for the BOQ and optional scope (rework of completed 4.1)
    - Task 4.1 stays marked complete; this task reworks `src/io.py` for WBS and CBS
    - WBS: required columns `project_id`, `wbs_code`, `wbs_name`, `budget`, `planned_start`, `planned_finish`, `percent_complete`; `scope_description` optional (absent column or empty value accepted and stored as empty text, older WBS files stay valid); `print_wbs` always writes the column
    - CBS: columns `project_id`, `code`, `description`, `unit`, `quantity`, `unit_price`, `total`, optional `amount`; `validate_cbs_hierarchy` for code form (`N.`, `N.N`, `N.N.N`), unique codes, existing parents, empty `unit`, `quantity` and `unit_price` for Chapter_Rows, non-empty `unit`, `quantity` greater than 0 and a `unit_price` for Cost_Items, `total = quantity x unit_price` within 0.01 USD, chapter total equal to the sum of its direct children within 0.01 USD, `amount` absent or equal to `total`; each error lists the row, the stated total and the expected total
    - `parse_cbs_file` returns Chapter_Rows and Cost_Items; `print_cbs` writes the columns in the fixed order with each Chapter_Row before its children and floats printed with `repr`
    - Keep the CSV and .xlsx handling, the full error list and the format message of the completed version
    - _Requirements: 1.1, 1.2, 1.3, 1.4, 1.5, 1.7, 1.9, 1.10, 1.11, 1.14, 1.15, 1.16, 1.17, 1.18, 1.19, 1.20, 1.21_

  - [x] 4.15 Implement Change_Order and Snapshot validation, parsing and printing in `src/io.py`
    - `validate_change_orders`: `status` in approved or pending, numeric `amount_usd` of either sign, valid `date`, unique `co_id` per project, known `project_id` and `wbs_code`, and rejection when a package original budget plus its approved Change_Orders (all dates) is below 0
    - `validate_snapshots`: `actual_percent` 0 to 100, `actual_cost_usd` at least 0, valid `snapshot_date`, known `project_id` and `wbs_code`, unique (`wbs_code`, `snapshot_date`), and latest `actual_percent` equal to the package `percent_complete` (error lists `wbs_code`, both values and date)
    - `parse_change_order_file`, `print_change_orders`, `parse_snapshot_file`, `print_snapshots` for CSV and .xlsx
    - _Requirements: 25.1, 25.2, 25.3, 25.4, 25.12, 25.13, 26.1, 26.2, 26.3_

  - [x] 4.16 Implement the Abbreviation_Normalizer in `src/normalizer.py`
    - `normalize(text, entries=config.ABBREVIATIONS)`: one compiled alternation, longest abbreviation first, whole-token boundaries `(?<!\w)` and `(?!\w)`, per-entry case sensitivity, single pass, whitespace collapsed; stored text is never modified
    - Expand at least "Sold." to "soldadura", "Mov." to "movimiento", "Inst." to "instalacion", "Tub." to "tuberia", "END" to "ensayos no destructivos", "Ing." to "ingenieria"
    - _Requirements: 27.1, 27.2, 27.4, 27.5, 27.6_

  - [x] 4.17 Rework matching core for top-3 candidates, text composition and accuracy (rework of completed 4.8)
    - Task 4.8 stays marked complete; this task reworks `src/matching.py`
    - `package_embedding_text(name, scope)` (normalized name followed by normalized scope, name alone when the scope is blank) and `item_embedding_text(description)`, both through the normalizer; the only functions that build embedding input
    - `MatchRecord` carries `candidates` (Top3_Candidates with scores, descending, top-1 first); `top_candidates`; each Cost_Item gets exactly one package, Chapter_Rows are skipped; manual matches preserved
    - `compute_accuracy(matches, ground_truth)` returning `AccuracyReport` (n, top1, top3, target from config, meets_target)
    - Cache path reads candidates from `matches.json` without importing `sentence_transformers`; update the fixtures of tests 4.9 and 4.10 (band limits and Property 9 stay valid because `band_for_score` is unchanged)
    - _Requirements: 4.2, 4.3, 4.4, 4.5, 4.12, 4.15, 4.18, 5.1, 5.2, 5.3, 5.4, 19.2, 19.13, 27.3, 27.7_

  - [x] 4.18 Rework the parse-print round trip test for BOQ hierarchies and optional scope (rework of completed 4.2)
    - Task 4.2 stays marked complete; write the extended test in a new module under `tests/tier1/` so the completed test file is not edited
    - **Property 6: Parse-print round trip**, over WBS records with and without `scope_description` and CBS hierarchies with Chapter_Rows, `unit`, `quantity` and `unit_price`
    - **Validates: Requirements 1.9, 1.10, 1.11, 1.19, 1.20, 1.21**

  - [x] 4.19 Rework the Schema_Validator unit tests (rework of completed 4.3)
    - Task 4.3 stays marked complete; in a new test module under `tests/tier1/`, add tests for each BOQ rule (code form, duplicate code, missing parent, Cost_Item total, chapter sum, `amount` conflict, chapter and item field rules), WBS without `scope_description` (column absent and value empty), Change_Order rules (negative amount accepted, bad status, duplicate `co_id`, unknown `wbs_code`, negative resulting budget) and Snapshot rules (range, duplicate date, last-percent consistency)
    - _Requirements: 1.14, 1.15, 1.16, 1.17, 1.18, 1.20, 17.6, 17.16, 25.2, 25.3, 25.12, 25.13, 26.2, 26.3_

  - [x] 4.20 Write property test for normalizer idempotence
    - **Property 31: Abbreviation normalizer idempotence**
    - **Validates: Requirements 27.1, 27.6**

  - [x] 4.21 Write test that the cache script and the live Matcher use the same normalizer
    - Spy on `src.normalizer.normalize`; assert that the text building of `scripts/generate_caches.py` and of the live Matcher go through `package_embedding_text` and `item_embedding_text` and call the same function object
    - _Requirements: 17.15, 19.13, 27.3_

  - [x] 4.22 Write property test for Change_Order round trip
    - **Property 38: Change_Order round trip**
    - **Validates: Requirements 25.4, 25.5, 25.12**

  - [ ]* 4.23 Write property test for BOQ hierarchy validation
    - **Property 41: BOQ hierarchy validation**
    - **Validates: Requirements 1.14, 1.15, 1.16, 1.17, 1.18**

  - [ ]* 4.24 Write property test for embedding text composition
    - **Property 32: Embedding text composition**
    - **Validates: Requirements 4.2, 19.13, 27.3, 27.4, 27.7**

  - [ ]* 4.25 Write property test for top-3 candidates and accuracy ordering
    - **Property 33: Top-3 candidates and accuracy ordering**
    - **Validates: Requirements 4.3, 4.12, 4.18**

  - [x] 4.26 Write test that a WBS file without `scope_description` is accepted and matched on the name alone
    - Upload a WBS fixture without the column; assert acceptance, empty stored scope and an embedding text equal to the normalized name
    - _Requirements: 1.20, 17.21, 27.7_

  - [x] 4.27 Implement the budget-total check in `src/io.py`
    - `check_budget_totals(cbs_rows, packages, tolerance=0.01)` returns one `BudgetTotalWarning` (project id, CBS_Total, WBS_Total, difference CBS_Total minus WBS_Total) per project whose totals differ by more than 0.01 USD; CBS_Total sums Cost_Item totals only (Chapter_Rows excluded); pure, never raises, never blocks a write
    - _Requirements: 1.22, 1.23_

  - [x] 4.28 Write unit tests for the budget-total check
    - Difference of 0.02 USD warns with both totals and the signed difference; differences of 0.00 and 0.01 USD give no warning; a project with a CBS larger and one with a CBS smaller than the WBS; Chapter_Row totals are not double counted; storage still happens when a warning is returned
    - _Requirements: 1.22, 1.23, 17.17_

  - [x] 4.29 Rework `src/io.py` for ISO_Date validation (follow-up to completed 4.1, 4.14 and 4.15)
    - Tasks 4.1, 4.14 and 4.15 stay marked complete; this task edits `src/io.py` only
    - Add `parse_iso_date(value, row, column)`: a text value is accepted only if it matches `YYYY-MM-DD` and is a real calendar date; `datetime`, `date` and `Timestamp` values from .xlsx Native_Date_Cells are accepted and stored as ISO text; never use locale or `dateutil` day/month inference
    - Read every date column as raw text (CSV `dtype=str`; .xlsx without automatic date conversion of text cells) in `parse_wbs_file`, `parse_change_order_file` and `parse_snapshot_file`
    - Apply it in `validate_wbs` (`planned_start`, `planned_finish`), `validate_change_orders` (`date`) and `validate_snapshots` (`snapshot_date`), and to any other date column; each error names the row, the column and the expected format `YYYY-MM-DD` (for example "3/11/25")
    - Run the `planned_finish` before `planned_start` check only on rows whose two dates parsed; make the printers write dates with `isoformat()`; confirm the demo CSV files in `data/synthetic/` still load
    - _Requirements: 1.24, 1.25, 1.26, 1.27, 1.28, 1.6, 25.2, 25.14, 26.2, 26.11_

  - [x] 4.30 Add the duplicate-code rules to `src/io.py` (follow-up to completed 4.14)
    - In `validate_cbs_hierarchy` make explicit that Cost_Item `code` is unique per project: report each duplicated `code` with the project id and all row numbers, not only the first repeat
    - In `validate_wbs` reject a repeated `wbs_code` within a project with the same error shape; accept the same code in different projects
    - _Requirements: 1.14, 1.29, 1.30, 1.31_

  - [x] 4.31 Write unit tests for ISO_Date validation
    - New module `tests/tier1/test_io_iso_dates.py` (completed test files are not edited)
    - For each date column of the WBS_File, Change_Order_File and Snapshot_File: valid `2026-11-30`, "3/11/25", "03-11-2025", `2026-02-30`, and an .xlsx Native_Date_Cell; assert that each error holds the row, the column and `YYYY-MM-DD`, and that no day/month order is inferred
    - _Requirements: 1.24, 1.25, 1.26, 1.27, 1.28, 17.22, 25.14, 26.11_

  - [ ]* 4.32 Write property test for ISO_Date validation
    - New module `tests/tier1/test_io_iso_dates_property.py`
    - **Property 42: ISO_Date validation**
    - **Validates: Requirements 1.24, 1.25, 1.26, 1.28, 25.14, 26.11**

  - [x] 4.33 Write unit tests for duplicate-code rules
    - New module `tests/tier1/test_io_duplicates.py`: duplicated Cost_Item `code` in one project, duplicated `wbs_code` in one project, the same code in two projects (accepted), error text lists the duplicated codes and the row numbers
    - _Requirements: 1.29, 1.30, 1.31, 17.24_

  - [ ]* 4.34 Write property test for duplicate codes within a project
    - **Property 43: Duplicate codes within a project**
    - **Validates: Requirements 1.29, 1.30, 1.31**

- [x] 5. Per-session Data_Store
  - [x] 5.1 Implement `src/db.py` with SessionStore and SessionRegistry
    - `init_schema` for projects, work packages, cost items, matches, progress reports and photo checks
    - `get_store`, `close_store`, `evict_expired` with `MAX_SESSIONS` and idle TTL, LRU eviction, in-memory default and optional temp-file mode with cleanup at process start
    - Data access functions that all take a `SessionStore`, and `run_in_transaction` holding `store.lock` with rollback on error
    - `load_demo_bundle` (read-only, loaded once per process) and `seed_demo` (replace demo rows, keep non-demo rows, one transaction)
    - No module-level connection and no stored absolute paths
    - _Requirements: 1.9, 2.5, 14.1, 14.2, 14.3, 14.4, 14.5, 16.7, 19.10_

  - [x] 5.2 Implement `current_store()` in `app/session.py`
    - Create and keep a `uuid4` session id in `st.session_state`
    - When a store was lost (TTL, LRU, restart), return a new empty store and flag it so pages show the friendly "session expired, load the demo portfolio or upload again" message
    - _Requirements: 14.2, 15.9, 15.11_

  - [x] 5.3 Write property test for session isolation
    - **Property 30: Session isolation**
    - **Validates: Requirements 14.3, 14.4**

  - [x] 5.4 Write unit tests for the session registry and Data_Store
    - Schema creation on first access, rollback keeps earlier data, TTL eviction closes the store and a new access returns an empty store, registry never exceeds `MAX_SESSIONS`, two sessions that load the demo and reassign in one leave the other unchanged
    - _Requirements: 14.2, 14.4, 14.5, 19.10_

  - [x] 5.5 Rework the Data_Store schema and access functions (rework of completed 5.1)
    - Task 5.1 stays marked complete; this task reworks `src/db.py`
    - `init_schema`: `CBS_ROW` (Chapter_Rows and Cost_Items with `row_type`, `parent_code`), `MATCH` plus `MATCH_CANDIDATE` (rank 1 to 3), `CHANGE_ORDER` (unique per project and `co_id`, signed `amount_usd`), `WEEKLY_SNAPSHOT` (unique per project, `wbs_code` and date), optional `scope_description` on `WORK_PACKAGE`, `model_id` on `PHOTO_CHECK`
    - Access functions: `upsert_cbs_rows`, `get_cbs_rows`, `get_cost_items` (items only), `save_matches` with candidates, `save_change_orders`, `get_change_orders`, `save_snapshots`, `append_snapshot`, `get_snapshots`; no update or delete function for Weekly_Snapshots
    - `load_demo_bundle` and `seed_demo` also carry Change_Orders, Weekly_Snapshots, candidates and `accuracy.json`; replace demo rows, keep non-demo rows, one transaction
    - Keep per-session isolation, `run_in_transaction` and the absence of stored absolute paths
    - _Requirements: 1.9, 2.2, 2.5, 14.1, 14.2, 14.3, 14.5, 25.4, 26.4_

  - [x] 5.6 Rework the session and Data_Store unit tests for the new schema (rework of completed 5.4)
    - Task 5.4 stays marked complete; add tests in a new module for: schema contains the new tables on first access, rollback of a failed multi-table write including Change_Orders and snapshots, no function can update or delete a Weekly_Snapshot, demo seeding copies CBS rows, candidates, Change_Orders and snapshots, a second Session stays unchanged after these writes (extends the check of property 30)
    - _Requirements: 14.1, 14.2, 14.4, 14.5, 26.4_

- [ ] 6. Demo load, upload page and match page
  - [x] 6.1 Wire matching persistence and manual reassignment
    - In `src/matching.py`, add `run_matching(store, project_id, use_cache)` that reads records from `db.py`, runs the core matcher and saves results in one transaction
    - Add `reassign_match(store, cost_item_id, wbs_code)`: reject a Work_Package of another project, set `manual=True` on success
    - _Requirements: 4.1, 4.4, 6.1, 6.2, 6.3, 6.5, 6.6_

  - [x] 6.2 Implement the demo loader in `src/demo.py`
    - `load_demo_portfolio(store)`: copy the 10 projects with their WBS, CBS rows, Change_Orders and Weekly_Snapshots, the Embedding_Cache matches with Top3_Candidates, the accuracy figures and Status_Date 2026-11-30 into the session store, replace demo records and keep non-demo records, activate Demo_Mode for demo projects, never load the Embedding_Model
    - Return clear messages when `data/synthetic/` is missing (point to `python scripts/generate_synthetic.py`) or a Demo_Photo or metadata entry is missing (load the rest)
    - _Requirements: 2.2, 2.3, 2.4, 2.5, 2.6, 2.7, 2.8, 13.2, 13.3, 19.2, 19.3_

  - [x] 6.3 Build `app/pages/1_Project_Upload.py`
    - WBS and CBS upload, validation error list, "All amounts in USD" text next to the schema, a single "Load demo portfolio" action, progress indicator while matching, count per Confidence_Band, pending-matching message when the model fails to load, message when a project has no Work_Packages
    - Use only `src/` functions and `current_store()`
    - _Requirements: 1.4, 1.7, 1.12, 1.13, 2.1, 4.6, 4.7, 4.8, 4.9_
  - [x] 6.12 Offer downloadable sample WBS and CBS files on the upload page (follow-up to 6.3)
    - New `src/samples.py` with `sample_wbs_csv()` and `sample_cbs_csv()` (one synthetic project `SAMPLE-01`, written by `io.print_wbs` and `io.print_cbs`, CBS_Total equal to WBS_Total); two `st.download_button` widgets on `app/pages/1_Project_Upload.py` before the uploaders
    - _Requirements: 1.32, 1.33, 1.34_
  - [x] 6.13 Write unit tests for the Sample_Files (follow-up to 6.12)
    - Both files parse and pass the Schema_Validator, the `project_id` is not a Demo_Portfolio id, no budget-total warning, ingestion into a fresh store succeeds, the output is deterministic
    - _Requirements: 1.32, 1.33, 1.34_

  - [x] 6.4 Build `app/pages/2_Semantic_Match.py`
    - Table with description, assigned package, Match_Score and band, filters by band and project, reassignment control limited to packages of the same project, manual flag display, visible Unmatched list, retry-matching action
    - _Requirements: 4.8, 5.5, 5.6, 5.7, 6.1, 6.2, 6.5, 6.6_

  - [x] 6.5 Write test that loading the demo does not load the Embedding_Model
    - Load the Demo_Portfolio and assert `sentence_transformers` is not imported and the model loader was not called
    - _Requirements: 2.3, 17.10, 19.3_

  - [ ]* 6.6 Write property test for validation preceding storage
    - **Property 1: Validation precedes storage**
    - **Validates: Requirements 1.4**

  - [ ]* 6.7 Write property test for cross-project reassignment rejection
    - **Property 11: Cross-project reassignment is rejected**
    - **Validates: Requirements 6.6**

  - [ ]* 6.8 Write property test for the Embedding_Model load state machine
    - **Property 23: Embedding_Model load state machine**
    - Use a mocked loader so no weights are downloaded
    - **Validates: Requirements 19.2, 19.3, 19.4, 19.5**

  - [x] 6.9 Extend the upload page for the BOQ, Change_Order and Snapshot files
    - In `app/pages/1_Project_Upload.py` show the BOQ schema (hierarchy, `unit`, `quantity`, `unit_price`, `total`) and the optional `scope_description`, with "All amounts in USD"
    - Add upload of `change_orders.csv` and a Snapshot_File with the full error lists from `validate_change_orders` and `validate_snapshots` (negative `amount_usd` accepted), stored through `db.py` only after validation
    - Run matching after the CBS upload with the progress indicator and show the count per Confidence_Band
    - After each WBS or CBS store, call `check_budget_totals` (4.27) and show a non-blocking `st.warning` per project with the CBS_Total, the WBS_Total and the difference in USD; the upload is not rejected
    - _Requirements: 1.4, 1.7, 1.13, 1.20, 1.22, 1.23, 4.6, 4.7, 25.1, 25.2, 25.3, 25.4, 26.1, 26.2, 26.3_

  - [x] 6.10 Extend the Match page with Top3_Candidates, accuracy and reassignment of low-confidence lines
    - In `app/pages/2_Semantic_Match.py` add the Top3_Candidates with scores to each row and list Review and Unmatched Cost_Items for manual reassignment
    - The reassignment control offers the Top3_Candidates first, then the other packages of the same project; a Cost_Item always keeps exactly one package; reject packages of another project; the PV of the item respreads over the chosen package dates because PV is derived on read
    - Add `accuracy_panel` showing the measured Top1 and Top3 with the 85 percent target while Demo_Mode is active, whether or not the target is met
    - _Requirements: 4.12, 4.14, 4.17, 4.18, 5.5, 5.8, 6.1, 6.5, 6.6, 6.7, 6.8_

  - [x] 6.11 Show name-only accuracy in the Match page accuracy panel (follow-up to 6.10)
    - In `app/pages/2_Semantic_Match.py` extend `accuracy_panel` to show the name-only Top1 and Top3 read from `accuracy.json` next to the name-plus-scope figures, each pair labeled with its text composition (EN and ES strings) and the 85 percent target beside both Top3 values, whether or not the target is met
    - _Requirements: 4.19, 4.20, 15.5_

- [ ] 7. Dashboard and project detail view
  - [x] 7.1 Create shared UI helpers in `app/ui_helpers.py`
    - `format_metric` ("n/d" for `None`, "USD" label for monetary values), Project_State colors and labels, `sort_by_severity` (Flatline, Zombie, Alive, Undetermined; ascending min(CPI, SPI) inside a state)
    - _Requirements: 8.5, 10.2, 10.8, 11.7, 15.3_

  - [x] 7.2 Build the Dashboard in `app/Home.py`
    - KPI cards for Alive, Zombie and Flatline, severity-ordered project list with name, type, state, CPI, SPI, EAC and BAC, Status_Date, selection opens the detail view, empty state with link to the upload page
    - Metrics recomputed from the session store on every render
    - _Requirements: 10.1, 10.2, 10.3, 10.4, 10.5, 10.6, 10.7, 10.8, 18.4_

  - [x] 7.3 Build `app/pages/3_EVM_Control.py` (detail view)
    - Project metrics, package table (budget, percent, PV, EV, AC, CPI, SPI), main variance driver, BAC_original split into the matched amount and the Unmatched amount
    - Leave clearly marked slots for the S_Curve chart and Change_Order list (wired in 7.7) and for the diagnosis (wired in 8.5)
    - _Requirements: 11.1, 11.2, 11.3, 11.4, 11.7_

  - [ ]* 7.4 Write property test for dashboard severity ordering
    - **Property 18: Dashboard severity ordering**
    - **Validates: Requirements 10.2**

  - [ ]* 7.5 Write unit tests for UI helpers
    - `format_metric` for `None`, zero and monetary values; empty-state condition
    - _Requirements: 8.5, 10.6, 10.8_
  - [x] 7.9 Add the Home "Load demo portfolio" button and project type labels (follow-up to 7.2)
    - `app/ui_helpers.py`: `PROJECT_TYPE_LABELS` and `project_type_label`; use it in the Dashboard table (and in the detail page header when 7.3 is built)
    - `app/Home.py`: when the session has no projects, a primary "Load demo portfolio" button calls `demo.load_demo_portfolio(store)` and reruns; hidden when projects exist; the upload-page link stays
    - _Requirements: 2.9, 2.10, 10.6, 10.9, 11.9_
  - [x] 7.10 Write unit tests for type labels and the Home empty state (follow-up to 7.9)
    - Known identifiers map to the labels of the glossary, an unknown identifier is humanized, no raw identifier with an underscore is produced for the 4 demo types; the empty-state button condition is true only for an empty store
    - _Requirements: 2.9, 2.10, 10.9, 11.9_

  - [x] 7.6 Implement the S_Curve figure and Change_Order table helpers in `app/charts.py`
    - `build_s_curve_figure(series, status_date, bac_steps)`: Plotly lines for daily PV, EV and AC at snapshot dates, a vertical Status_Date marker, BAC_current as a step line changing on each approved Change_Order date, y-axis titled "USD"
    - `change_order_table(...)`: rows with `co_id`, `wbs_code`, `description`, `amount_usd`, `status`, `date` and a flag ("in effect", "not yet in effect" for approved orders after the Status_Date, "not counted" for pending), plus BAC_original, BAC_current, Approved_Total and Pending_Total
    - Return a message key instead of a figure when the project has fewer than 2 snapshot dates
    - _Requirements: 11.5, 11.7, 11.8, 25.9, 26.7, 26.8_

  - [x] 7.7 Wire the S_Curve and Change_Order list into the detail page
    - In `app/pages/3_EVM_Control.py` fill the chart and Change_Order slots from `compute_weekly_series`, `pv_series` and `change_order_table`; show the message that tells the user to upload a Snapshot_File or save Progress_Reports when there are fewer than 2 snapshot dates
    - _Requirements: 11.5, 11.8, 25.9, 26.7, 26.8_

  - [ ]* 7.8 Write unit tests for the S_Curve figure and Change_Order table
    - BAC step on each approved date, Status_Date marker present, "USD" axis title, flags for in-effect, future-dated and pending orders, fewer-than-2-dates message
    - _Requirements: 11.5, 11.8, 26.7, 26.8_

- [ ] 8. Diagnosis, LLM client and validator
  - [x] 8.1 Implement `src/llm.py` with the Bedrock provider
    - `generate_text` and `analyze_image` through the boto3 `bedrock-runtime` Converse API; provider and model ids from Threshold_Config
    - Credentials only from environment variables or `st.secrets`; message for missing credentials; `LLMAuthError` with a sanitized message (no key values or raw error text)
    - Session_Rate_Limit counter per session
    - _Requirements: 12.10, 12.11, 13.5, 16.1, 16.2, 16.4, 16.7_

  - [x] 8.2 Implement `src/diagnosis.py`
    - `build_context` (drops Undefined_Metrics; includes allowed identifier numbers from WBS codes, package names and cost descriptions)
    - `extract_checked_numbers` limited to monetary amounts, percentages and CPI/SPI/TCPI; `validate_numbers` with rounding to displayed precision; `template_diagnosis`
    - `generate_diagnosis`: Output_Cache in Demo_Mode, otherwise LLM, validate, retry once, fall back to the template; never writes to the Data_Store
    - Prompt requires quoting only given numbers, ending with one action, in the selected language
    - _Requirements: 8.6, 12.1, 12.2, 12.3, 12.4, 12.5, 12.6, 12.7, 12.9, 13.2, 13.6_

  - [x] 8.3 Write unit tests for the Diagnosis_Validator
    - One passing and one failing text; WBS codes like 3.2, kilometers and pipe sizes are ignored; identifier numbers from the context are allowed
    - _Requirements: 12.5, 12.6, 17.8_

  - [x] 8.4 Write property test for diagnosis number fidelity
    - **Property 21: Diagnosis number fidelity**
    - **Validates: Requirements 12.5**

  - [x] 8.5 Wire the diagnosis into `app/pages/3_EVM_Control.py`
    - Show the diagnosis, the "Precomputed demo output" label for cached content, "Regenerate" with the Session_Rate_Limit message, missing-credentials and authorization messages, template fallback with a retry-later message
    - _Requirements: 11.6, 12.1, 12.7, 12.8, 13.2, 13.4, 13.5, 13.6, 13.8, 16.4, 16.7_

  - [ ] 8.6 Fill the `diagnoses` section of the Output_Cache script and generate it
    - Record `provider` and `model_id` with every cached diagnosis
    - Produce Spanish and English diagnoses for the 10 Demo_Portfolio projects, validated with the Diagnosis_Validator, and write `diagnoses.json`
    - _Requirements: 13.1, 13.7_

  - [ ]* 8.7 Write unit tests for the LLM client and diagnosis flow with mocked Bedrock and Gemini clients
    - Missing credentials message, sanitized authorization error, rate limit stops live calls, Demo_Mode makes zero provider calls, retry then template fallback, for both providers
    - _Requirements: 12.6, 12.7, 13.5, 13.7, 16.4, 16.7_

  - [x] 8.8 Add BAC and Change_Order totals to the diagnosis context
    - In `src/diagnosis.py` extend `build_context` with BAC_current, BAC_original, Approved_Total (possibly negative) and Pending_Total as money values computed by `evm.py`; the prompt and `template_diagnosis` use them; the validator compares money by absolute value so a deductive total written as a reduction matches
    - Rerun the diagnosis section of the Output_Cache script (8.6) after this change
    - _Requirements: 12.2, 12.5, 25.10_

  - [x] 8.9 Write unit tests for the diagnosis context with Change_Order totals
    - Approved_Total and Pending_Total present in the context as computed values; a text that quotes them passes; a text that quotes a different Change_Order amount fails; a negative Approved_Total passes when written as an absolute amount
    - _Requirements: 12.2, 12.5, 12.6, 17.8, 25.10_

  - [x] 8.10 Make the LLM_Client provider-agnostic (rework of completed 8.1)
    - Task 8.1 stays marked complete; this task reworks `src/llm.py` and `src/config.py`
    - Config: `LLM_PROVIDER` default `gemini`, accepted `bedrock` and `gemini`; `BEDROCK_REGION_DEFAULT` `us-east-2`; `GEMINI_TEXT_MODEL_ID` and `GEMINI_VISION_MODEL_ID` set to a multimodal Flash model; keep the Bedrock ids (`amazon.nova-lite-v1:0`)
    - `src/llm.py`: select the provider from `LLM_PROVIDER` (environment or Streamlit secrets, then config); `LLMConfigError` for an unknown value; Bedrock adapter (Converse, `AWS_REGION` default `us-east-2`) and Gemini adapter (`google-genai`, `GEMINI_API_KEY` from environment or Streamlit secrets, lazy import); same `generate_text` and `analyze_image` signatures, one shared rate-limit counter, one shared vision parser, sanitized errors for both, credentials never logged
    - `LLMVisionResult` gains `provider`; text results expose `last_call_info()` with provider and model id for the Output_Cache
    - Add `google-genai` to `requirements.txt`; update `.env.example` (`LLM_PROVIDER`, `GEMINI_API_KEY`, AWS variables)
    - The Diagnosis_Validator is not changed
    - _Requirements: 12.10, 12.11, 12.12, 12.13, 12.14, 13.5, 16.1, 16.2, 16.4, 16.7, 16.11_
  - [x] 8.11 Write unit tests for both providers with mocked clients (follow-up to 8.10)
    - Provider selection (default `gemini`, `bedrock` by variable, unknown value rejected), missing credentials per provider, sanitized authorization and generic errors per provider with a secret value in the raw text, shared rate limit across providers, vision parsing for both, model id and provider returned, region default `us-east-2`, no credential value in any exception text; no network and no SDK client created
    - _Requirements: 12.12, 12.13, 12.14, 16.1, 16.7, 16.11, 17.9_
  - [x] 8.12 Record provider and model in the Output_Cache entries (follow-up to 8.10)
    - In `scripts/generate_output_cache.py` (skeleton from 2.3) and the loader in `src/db.py`/`src/demo.py`, every cached diagnosis, photo check and site report keeps `provider` and `model_id`; the UI shows them next to the "Precomputed demo output" label
    - _Requirements: 13.9, 20.12, 20.14_
- [ ] 9. Theme, i18n, Fiscal_Fantasma and friendly errors
  - [x] 9.1 Apply the Fiscal_Fantasma visual design
    - Write `app/theme.py` with the frozen `PALETTE` (near-black charcoal background, dark purple card surface, subtle purple glowing border, pumpkin orange accent, toxic green, amber and crimson state colors), `apply()` that injects the CSS (rounded cards, spacing, readable font stack, orange primary button, styled sidebar, card, avatar and footer classes) and `plotly_template()` built from the Palette
    - Write `.streamlit/config.toml` (dark base theme from the same values, `showSidebarNavigation = false`); make `ui_helpers.STATE_COLORS` read from `PALETTE`; apply the template and the series styling and labels (PV, EV, AC legend names and direct end labels, "USD" axis) in `app/charts.py`
    - Unit tests: WCAG contrast of text, muted text and each state color against the card surface and background is at least 4.5:1; every color in `config.toml` comes from `PALETTE`; the S_Curve figure has the traces PV, EV, AC and BAC with distinct colors and dashes and the y-axis title "USD"
    - _Requirements: 15.1, 15.3, 30.1, 30.2, 30.3, 30.4, 30.6, 30.7_

  - [x] 9.2 Implement `src/i18n.py` and `app/chrome.py`
    - `STRINGS` with English and Spanish for every key (nav, tips, profile, board, footer, roles, messages), `t(key, lang)` with English default, and the EN/ES toggle in the sidebar in session state (default `"en"` for every new session)
    - `NAV_ITEMS` for the seven pages with English labels Dashboard, Project Upload, Semantic Match, EVM Control, Visual Inspection, Progress Report, Site Report (Spanish labels as in Requirement 28.5) and Material icons; `chrome.sidebar(lang)` draws the icon menu with `st.page_link`, skips pages whose file does not exist and falls back to a plain label when a link cannot be resolved
    - Rename the page files to English (`1_Project_Upload.py`, `2_Semantic_Match.py`, `3_EVM_Control.py`) and update every reference and test that uses the old names
    - `fiscal_fantasma(page_key, lang)` one-line Ghost_Tip, `friendly_error(exc, lang)` that logs internally and shows a humorous message with a next step and no stack trace, empty-state helper, `page_setup(page_key)` (page config, theme, sidebar, ghost tip)
    - `demo_label(lang)` helper that renders the "Synthetic demo scenario" label, with an i18n key in English and Spanish
    - _Requirements: 15.2, 15.4, 15.5, 15.6, 15.7, 15.8, 15.9, 15.10, 15.11, 15.12, 28.1, 28.2, 28.3, 28.4, 28.5, 28.6, 28.7_

  - [x] 9.3 Apply the theme, i18n, ghost and error wrapper to the Tier 1 pages
    - Update `Home.py` and pages 1, 2 and 3 to use `t()`, `chrome.page_setup`, `fiscal_fantasma`, the language toggle, and the page-level `friendly_error` wrapper; every visible string (titles, buttons, table headers, messages, chart labels) comes from the i18n_Dictionary and is English by default
    - Keep Spanish synthetic descriptions unchanged
    - Show the "Synthetic demo scenario" label on pages that display Demo_Portfolio data while Demo_Mode is active
    - _Requirements: 15.2, 15.5, 15.6, 15.8, 15.10, 15.11, 15.12, 28.2, 30.8_

  - [ ]* 9.4 Write property test for i18n completeness and selection
    - **Property 22: i18n completeness and selection**
    - **Validates: Requirements 15.6, 15.7**

  - [ ]* 9.5 Write unit tests for friendly errors and empty states
    - No stack trace in the message, next step text present, empty-state text for Dashboard and match page
    - _Requirements: 15.9, 15.10, 15.11_

  - [x] 9.6 Add the Session_Profile
    - `src/profile.py` (pure): `ROLES`, `Profile`, `GUEST`, `validate_profile`, `initials`, `reported_by`; i18n keys for the profile card, roles and header text in English and Spanish
    - `chrome.profile_gate(lang)` (Dashboard only): profile card with name, Role select, "Continue" and "Skip as Guest" (one click, name "Guest"), field-level errors; `chrome.header(lang)` on every page with the initials avatar (name escaped with `html.escape`), "Welcome back, <name>", Role label and "Change profile"; `chrome.current_profile()` returns the session profile or Guest and never blocks other pages
    - Profile only in `st.session_state`; nothing written to files, logs, cookies or the LLM prompt; update the existing page tests to start with a profile set where the Dashboard is opened
    - Unit tests: validation (empty, 31 characters, control characters, missing Role, valid), initials ("Ana Maria Lopez" gives "AM", "guest" gives "G", one word, extra spaces), `reported_by(None)`, escaping of `<b>x</b>`, skip sets Guest with one click (AppTest), "Welcome back, <name>" in the header, the profile never appears in the Data_Store of a new session
    - _Requirements: 29.1, 29.2, 29.3, 29.4, 29.5, 29.6, 29.7, 29.8, 29.9_

  - [x] 9.7 Build the Portfolio_Board on the Dashboard
    - `PortfolioRow.ev`; pure `ui_helpers.progress_fraction(ev, bac)` and `ui_helpers.board_columns(rows)`; `chrome.project_card(row)` with name, Project_Type_Label, progress bar (EV / BAC_current), CPI, SPI, EAC (`n/d` for undefined) and a "View details" button that stores `selected_project` and opens `pages/3_EVM_Control.py`
    - `Home.py`: three columns Alive, Zombie, Flatline with counts, an "Undetermined" group below when needed, then the sortable Table_View under the heading "Table view" built from the same rows; keep the empty state and the "Load demo portfolio" button
    - Unit tests: `progress_fraction` (None cases, clamping, exact value), `board_columns` (each row once, severity order), the demo portfolio shows 10 cards in the right columns, "View details" selects the project, the Table_View has the same states as the board
    - _Requirements: 10.1, 10.2, 10.3, 10.4, 10.6, 10.9, 10.10, 10.11_

  - [x] 9.8 Add Ghost_Tips and the footer
    - One short Ghost_Tip per page in English and Spanish (at most 140 characters, no digits); `chrome.footer(lang)` with "Built with Kiro" and `config.LICENSE_NAME` ("AGPL-3.0") on every page, "Hecho con Kiro" in Spanish
    - Unit tests: every `tip.*` key exists in both languages, is at most 140 characters and has no digit; the footer text is present on the Dashboard and on pages 1, 2 and 3 in both languages; `config.LICENSE_NAME` matches the first line of `LICENSE`
    - _Requirements: 31.1, 31.2, 31.3, 31.4, 15.2_

  - [x] 9.9 Add plain-words metric tooltips (spec change)
    - `ui.metric_help(name, lang, full_value)` and `ui.state_help` in `app/ui_helpers.py`, strings `help.*` in `src/i18n.py` (EN and ES), thresholds read from `src/config.py`; used on the metrics of pages 1, 2 and 3, the Dashboard table columns, board column heads and card stats
    - Unit tests in `tests/tier1/test_metric_help.py`: every metric, state, band and Top-3 tooltip exists in both languages, holds its formula, uses the config thresholds and keeps the full money value
    - _Requirements: 31.5_
  - [ ] 9.10 Add the physical-progress chart and view selector (spec change, Requirement 32)
    - `src/progress_series.py` (pure percent series and gap), `detail.build_series_data` extended to the planned finish with BAC_current by date, `charts.build_percent_figure`, `chrome.progress_chart` used by pages 3 and 6; i18n keys EN/ES for views, tooltips, caption, legend and gap callout
    - Unit tests: planned reaches 100 at the planned finish, actual stops at the Status_Date, actual = EV / BAC (never AC), gap sign and label, labels with one decimal, y-axis 0..100, legend names, no AC in the figure; Demo_Portfolio check that the actual curve separates from the planned one according to SPI (report mismatches, never change project parameters)
    - _Requirements: 32.1, 32.2, 32.3, 32.4, 32.5, 32.6, 32.7, 32.8_
  - [ ] 9.11 Add the Fiscal_Fantasma mascot and the "Ask Fiscal Fantasma" help panel (spec change, Requirement 33)
    - `app/mascot.py` original inline SVG in Palette colors, shown beside the ghost tip and in empty states; `src/glossary.py` and `chrome.help_panel` (sidebar expander) with the EN/ES glossary reusing the `help.*` tooltip keys, plus `help.s_curve` and `help.physical_progress`
    - Unit tests: glossary completeness in EN and ES (every listed term, non-empty, reuses `help.*`), SVG has a title, no hex outside the Palette, no Kiro reference; the panel and the mascot render on every page (AppTest)
    - _Requirements: 33.1, 33.2, 33.3, 33.4, 33.5_
- [ ] 10. Deployment, secrets and memory limits
  - [x] 10.1 Prepare Streamlit Community Cloud deployment files and docs
    - `requirements.txt` with a CPU-only PyTorch build and all dependencies, `.env.example` with placeholders for `LLM_PROVIDER`, `GEMINI_API_KEY`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_REGION`
    - README sections for entry point `app/Home.py`, secrets in Streamlit secrets, the Gemini key, the IAM user limited to `bedrock:InvokeModel`, how to switch `LLM_PROVIDER`, regenerating caches, and the memory strategy (demo never loads the Embedding_Model)
    - Confirm `sentence_transformers` and `torch` imports occur only on the live matching path
    - _Requirements: 16.3, 16.6, 18.1, 18.3, 19.7, 19.11_

  - [x] 10.2 Write repository checks
    - Tests that no credential patterns appear in tracked source, that `data/app.db`, `.env` and `.streamlit/secrets.toml` are git-ignored, that `.env.example` and `requirements.txt` (CPU torch) exist, and that no absolute local paths are committed
    - A test that `pytest -q` needs no network or credentials by running the Tier 1 suite with credentials unset and sockets blocked
    - _Requirements: 14.6, 16.2, 16.3, 16.7, 17.9, 19.7_

  - [ ]* 10.3 Write a memory smoke test for the demo path
    - Load the demo portfolio and render Dashboard data paths, assert resident memory stays below 1 GB and the Embedding_Model is not loaded
    - _Requirements: 18.5, 19.10_

  - [x] 10.4 README accuracy section and honest reporting
    - Add the README block between `<!-- ACCURACY:START -->` and `<!-- ACCURACY:END -->` (rewritten by `scripts/generate_caches.py`) with the measured Top1_Accuracy, the measured Top3_Accuracy, the 85 percent Top3 target and the date of the last cache run
    - Document the shortfall procedure: improve the synthetic Scope_Descriptions and the abbreviation list, rerun the cache script, never lower the target, and keep the real measured figures in the README and on the Match page when the target is still not met
    - Document the optional `scope_description`, the Change_Order and Snapshot file schemas (negative `amount_usd` allowed), the BAC_current by date rule and the rule that an approved Change_Order counts in full as a step in PV and BAC on its date
    - Add a "Known limitations" section: one Work_Package per Cost_Item with the top-3 candidates shown for review; many-to-many assignment (one resource line serving several activities) is out of scope and no cost is split across packages; realistic semantic scores of 0.4 to 0.65 are shown honestly with score, band and manual reassignment (assumption A10)
    - _Requirements: 4.10, 4.13, 4.16, 4.17, 4.18, 1.20, 25.1, 26.1_

- [ ] 11. Tier 1 checkpoint
  - Ensure all tests pass, ask the user if questions arise. Tier 1 must work end to end (load demo, Dashboard, detail view, diagnosis from cache) before Tier 2 starts.

- [ ] 12. Visual inspection (Tier 2)
  - [x] 12.1 Extend `src/db.py` with progress report and photo check functions
    - `save_progress_report` (append-only), `list_progress_reports`, `save_photo_check`, `get_photo_checks`, `mark_photo_check_pending`, all taking a `SessionStore`
    - No update or delete function for Progress_Reports
    - _Requirements: 20.3, 21.4, 22.1, 22.2, 22.5_

  - [x] 12.2 Implement `src/vision.py`
    - `is_discrepancy` using the Threshold_Config margin, `analyze_photo` through `llm.analyze_image` or the Output_Cache in Demo_Mode, discard missing or out-of-range Visible_Progress, store result without changing percent complete or costs
    - Keep the photo and return a retry message on unsupported format or LLM failure
    - _Requirements: 20.2, 20.3, 20.4, 20.5, 20.6, 20.8, 20.9, 20.10, 20.11_

  - [x] 12.3 Write property test for the discrepancy rule
    - **Property 24: Discrepancy rule**
    - **Validates: Requirements 20.4, 20.5, 20.13**

  - [x] 12.4 Build `app/pages/4_Visual_Inspection.py`
    - Photo and Work_Package selection, analysis action, result with reported percent, AI Visible_Progress shown next to the human ground-truth `visible_progress` from the Photo_Metadata_File, difference and Discrepancy flag computed from the AI value, evidence-only wording
    - Show the "Synthetic demo scenario" label on demo photo checks
    - _Requirements: 20.1, 20.2, 20.7, 20.8, 20.9, 20.10, 20.11, 20.12, 20.15_

  - [x] 12.5 Pass photo Discrepancy into the diagnosis on the detail page
    - Update `app/pages/3_EVM_Control.py` and `build_context` call so the latest `DiscrepancyInfo` is included in the diagnosis context
    - _Requirements: 12.2, 20.7_

  - [ ]* 12.6 Write unit tests for the inspection flow with a mocked LLM
    - Out-of-range result discarded, unsupported format keeps photo, Demo_Mode uses cache, percent complete unchanged after analysis
    - _Requirements: 20.8, 20.9, 20.10, 20.11_

- [ ] 13. Progress report form and report history (Tier 2)
  - [x] 13.1 Implement `src/progress.py`
    - Pure predicates for field validation (names the bad field), percent range, decrease requires a non-blank comment, Work_Package filter by project
    - `submit_progress_report`: one transaction that appends the report and updates the package percent; EVM is recomputed on read; runs the photo check when a photo is attached and marks it pending on failure while keeping the report
    - Record `reported_by` and `reported_role` from the Session_Profile (Guest when none) in each Progress_Report; `src/profile.py` supplies the values
    - _Requirements: 21.3, 21.4, 21.5, 21.6, 21.7, 21.8, 21.9, 21.10, 21.14, 22.1, 22.2_

  - [x] 13.2 Build `app/pages/5_Progress_Report.py`
    - Single-column form (date, project, Work_Package, percent, comment, optional photo) usable at 360 px, new Project_State and photo result after save, Report_History by project and Work_Package newest first with date, percent, comment and photo result, no edit or delete actions
    - Show who reported each history entry; the form has no "reported by" input
    - _Requirements: 21.1, 21.2, 21.3, 21.11, 22.3, 22.4, 22.5_

  - [x] 13.3 Write property test for report history append-only growth
    - **Property 28: Report history append-only growth**
    - **Validates: Requirements 22.2, 22.6**

  - [ ]* 13.4 Write property test for Work_Package filter by project
    - **Property 25: Work_Package filter by project**
    - **Validates: Requirements 21.3**

  - [ ]* 13.5 Write property test for progress decrease requiring a comment
    - **Property 26: Progress decrease requires a comment**
    - **Validates: Requirements 21.8**

  - [ ]* 13.6 Write property test for form field validation
    - **Property 27: Form field validation**
    - **Validates: Requirements 21.9**

  - [ ]* 13.7 Write unit tests for the progress report flow with a mocked vision call
    - Save updates percent and state, photo failure keeps the report and marks the check pending
    - _Requirements: 21.5, 21.6, 21.7, 21.10_

  - [x] 13.8 Append a Weekly_Snapshot on each saved Progress_Report
    - Extend `submit_progress_report` in `src/progress.py`: in the same transaction, append a Weekly_Snapshot dated on the report date with the reported percent and the `actual_cost_usd` of the latest earlier snapshot of the package carried forward (0 when none); never update or delete an earlier snapshot
    - The form has no cost field; the report date rule (project-level latest snapshot date) is implemented in 13.11
    - Keep the package percent equal to the latest snapshot percent
    - _Requirements: 21.1, 21.5, 26.3, 26.4, 26.10_

  - [ ]* 13.9 Write property test for snapshot append with carried cost
    - **Property 39: Snapshot append preserves history and carries cost forward**
    - **Validates: Requirements 21.5, 26.4**

  - [x] 13.10 Write test that a saved Progress_Report appends a Weekly_Snapshot
    - Example test with a mocked store: one snapshot appended on the report date, previous `actual_cost_usd` carried forward (0 without an earlier snapshot), earlier snapshots unchanged, no cost field in the form payload
    - _Requirements: 17.20, 21.1, 21.5, 26.4_

  - [x] 13.11 Validate the progress report date against the latest project snapshot
    - In `src/progress.py` add `validate_report_date(report_date, project_snapshots)`: reject a date on or before the latest Weekly_Snapshot date of the project (taken over all its packages) with an error message that shows the report date and the latest snapshot date and asks for a later date; accept any date after it, and any date when the project has no snapshot
    - Call it first in `submit_progress_report` (13.1, 13.8) so a rejected report stores nothing (no report, no snapshot, no percent change); show the message in `app/pages/5_Progress_Report.py`
    - _Requirements: 21.12, 21.13, 26.4, 26.10_

  - [x] 13.12 Write unit tests for the progress report date rule
    - Date equal to the latest project snapshot date is rejected; an earlier date is rejected; a day after is accepted; a date later than the latest snapshot of the same package but on or before the latest snapshot of another package of the project is rejected; a project without snapshots accepts any date; the error message contains both dates; a rejected save leaves reports, snapshots and package percent unchanged
    - _Requirements: 21.12, 21.13_

  - [x] 13.13 Move the project Status_Date when a Progress_Report is saved (spec change)
    - `db.advance_status_date(store, project_id, new_date)` sets `status_date = max(current, new_date)`; call it inside the `submit_progress_report` transaction, so a rejected save leaves it unchanged
    - PV, EV, AC, state, BAC_current and the S-curve are derived on read, so they all follow the new data date; the Output_Cache site report is shown only for the original status date (a template otherwise)
    - _Requirements: 21.15, 21.16, 21.17_

  - [x] 13.14 Write tests for the Status_Date move
    - `tests/tier2/test_status_date_move.py`: the date moves to the report date; PV, EV, AC and the weekly series use that date (the new snapshot is counted); a rejected save leaves it unchanged; it never moves backwards; atomic with the report and snapshot
    - _Requirements: 21.15, 21.16_

- [ ] 14. Weekly site report and export (Tier 2)
  - [x] 14.1 Implement `src/report.py`
    - `SECTIONS` in the fixed order, `build_site_report` for the 7-day period ending on the Status_Date: section 1 state, CPI, SPI, EAC, BAC; section 2 top 5 packages by absolute CV; section 3 discrepancies of the period or "none"; section 4 Unmatched Cost_Items or "none"; section 5 at most 3 actions
    - Numbers passed as computed values and text validated with the Diagnosis_Validator; Output_Cache with footer "Generado con datos sintÃ©ticos" in Demo_Mode; template fallback on LLM failure or rate limit
    - `render_markdown`, `render_html`, and file naming with project id and period
    - Record `reported_by` and `reported_role` from the Session_Profile and add "Prepared by <name>, <Role>" after validation; the name is never sent to the LLM
    - _Requirements: 23.1, 23.2, 23.3, 23.4, 23.5, 23.6, 23.7, 23.8, 23.9, 23.10, 23.11, 23.14, 24.3, 24.4, 24.5_

  - [x] 14.2 Build `app/pages/6_Site_Report.py`
    - Project and period selection, generate action, display of the report, "Download Markdown" and "Download HTML" buttons
    - _Requirements: 23.1, 23.12, 24.1, 24.2_

  - [x] 14.3 Fill the `site_reports` section of the Output_Cache script and generate it
    - Write cached reports for the Demo_Portfolio projects using computed values and validated text
    - Script section built and tested (resumable, rate limited). The live generation is run by the owner: `python scripts/generate_output_cache.py --section site_reports`
    - _Requirements: 23.10_

  - [ ]* 14.4 Write property test for Markdown-to-HTML section fidelity
    - **Property 29: Markdown-to-HTML section fidelity**
    - **Validates: Requirements 24.6**

  - [ ]* 14.5 Write unit tests for the site report
    - Section order, at most 3 actions, empty-state texts for sections 3 and 4, Demo_Mode footer, file names, template fallback
    - _Requirements: 23.3, 23.6, 23.7, 23.8, 23.10, 23.11, 24.5_

  - [x] 14.6 Pass BAC and Change_Order totals to the Site_Report context
    - In `src/report.py` section 1 shows the Project_State, CPI, SPI, EAC, BAC_current, BAC_original, Approved_Total and Pending_Total as computed values (USD); the same numbers go to the LLM_Client context and the template fallback, and the Diagnosis_Validator applies the number rules to them
    - Add a unit test that section 1 contains the four amounts and that a text with a different Change_Order amount is rejected
    - _Requirements: 23.4, 23.9, 23.13, 25.10_

- [ ] 15. Theme, i18n and error handling for Tier 2 pages
  - Add EN and ES strings for pages 4, 5 and 6 (their menu labels already exist in `NAV_ITEMS`; the pages appear in the menu once their files exist), apply `chrome.page_setup`, `fiscal_fantasma`, the footer, the language toggle and the `friendly_error` wrapper to them, and keep forms mobile friendly
  - _Requirements: 15.2, 15.5, 15.6, 15.7, 15.9, 15.10, 15.11, 21.2_

- [ ] 16. Final checkpoint
  - Ensure all tests pass, ask the user if questions arise.

## Notes

- Tasks marked with `*` are optional and can be skipped for the 6-day MVP.
- REQUIRED property tests: 6, 9, 12, 13, 14, 16, 17, 21, 24, 28, 30, 31, 34, 35, 36, 37 and 38. All other property tests (including 32, 33, 39, 40 and 41) are optional.
- Unit tests for every EVM function and the threshold boundaries are required. Unit tests listed in Requirement 17 (schema validator, band limits, dataset counts, diagnosis validator, cache completeness, model-not-loaded, photo gap, accuracy figures, snapshots and precedence, PV spreading, optional scope, snapshot append) are also left required.
- The accuracy test (2.9) never lowers the 85 percent Top3 target. When the measured Top3 is below it, the test is an expected failure that reports the measured figure, and the README and Match page show the measured values.
- Rework tasks (2.6, 2.7, 3.15, 4.14, 4.17, 5.5, 4.18, 4.19, 5.6) replace deliverables of completed tasks without changing those tasks' checkboxes.
- Follow-up tasks 4.29 to 4.34 (ISO_Date and duplicate-code rules in `src/io.py` and their tests) and 2.10, 2.11, 6.11 (name-only accuracy) were added after the completed tasks 4.1, 4.14, 4.15, 2.2, 2.7 and 4.17; those checkboxes are unchanged. Property tests 42 and 43 are optional.
- Tasks 9.1 and 9.2 were rewritten and 9.6 to 9.8 added for the Fiscal_Fantasma design, English-first navigation, the Session_Profile and the Portfolio_Board (Requirements 10, 28 to 31). Page files are now English (`1_Project_Upload.py`, `2_Semantic_Match.py`, `3_EVM_Control.py`, `4_Visual_Inspection.py`, `5_Progress_Report.py`, `6_Site_Report.py`); the sidebar menu is drawn by `app/chrome.py` from the i18n_Dictionary. Properties 44 and 45 are optional.
- Task 2.3 stays on hold until the LLM_Credentials of the selected provider are set.
- Each task references requirements for traceability. Checkpoints (tasks 11 and 16) ensure incremental validation.
- This plan only covers coding tasks. Deploying to Streamlit Community Cloud and adding the Demo_Photo are manual owner steps documented in the README (task 10.1 and task 2.1).

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["1.1"] },
    { "id": 1, "tasks": ["1.2", "1.3", "2.1", "3.1", "4.1", "4.8", "5.1", "8.1"] },
    { "id": 2, "tasks": ["1.4", "2.2", "2.3", "3.2", "3.13", "4.2", "4.3", "4.9", "4.10", "4.14", "4.16", "5.2", "5.3", "5.4", "5.5"] },
    { "id": 3, "tasks": ["3.14", "3.18", "3.19", "4.4", "4.5", "4.6", "4.7", "4.15", "4.17", "4.18", "4.20", "5.6", "7.1"] },
    { "id": 4, "tasks": ["3.15", "3.20", "4.11", "4.12", "4.19", "4.22", "4.27", "4.23", "4.24", "4.25", "4.26", "6.1", "6.2"] },
    { "id": 5, "tasks": ["2.10", "4.29", "2.6", "3.4", "3.5", "3.6", "3.7", "3.8", "3.9", "3.10", "3.11", "3.12", "3.16", "3.17", "3.21", "4.13", "4.28", "6.3", "6.4", "6.5", "6.6", "6.7", "6.8", "7.2", "8.2"] },
    { "id": 6, "tasks": ["2.11", "4.30", "4.31", "4.32", "2.4", "2.7", "2.8", "3.3", "3.22", "6.9", "7.3", "7.4", "7.5", "7.6", "8.3", "8.4", "8.7", "8.8"] },
    { "id": 7, "tasks": ["4.33", "4.34", "2.5", "2.9", "4.21", "6.10", "7.7", "7.8", "8.6", "8.9"] },
    { "id": 8, "tasks": ["6.11", "8.5", "9.1", "9.2"] },
    { "id": 9, "tasks": ["9.3", "9.4", "9.5"] },
    { "id": 10, "tasks": ["9.6", "9.7", "9.8"] },
    { "id": 11, "tasks": ["10.1"] },
    { "id": 12, "tasks": ["10.2", "10.3", "10.4"] },
    { "id": 13, "tasks": ["11"] },
    { "id": 14, "tasks": ["12.1"] },
    { "id": 15, "tasks": ["12.2"] },
    { "id": 16, "tasks": ["12.3", "12.4", "12.5", "12.6", "13.1", "14.1"] },
    { "id": 17, "tasks": ["13.2", "13.3", "13.4", "13.5", "13.6", "13.8", "14.2", "14.4", "14.6"] },
    { "id": 18, "tasks": ["13.7", "13.9", "13.10", "13.11", "14.3", "14.5"] },
    { "id": 19, "tasks": ["13.12", "15"] },
    { "id": 20, "tasks": ["16"] }
  ]
}
```
