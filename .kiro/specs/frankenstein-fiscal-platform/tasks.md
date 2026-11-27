# Implementation Plan: Frankenstein Fiscal Platform

## Overview

Implementation language: Python (Streamlit, pandas, Plotly, sentence-transformers, boto3, pytest, Hypothesis), as fixed by the design.

The plan builds Tier 1 end to end first (tasks 1 to 10), stops at a Tier 1 checkpoint (task 11), then adds Tier 2 (tasks 12 to 15) and ends with a final checkpoint (task 16). Where the design differs from older requirement wording, the design wins: one private in-memory Data_Store per Streamlit session (Property 30), and a Diagnosis_Validator that checks only monetary amounts, percentages and CPI/SPI/TCPI, while allowing numbers that appear in WBS codes, package names and cost descriptions.

Sequencing notes:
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

- [ ] 2. Synthetic dataset generator and caches
  - [x] 2.1 Implement the Dataset_Generator and photo metadata handling
    - Write `scripts/generate_synthetic.py` with a fixed seed: 10 projects (pipelines, flowlines, compressor plants, separation batteries), WBS and CBS CSV files, USD amounts, Currency "USD", Status_Date 2026-11-30 stored with the dataset
    - Write Spanish Cost_Item descriptions with abbreviations ("Sold.", "Mov.", "Inst.", "Tub.") and a ground-truth mapping file
    - Choose project parameters so the portfolio has at least 2 Flatline, 3 Zombie and 1 Alive project
    - Read `data/photos/metadata.json`; stop with a clear message if it is missing or has no entry with project and `wbs_code`; set each linked package `percent_complete` to the entry's `reported_progress`, unchanged (project ids P01-P10 so P01, P03, P05, P07 match the metadata)
    - Add the Photo_Metadata_File with the required fields (file, source, license, ai_generated, project_id, wbs_code, visible_progress as the human expert ground truth, reported_progress as the synthetic contractor report, description) and a README note for adding at least one Demo_Photo manually
    - Use synthetic data only
    - _Requirements: 3.1, 3.2, 3.3, 3.4, 3.5, 3.6, 3.7, 3.8, 3.9, 3.10, 3.11, 3.12, 3.13_

  - [ ] 2.2 Write the Embedding_Cache and match cache script
    - Write `scripts/generate_caches.py` that embeds Demo_Portfolio Cost_Items and Work_Package names with the Embedding_Model on CPU and writes embeddings and `matches.json` (one record per Cost_Item with Work_Package code, Match_Score and band) to `data/synthetic/cache/`
    - Read band limits from Threshold_Config
    - Call it from the end of the Dataset_Generator through an optional flag (Req 3.14)
    - _Requirements: 3.14, 4.11, 19.1, 19.6, 19.11_

  - [ ] 2.3 Create the Output_Cache script skeleton and photo checks
    - Write `scripts/generate_output_cache.py` with sections `diagnoses`, `photo_checks`, `site_reports` and the JSON file layouts keyed by `project_id` (plus `wbs_code` for photo checks)
    - Implement the `photo_checks` section so that, for each Demo_Photo, it calls the real Bedrock vision model (`llm.analyze_image`) and stores the real AI Visible_Progress, description, model id and the discrepancy flag computed with `is_discrepancy(reported, AI value)`
    - Integrity rule: never copy `visible_progress` from the Photo_Metadata_File into the cache; the script records the model id with each entry
    - Label cached photo checks as "Synthetic demo scenario"
    - Leave `diagnoses` and `site_reports` to tasks 8.6 and 14.3
    - _Requirements: 13.1, 20.12, 20.14, 20.15_

  - [ ] 2.4 Write unit tests for the dataset generator output
    - Test 10 projects, at least 2 Flatline, at least 3 Zombie, at least 1 Alive at 2026-11-30 using the EVM engine and Threshold_Config
    - Test fixed output for a fixed seed, USD currency, Status_Date value, Spanish abbreviations present, ground truth covers every Cost_Item
    - Test that each photo-linked Work_Package `percent_complete` equals `reported_progress` in the metadata (no Discrepancy required for every photo)
    - _Requirements: 17.7, 17.12, 3.4, 3.5, 3.7, 3.11, 3.12_

  - [ ] 2.5 Write unit tests for the caches
    - Test exactly one match record per Demo_Portfolio Cost_Item in the Embedding_Cache
    - Test that every cached band equals `band_for_score(score)` and that match accuracy against ground truth is at least 85 percent on High and Review bands combined
    - Test that each photo check entry has an AI Visible_Progress that is present and within 0-100, carries the model id, and has a discrepancy flag equal to `is_discrepancy(reported, AI value, margin)`; do not assert equality with the metadata `visible_progress`
    - _Requirements: 17.11, 19.12, 4.10, 20.12, 20.14_

- [ ] 3. EVM engine with required tests
  - [x] 3.1 Implement project and package metrics in `src/evm.py`
    - Pure, typed functions: `compute_package_metrics`, `compute_project_metrics` with BAC, PV (linear, clamped 0 to 1), EV, AC (matched per package, unmatched in project AC), CV, SV, CPI, SPI, EAC, ETC, VAC, TCPI
    - Return `None` for every Undefined_Metric and never raise on zero denominators
    - Raise `ValueError` naming the field for negative amounts or percent outside 0 to 100
    - _Requirements: 7.1, 7.2, 7.3, 7.4, 7.5, 7.6, 7.7, 8.1, 8.2, 8.3, 8.4, 8.7, 8.8_

  - [ ] 3.2 Implement classification and variance selection in `src/evm.py`
    - `classify_state` using min(CPI, SPI), single defined value fallback, Undetermined when both undefined, EAC > 1.15 x BAC is Flatline, thresholds read from Threshold_Config
    - `main_variance_driver` and `top_k_by_variance` by absolute CV
    - _Requirements: 9.1, 9.2, 9.3, 9.4, 9.5, 9.6, 9.7, 9.8, 11.3, 23.5_

  - [ ] 3.3 Write unit tests for every EVM function
    - Hand-computed expected values for each metric, each Undefined_Metric case, invalid input errors, `main_variance_driver` and `top_k_by_variance`
    - _Requirements: 7.8, 8.1, 8.2, 8.3, 8.4, 8.7, 17.1_

  - [ ] 3.4 Write unit tests for threshold boundaries
    - Test min(CPI, SPI) at 0.95 and 0.85 and EAC at exactly 1.15 x BAC, and a changed Threshold_Config value
    - _Requirements: 9.8, 9.12_

  - [ ] 3.5 Write property test for EVM algebraic identities
    - **Property 12: EVM algebraic identities**
    - **Validates: Requirements 7.9**

  - [ ] 3.6 Write property test for EV aggregation
    - **Property 13: EV aggregation**
    - **Validates: Requirements 7.10, 7.11**

  - [ ] 3.7 Write property test for zero denominators
    - **Property 14: No crash on zero denominators**
    - **Validates: Requirements 8.1, 8.2, 8.3, 8.4, 8.8**

  - [ ] 3.8 Write property test for classification totality and idempotence
    - **Property 16: Classification totality and idempotence**
    - **Validates: Requirements 9.9, 9.11**

  - [ ] 3.9 Write property test for classification monotonicity
    - **Property 17: Classification monotonicity**
    - **Validates: Requirements 9.10**

  - [ ]* 3.10 Write property test for invalid input rejection
    - **Property 15: Invalid numeric input is rejected with a named field**
    - **Validates: Requirements 8.7**

  - [ ]* 3.11 Write property test for top-k variance selection
    - **Property 19: Top-k variance driver selection**
    - **Validates: Requirements 11.3, 23.5**

  - [ ]* 3.12 Write property test for AC split consistency
    - **Property 20: AC split consistency**
    - **Validates: Requirements 11.4**

- [ ] 4. File I/O and semantic matching
  - [x] 4.1 Implement Schema_Validator, File_Parser and File_Printer in `src/io.py`
    - `validate_wbs`, `validate_cbs` (known project ids), `parse_wbs_file`, `parse_cbs_file` for CSV and .xlsx, `print_wbs`, `print_cbs`
    - Return the complete error list with row, column and message; reject non-CSV/.xlsx files with a message naming accepted formats
    - _Requirements: 1.1, 1.2, 1.3, 1.4, 1.5, 1.6, 1.7, 1.8, 1.10, 1.12_

  - [ ] 4.2 Write property test for parse-print round trip
    - **Property 6: Parse-print round trip**
    - **Validates: Requirements 1.9, 1.10, 1.11**

  - [ ] 4.3 Write unit tests for the Schema_Validator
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

  - [ ] 4.9 Write unit tests for Confidence_Band limits
    - Test scores 0.80, 0.7999, 0.60, 0.5999, 0 and 1
    - _Requirements: 5.1, 5.2, 5.3, 17.5_

  - [ ] 4.10 Write property test for confidence band boundaries
    - **Property 9: Confidence band boundaries**
    - **Validates: Requirements 5.1, 5.2, 5.3, 5.4**

  - [ ]* 4.11 Write property test for matcher totality and shape
    - **Property 7: Matcher totality and shape**
    - **Validates: Requirements 4.3, 4.4, 4.5**

  - [ ]* 4.12 Write property test for no packages means all unmatched
    - **Property 8: No packages means all unmatched**
    - **Validates: Requirements 4.9**

  - [ ]* 4.13 Write property test for manual reassignment surviving re-matching
    - **Property 10: Manual reassignment survives re-matching**
    - **Validates: Requirements 6.3, 6.4, 6.5**

- [ ] 5. Per-session Data_Store
  - [x] 5.1 Implement `src/db.py` with SessionStore and SessionRegistry
    - `init_schema` for projects, work packages, cost items, matches, progress reports and photo checks
    - `get_store`, `close_store`, `evict_expired` with `MAX_SESSIONS` and idle TTL, LRU eviction, in-memory default and optional temp-file mode with cleanup at process start
    - Data access functions that all take a `SessionStore`, and `run_in_transaction` holding `store.lock` with rollback on error
    - `load_demo_bundle` (read-only, loaded once per process) and `seed_demo` (replace demo rows, keep non-demo rows, one transaction)
    - No module-level connection and no stored absolute paths
    - _Requirements: 1.9, 2.5, 14.1, 14.2, 14.3, 14.4, 14.5, 16.7, 19.10_

  - [ ] 5.2 Implement `current_store()` in `app/session.py`
    - Create and keep a `uuid4` session id in `st.session_state`
    - When a store was lost (TTL, LRU, restart), return a new empty store and flag it so pages show the friendly "session expired, load the demo portfolio or upload again" message
    - _Requirements: 14.2, 15.9, 15.11_

  - [ ] 5.3 Write property test for session isolation
    - **Property 30: Session isolation**
    - **Validates: Requirements 14.3, 14.4**

  - [ ] 5.4 Write unit tests for the session registry and Data_Store
    - Schema creation on first access, rollback keeps earlier data, TTL eviction closes the store and a new access returns an empty store, registry never exceeds `MAX_SESSIONS`, two sessions that load the demo and reassign in one leave the other unchanged
    - _Requirements: 14.2, 14.4, 14.5, 19.10_

- [ ] 6. Demo load, upload page and match page
  - [ ] 6.1 Wire matching persistence and manual reassignment
    - In `src/matching.py`, add `run_matching(store, project_id, use_cache)` that reads records from `db.py`, runs the core matcher and saves results in one transaction
    - Add `reassign_match(store, cost_item_id, wbs_code)`: reject a Work_Package of another project, set `manual=True` on success
    - _Requirements: 4.1, 4.4, 6.1, 6.2, 6.3, 6.5, 6.6_

  - [ ] 6.2 Implement the demo loader in `src/demo.py`
    - `load_demo_portfolio(store)`: copy the 10 projects, Embedding_Cache matches and Status_Date 2026-11-30 into the session store, replace demo records and keep non-demo records, activate Demo_Mode for demo projects, never load the Embedding_Model
    - Return clear messages when `data/synthetic/` is missing (point to `python scripts/generate_synthetic.py`) or a Demo_Photo or metadata entry is missing (load the rest)
    - _Requirements: 2.2, 2.3, 2.4, 2.5, 2.6, 2.7, 2.8, 13.2, 13.3, 19.2, 19.3_

  - [ ] 6.3 Build `app/pages/1_Carga_de_proyecto.py`
    - WBS and CBS upload, validation error list, "All amounts in USD" text next to the schema, a single "Load demo portfolio" action, progress indicator while matching, count per Confidence_Band, pending-matching message when the model fails to load, message when a project has no Work_Packages
    - Use only `src/` functions and `current_store()`
    - _Requirements: 1.4, 1.7, 1.12, 1.13, 2.1, 4.6, 4.7, 4.8, 4.9_

  - [ ] 6.4 Build `app/pages/2_Match_semantico.py`
    - Table with description, assigned package, Match_Score and band, filters by band and project, reassignment control limited to packages of the same project, manual flag display, visible Unmatched list, retry-matching action
    - _Requirements: 4.8, 5.5, 5.6, 5.7, 6.1, 6.2, 6.5, 6.6_

  - [ ] 6.5 Write test that loading the demo does not load the Embedding_Model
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

- [ ] 7. Dashboard and project detail view
  - [ ] 7.1 Create shared UI helpers in `app/ui_helpers.py`
    - `format_metric` ("n/d" for `None`, "USD" label for monetary values), Project_State colors and labels, `sort_by_severity` (Flatline, Zombie, Alive, Undetermined; ascending min(CPI, SPI) inside a state)
    - _Requirements: 8.5, 10.2, 10.8, 11.7, 15.3_

  - [ ] 7.2 Build the Dashboard in `app/Home.py`
    - KPI cards for Alive, Zombie and Flatline, severity-ordered project list with name, type, state, CPI, SPI, EAC and BAC, Status_Date, selection opens the detail view, empty state with link to the upload page
    - Metrics recomputed from the session store on every render
    - _Requirements: 10.1, 10.2, 10.3, 10.4, 10.5, 10.6, 10.7, 10.8, 18.4_

  - [ ] 7.3 Build `app/pages/3_Control_EVM.py` (detail view)
    - Project metrics, package table (budget, percent, PV, EV, AC, CPI, SPI), main variance driver, matched versus Unmatched AC, Plotly chart of PV, EV and AC with a USD axis
    - Leave a clearly marked slot for the diagnosis (wired in 8.5)
    - _Requirements: 11.1, 11.2, 11.3, 11.4, 11.5, 11.7_

  - [ ]* 7.4 Write property test for dashboard severity ordering
    - **Property 18: Dashboard severity ordering**
    - **Validates: Requirements 10.2**

  - [ ]* 7.5 Write unit tests for UI helpers
    - `format_metric` for `None`, zero and monetary values; empty-state condition
    - _Requirements: 8.5, 10.6, 10.8_

- [ ] 8. Diagnosis, LLM client and validator
  - [x] 8.1 Implement `src/llm.py` with the Bedrock provider
    - `generate_text` and `analyze_image` through the boto3 `bedrock-runtime` Converse API; provider and model ids from Threshold_Config
    - Credentials only from environment variables or `st.secrets`; message for missing credentials; `LLMAuthError` with a sanitized message (no key values or raw error text)
    - Session_Rate_Limit counter per session
    - _Requirements: 12.10, 12.11, 13.5, 16.1, 16.2, 16.4, 16.7_

  - [ ] 8.2 Implement `src/diagnosis.py`
    - `build_context` (drops Undefined_Metrics; includes allowed identifier numbers from WBS codes, package names and cost descriptions)
    - `extract_checked_numbers` limited to monetary amounts, percentages and CPI/SPI/TCPI; `validate_numbers` with rounding to displayed precision; `template_diagnosis`
    - `generate_diagnosis`: Output_Cache in Demo_Mode, otherwise LLM, validate, retry once, fall back to the template; never writes to the Data_Store
    - Prompt requires quoting only given numbers, ending with one action, in the selected language
    - _Requirements: 8.6, 12.1, 12.2, 12.3, 12.4, 12.5, 12.6, 12.7, 12.9, 13.2, 13.6_

  - [ ] 8.3 Write unit tests for the Diagnosis_Validator
    - One passing and one failing text; WBS codes like 3.2, kilometers and pipe sizes are ignored; identifier numbers from the context are allowed
    - _Requirements: 12.5, 12.6, 17.8_

  - [ ] 8.4 Write property test for diagnosis number fidelity
    - **Property 21: Diagnosis number fidelity**
    - **Validates: Requirements 12.5**

  - [ ] 8.5 Wire the diagnosis into `app/pages/3_Control_EVM.py`
    - Show the diagnosis, the "Precomputed demo output" label for cached content, "Regenerate" with the Session_Rate_Limit message, missing-credentials and authorization messages, template fallback with a retry-later message
    - _Requirements: 11.6, 12.1, 12.7, 12.8, 13.2, 13.4, 13.5, 13.6, 13.8, 16.4, 16.7_

  - [ ] 8.6 Fill the `diagnoses` section of the Output_Cache script and generate it
    - Produce Spanish and English diagnoses for the 10 Demo_Portfolio projects, validated with the Diagnosis_Validator, and write `diagnoses.json`
    - _Requirements: 13.1, 13.7_

  - [ ]* 8.7 Write unit tests for the LLM client and diagnosis flow with a mocked Bedrock client
    - Missing credentials message, sanitized authorization error, rate limit stops live calls, Demo_Mode makes zero Bedrock calls, retry then template fallback
    - _Requirements: 12.6, 12.7, 13.5, 13.7, 16.4, 16.7_

- [ ] 9. Theme, i18n, Fiscal_Fantasma and friendly errors
  - [ ] 9.1 Apply the dark Halloween theme
    - Write `.streamlit/config.toml` and `app/theme.py` with custom CSS and consistent Alive, Zombie and Flatline colors
    - _Requirements: 15.1, 15.3_

  - [ ] 9.2 Implement `src/i18n.py` and `app/chrome.py`
    - `STRINGS` with English and Spanish for every key, `t(key, lang)`, English default, sidebar EN/ES toggle in session state
    - `fiscal_fantasma(page_key, lang)` one-line caption, `friendly_error(exc, lang)` that logs internally and shows a humorous message with a next step and no stack trace, empty-state helper
    - `demo_label(lang)` helper that renders the "Synthetic demo scenario" label, with an i18n key in English and Spanish
    - _Requirements: 15.2, 15.4, 15.5, 15.6, 15.7, 15.8, 15.9, 15.10, 15.11, 15.12_

  - [ ] 9.3 Apply the theme, i18n, ghost and error wrapper to the Tier 1 pages
    - Update `Home.py` and pages 1, 2 and 3 to use `t()`, `fiscal_fantasma`, the language toggle, and the page-level `friendly_error` wrapper
    - Keep Spanish synthetic descriptions unchanged
    - Show the "Synthetic demo scenario" label on pages that display Demo_Portfolio data while Demo_Mode is active
    - _Requirements: 15.2, 15.5, 15.6, 15.8, 15.10, 15.11, 15.12_

  - [ ]* 9.4 Write property test for i18n completeness and selection
    - **Property 22: i18n completeness and selection**
    - **Validates: Requirements 15.6, 15.7**

  - [ ]* 9.5 Write unit tests for friendly errors and empty states
    - No stack trace in the message, next step text present, empty-state text for Dashboard and match page
    - _Requirements: 15.9, 15.10, 15.11_

- [ ] 10. Deployment, secrets and memory limits
  - [ ] 10.1 Prepare Streamlit Community Cloud deployment files and docs
    - `requirements.txt` with a CPU-only PyTorch build and all dependencies, `.env.example` with placeholders for `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_REGION`
    - README sections for entry point `app/Home.py`, secrets in Streamlit secrets, the IAM user limited to `bedrock:InvokeModel`, regenerating caches, and the memory strategy (demo never loads the Embedding_Model)
    - Confirm `sentence_transformers` and `torch` imports occur only on the live matching path
    - _Requirements: 16.3, 16.6, 18.1, 18.3, 19.7, 19.11_

  - [ ] 10.2 Write repository checks
    - Tests that no credential patterns appear in tracked source, that `data/app.db`, `.env` and `.streamlit/secrets.toml` are git-ignored, that `.env.example` and `requirements.txt` (CPU torch) exist, and that no absolute local paths are committed
    - A test that `pytest -q` needs no network or credentials by running the Tier 1 suite with credentials unset and sockets blocked
    - _Requirements: 14.6, 16.2, 16.3, 16.7, 17.9, 19.7_

  - [ ]* 10.3 Write a memory smoke test for the demo path
    - Load the demo portfolio and render Dashboard data paths, assert resident memory stays below 1 GB and the Embedding_Model is not loaded
    - _Requirements: 18.5, 19.10_

- [ ] 11. Tier 1 checkpoint
  - Ensure all tests pass, ask the user if questions arise. Tier 1 must work end to end (load demo, Dashboard, detail view, diagnosis from cache) before Tier 2 starts.

- [ ] 12. Visual inspection (Tier 2)
  - [ ] 12.1 Extend `src/db.py` with progress report and photo check functions
    - `save_progress_report` (append-only), `list_progress_reports`, `save_photo_check`, `get_photo_checks`, `mark_photo_check_pending`, all taking a `SessionStore`
    - No update or delete function for Progress_Reports
    - _Requirements: 20.3, 21.4, 22.1, 22.2, 22.5_

  - [ ] 12.2 Implement `src/vision.py`
    - `is_discrepancy` using the Threshold_Config margin, `analyze_photo` through `llm.analyze_image` or the Output_Cache in Demo_Mode, discard missing or out-of-range Visible_Progress, store result without changing percent complete or costs
    - Keep the photo and return a retry message on unsupported format or LLM failure
    - _Requirements: 20.2, 20.3, 20.4, 20.5, 20.6, 20.8, 20.9, 20.10, 20.11_

  - [ ] 12.3 Write property test for the discrepancy rule
    - **Property 24: Discrepancy rule**
    - **Validates: Requirements 20.4, 20.5, 20.13**

  - [ ] 12.4 Build `app/pages/4_Inspeccion_visual.py`
    - Photo and Work_Package selection, analysis action, result with reported percent, AI Visible_Progress shown next to the human ground-truth `visible_progress` from the Photo_Metadata_File, difference and Discrepancy flag computed from the AI value, evidence-only wording
    - Show the "Synthetic demo scenario" label on demo photo checks
    - _Requirements: 20.1, 20.2, 20.7, 20.8, 20.9, 20.10, 20.11, 20.12, 20.15_

  - [ ] 12.5 Pass photo Discrepancy into the diagnosis on the detail page
    - Update `app/pages/3_Control_EVM.py` and `build_context` call so the latest `DiscrepancyInfo` is included in the diagnosis context
    - _Requirements: 12.2, 20.7_

  - [ ]* 12.6 Write unit tests for the inspection flow with a mocked LLM
    - Out-of-range result discarded, unsupported format keeps photo, Demo_Mode uses cache, percent complete unchanged after analysis
    - _Requirements: 20.8, 20.9, 20.10, 20.11_

- [ ] 13. Progress report form and report history (Tier 2)
  - [ ] 13.1 Implement `src/progress.py`
    - Pure predicates for field validation (names the bad field), percent range, decrease requires a non-blank comment, Work_Package filter by project
    - `submit_progress_report`: one transaction that appends the report and updates the package percent; EVM is recomputed on read; runs the photo check when a photo is attached and marks it pending on failure while keeping the report
    - _Requirements: 21.3, 21.4, 21.5, 21.6, 21.7, 21.8, 21.9, 21.10, 22.1, 22.2_

  - [ ] 13.2 Build `app/pages/5_Parte_de_avance.py`
    - Single-column form (date, project, Work_Package, percent, comment, optional photo) usable at 360 px, new Project_State and photo result after save, Report_History by project and Work_Package newest first with date, percent, comment and photo result, no edit or delete actions
    - _Requirements: 21.1, 21.2, 21.3, 21.11, 22.3, 22.4, 22.5_

  - [ ] 13.3 Write property test for report history append-only growth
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

- [ ] 14. Weekly site report and export (Tier 2)
  - [ ] 14.1 Implement `src/report.py`
    - `SECTIONS` in the fixed order, `build_site_report` for the 7-day period ending on the Status_Date: section 1 state, CPI, SPI, EAC, BAC; section 2 top 5 packages by absolute CV; section 3 discrepancies of the period or "none"; section 4 Unmatched Cost_Items or "none"; section 5 at most 3 actions
    - Numbers passed as computed values and text validated with the Diagnosis_Validator; Output_Cache with footer "Generado con datos sintéticos" in Demo_Mode; template fallback on LLM failure or rate limit
    - `render_markdown`, `render_html`, and file naming with project id and period
    - _Requirements: 23.1, 23.2, 23.3, 23.4, 23.5, 23.6, 23.7, 23.8, 23.9, 23.10, 23.11, 24.3, 24.4, 24.5_

  - [ ] 14.2 Build `app/pages/6_Reporte_de_obra.py`
    - Project and period selection, generate action, display of the report, "Download Markdown" and "Download HTML" buttons
    - _Requirements: 23.1, 23.12, 24.1, 24.2_

  - [ ] 14.3 Fill the `site_reports` section of the Output_Cache script and generate it
    - Write cached reports for the Demo_Portfolio projects using computed values and validated text
    - _Requirements: 23.10_

  - [ ]* 14.4 Write property test for Markdown-to-HTML section fidelity
    - **Property 29: Markdown-to-HTML section fidelity**
    - **Validates: Requirements 24.6**

  - [ ]* 14.5 Write unit tests for the site report
    - Section order, at most 3 actions, empty-state texts for sections 3 and 4, Demo_Mode footer, file names, template fallback
    - _Requirements: 23.3, 23.6, 23.7, 23.8, 23.10, 23.11, 24.5_

- [ ] 15. Theme, i18n and error handling for Tier 2 pages
  - Add EN and ES strings for pages 4, 5 and 6, apply `fiscal_fantasma`, the language toggle and the `friendly_error` wrapper to them, and keep forms mobile friendly
  - _Requirements: 15.2, 15.5, 15.6, 15.7, 15.9, 15.10, 15.11, 21.2_

- [ ] 16. Final checkpoint
  - Ensure all tests pass, ask the user if questions arise.

## Notes

- Tasks marked with `*` are optional and can be skipped for the 6-day MVP.
- REQUIRED property tests: 6, 9, 12, 13, 14, 16, 17, 21, 24, 28 and 30. All other property tests are optional.
- Unit tests for every EVM function and the threshold boundaries are required. Unit tests listed in Requirement 17 (schema validator, band limits, dataset counts, diagnosis validator, cache completeness, model-not-loaded, photo gap) are also left required.
- Each task references requirements for traceability. Checkpoints (tasks 11 and 16) ensure incremental validation.
- This plan only covers coding tasks. Deploying to Streamlit Community Cloud and adding the Demo_Photo are manual owner steps documented in the README (task 10.1 and task 2.1).

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["1.1"] },
    { "id": 1, "tasks": ["1.2", "2.1", "3.1", "4.1", "4.8", "5.1", "8.1"] },
    { "id": 2, "tasks": ["2.2", "2.3", "3.2", "4.2", "4.3", "4.4", "4.5", "4.6", "4.7", "4.9", "4.10", "4.11", "4.12", "4.13", "5.2", "5.3", "5.4"] },
    { "id": 3, "tasks": ["2.4", "2.5", "3.3", "3.4", "3.5", "3.6", "3.7", "3.8", "3.9", "3.10", "3.11", "3.12", "6.1", "6.2", "7.1", "8.2"] },
    { "id": 4, "tasks": ["6.3", "6.4", "6.5", "6.6", "6.7", "6.8", "7.2", "7.3", "7.4", "7.5", "8.3", "8.4", "8.6", "8.7"] },
    { "id": 5, "tasks": ["8.5", "9.1", "9.2"] },
    { "id": 6, "tasks": ["9.3", "9.4", "9.5"] },
    { "id": 7, "tasks": ["10.1"] },
    { "id": 8, "tasks": ["10.2", "10.3"] },
    { "id": 9, "tasks": ["11"] },
    { "id": 10, "tasks": ["12.1"] },
    { "id": 11, "tasks": ["12.2"] },
    { "id": 12, "tasks": ["12.3", "12.4", "12.5", "12.6", "13.1", "14.1"] },
    { "id": 13, "tasks": ["13.2", "13.3", "13.4", "13.5", "13.6", "13.7", "14.2", "14.3", "14.4", "14.5"] },
    { "id": 14, "tasks": ["15"] },
    { "id": 15, "tasks": ["16"] }
  ]
}
```
