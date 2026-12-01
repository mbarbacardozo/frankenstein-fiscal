# Design Document

## Overview

Frankenstein Fiscal is a Streamlit multipage application that gives oil & gas project control engineers an automated, explainable view of project health. It stitches together three kinds of technology that rarely live in one tool: NLP semantic matching (CBS→WBS), classic earned value management arithmetic, and a vision-capable LLM that checks field photos against reported progress. A text LLM turns computed numbers into a short diagnosis and a weekly site report.

This design follows the two-tier sequencing fixed in requirements.md and in the SDD Contract §5:

- **Tier 1 (build and ship first):** Upload (Req 1), demo portfolio load (Req 2), synthetic dataset generation (Req 3), semantic matching (Req 4-6), EVM engine (Req 7-9), dashboard and detail view (Req 10-11), LLM diagnosis (Req 12), demo mode (Req 13), shared data store (Req 14), theme/i18n (Req 15), secrets (Req 16), tests (Req 17), deployment (Req 18), memory budget (Req 19), change orders and BAC by date (Req 25), weekly snapshots and S-curve (Req 26), abbreviation normalizer (Req 27).
- **Tier 2 (only after Tier 1 works end to end):** visual inspection (Req 20), progress report form (Req 21), report history (Req 22), weekly site report (Req 23), site report export (Req 24).

Within each tier, components are grouped so that Tier 2 modules depend only on stable Tier 1 interfaces (`src/evm.py`, `src/db.py`, `src/llm.py`), never the reverse. A reviewer can read this document top to bottom and build Tier 1 completely before opening the Tier 2 sections.

Design decisions carry over the non-negotiables from steering: the LLM never computes a number (AH-03/AH-04), only synthetic data ships in the repo (AH-05), credentials never enter source or logs (AH-06/AH-07), and the demo must run with the Embedding_Model unloaded and with zero LLM provider calls (tech.md memory and cost constraints).

The revised requirements (owner decisions on the budget and schedule structure, steering section "Real-world budget and schedule structure") change the core of the model. These design decisions apply throughout this document:

- **CBS is a unit-price bill of quantities (BOQ).** Chapter_Rows (`1.`, `1.1`) and Cost_Items (`1.1.1`) share one table with a row type. A hierarchy validator checks code form, uniqueness, parents, `total = quantity x unit_price` and chapter sums (Req 1.14-1.19). The CBS no longer provides AC.
- **AC comes from weekly snapshots (A3).** Package AC is the `actual_cost_usd` of the latest Weekly_Snapshot at or before the date. Progress reports have no cost field; the appended snapshot carries forward the previous cost (Req 21.5, 26).
- **PV is a calendarized S-curve (A1).** Each Cost_Item total is spread over the planned dates of its matched Work_Package with a configurable distribution (`linear` default). Unmatched items spread over the project duration. Chapter_Rows contribute nothing. PV is computed from per-package matched totals in closed form, so a daily series for a project costs one pass over the packages per day.
- **Change orders act from their date (A7, A8).** BAC_current at date d is BAC_original plus approved Change_Orders dated on or before d. Deductive orders have a negative `amount_usd`. A Change_Order is a step, not a spread: from its date onward its full `amount_usd` counts in PV, so `PV(d) = calendarized_PV(d) + sum(amount of approved Change_Orders with date <= d)` and the curve jumps by the whole amount on that date. No PV_Distribution fraction applies to it. Approved orders dated after the Status_Date and all pending orders have no effect on Status_Date metrics.
- **One package per Cost_Item, top-3 for review.** The Matcher stores the top-1 assignment and the three best candidates with scores. The candidates only support review and manual reassignment; no amount is split. Many-to-many (one resource line serving several activities, such as a motor grader) is a known limitation and out of scope for this version (A10, steering file `domain-oilgas-evm.md`); realistic semantic scores of 0.4 to 0.65 are shown honestly with score, band and manual reassignment.
- **Budget-total consistency is a warning (Req 1.22, 1.23).** After a WBS or CBS upload, `io.check_budget_totals` compares CBS_Total (sum of Cost_Item totals) with WBS_Total (sum of package budgets) per project and returns a warning with both totals and the difference when they differ by more than 0.01 USD. It never blocks storage.
- **Progress report dates are strictly increasing per project (Req 21.12, 21.13).** A report is accepted only when its date is after the latest Weekly_Snapshot date of its project (any package), so snapshots are never overwritten.
- **Accuracy is reported, never tuned away.** The 85 percent Top3_Accuracy target is a constant. Top1 and Top3 accuracy are computed from the Ground_Truth by one function, stored in the Embedding_Cache, shown on the Match page and written to the README. A shortfall is reported with the measured values.
- **`scope_description` is optional.** The embedding text is the normalized name, followed by the normalized scope when present. One function composes this text and both the cache script and the live Matcher call it.
- **Name-only accuracy is reported next to the main figures (Req 4.19-4.21, 19.14).** Because `scope_description` can carry words that favor the match, the cache script also measures Top1 and Top3 with the normalized name alone. Both pairs are stored in `accuracy.json`, shown on the Match page and written to the README, each labeled with its text composition. The 85 percent target is unchanged and no data, name or abbreviation is edited to raise either pair.
- **Dates are ISO 8601 only (Req 1.24-1.28).** Text dates must be `YYYY-MM-DD`. The validator never guesses day/month order from the locale. Native date cells of .xlsx files are real dates and are stored as ISO_Dates.
- **Duplicate codes are explicit errors (Req 1.29-1.31).** Cost_Item `code` is unique per project in a CBS_File and `wbs_code` is unique per project in a WBS_File.

Two further design decisions shape the data and validation layers:

- **Per-session Data_Store.** On Streamlit Community Cloud all visitors share one server process, so a single shared `data/app.db` would let one visitor's uploads, reassignments or progress reports change what another visitor sees. Each Streamlit session therefore owns a private in-memory SQLite database, created on demand and seeded by copying the bundled demo portfolio when the user clicks "Load demo portfolio". Only the demo embeddings, matches and LLM outputs (Embedding_Cache, Output_Cache) stay global, and they are read-only and immutable. Session state is bounded by a maximum session count and an idle TTL so many visitors fit in the roughly 1 GB host.
- **Scoped Diagnosis_Validator.** The validator checks only monetary amounts, percentages and EVM indices (CPI, SPI, TCPI). WBS codes such as 3.2, kilometers, pipe sizes and similar identifiers are not metrics and are not checked. Any number that appears in the WBS codes, package names or cost descriptions passed in the context is also allowed.

## Architecture

```mermaid
graph TB
    subgraph "app/ (Streamlit UI, Tier 1)"
        Home["Home.py — Dashboard (Portfolio_Board + Table_View)"]
        P1["pages/1_Project_Upload.py"]
        P2["pages/2_Semantic_Match.py"]
        P3["pages/3_EVM_Control.py"]
        SHELL["theme.py (Palette, CSS, Plotly template) + chrome.py (nav, header, profile card, footer, ghost tip)"]
    end
    subgraph "app/ (Streamlit UI, Tier 2)"
        P4["pages/4_Visual_Inspection.py"]
        P5["pages/5_Progress_Report.py"]
        P6["pages/6_Site_Report.py"]
    end

    subgraph "src/ (Tier 1 logic)"
        IO["io.py — Schema_Validator, File_Parser, File_Printer"]
        MATCH["matching.py — Matcher"]
        EVM["evm.py — EVM_Engine, classification, weekly series"]
        PV["pv.py — PV_Distribution, calendarized PV, S_Curve series (pure)"]
        NORM["normalizer.py — Abbreviation_Normalizer (pure)"]
        DIAG["diagnosis.py — Diagnosis_Generator, Diagnosis_Validator"]
        DB["db.py — Data_Store access"]
        CFG["config.py — Threshold_Config"]
        LLM["llm.py — LLM_Client"]
        I18N["i18n.py — i18n_Dictionary"]
        PROFILE["profile.py — Session_Profile rules (pure)"]
    end
    subgraph "src/ (Tier 2 logic)"
        VISION["vision.py — Vision_Analyzer"]
        REPORT["report.py — Site_Report, Report_Exporter"]
    end

    subgraph "External"
        BEDROCK["Amazon Bedrock (bedrock-runtime, Converse API)"]
        GEMINI["Google Gemini (google-genai SDK)"]
        ST["sentence-transformers (CPU)"]
    end

    subgraph "Storage"
        SQLITE["Per-session SQLite (in-memory, one per Streamlit session, bounded count + TTL)"]
        SYN["data/synthetic/ + cache/ (Embedding_Cache, Output_Cache) — read-only, shared by all sessions"]
        PHOTOS["data/photos/ + metadata.json"]
    end

    P1 --> IO --> DB
    P1 --> MATCH
    P2 --> MATCH --> DB
    P3 --> EVM --> DB
    EVM --> PV
    MATCH --> NORM
    GEN["scripts/generate_caches.py"] --> NORM
    P3 --> DIAG --> LLM
    Home --> EVM
    Home --> DB
    Home --> SHELL
    P1 --> SHELL
    P2 --> SHELL
    P3 --> SHELL
    SHELL --> I18N
    SHELL --> PROFILE

    P4 --> VISION --> LLM
    P5 --> EVM
    P5 --> VISION
    P6 --> REPORT --> LLM

    MATCH --> ST
    MATCH -. demo projects .-> SYN
    DIAG -. demo projects .-> SYN
    VISION -. demo projects .-> SYN
    LLM --> BEDROCK
    LLM --> GEMINI
    DB --> SQLITE
    SYN -. "copied into the session DB on Load demo portfolio" .-> DB
    VISION --> PHOTOS

    CFG --> EVM
    CFG --> PV
    CFG --> NORM
    CFG --> MATCH
    CFG --> LLM
    CFG --> VISION
    I18N --> Home
    I18N --> P1
    I18N --> P2
    I18N --> P3
```

**Layering rule (from structure.md):** pages contain no business logic; they call `src/` functions and render results. `src/evm.py` is pure (no I/O) so it can be property-tested without mocks. `src/llm.py` is the single seam to Amazon Bedrock; every other module reaches Bedrock only through `generate_text` / `analyze_image`.

**Data flow for a Tier 1 session:**
0. On the first page render of a session, the UI helper `current_store()` creates a session id (stored in `st.session_state`) and asks `db.py` for that session's private Data_Store (an empty in-memory SQLite database with the full schema).
1. User uploads WBS, CBS, Change_Order and Snapshot files or clicks "Load demo portfolio" (`io.py` or demo loader → `db.py`). Every write goes to that session's own Data_Store. "Load demo portfolio" copies the bundled demo files into the session database; the shared Embedding_Cache and Output_Cache are only read.
2. `matching.py` assigns each Cost_Item to one Work_Package (live model for user uploads, Embedding_Cache for demo projects), stores the top-1 and the top-3 candidates through `db.py`, and uses `normalizer.py` for every embedding text.
3. `evm.py` reads projects, packages, Cost_Items, matches, Change_Orders and Weekly_Snapshots from `db.py`, calls `pv.py` for the calendarized PV, and computes metrics, Project_State and the weekly series on demand (not persisted, always recomputed from current data).
4. `Home.py` (Portfolio_Board and Table_View) and the detail page render `evm.py` output, including the S_Curve chart and the Change_Order list; `diagnosis.py` turns the metrics into prose via `llm.py` (or reads `Output_Cache` in Demo_Mode).

**Data flow for a Tier 2 session (builds on the above):**
5. `vision.py` compares a photo against the Work_Package's reported percent (via `llm.py` or `Output_Cache`) and stores a Discrepancy flag.
6. `5_Progress_Report.py` saves a Progress_Report (with `reported_by` and `reported_role` from the Session_Profile), updates the Work_Package percent, appends a Weekly_Snapshot that carries forward the previous `actual_cost_usd`, moves the project `status_date` to the report date when it is later (same transaction, never backwards), triggers `evm.py` recompute at that one data date and, if a photo is attached, `vision.py`.
7. `report.py` assembles a weekly Site_Report from `evm.py`, `vision.py` and `db.py` data, via `llm.py` or `Output_Cache`, and `Report_Exporter` renders it to Markdown/HTML.

**Session isolation (applies to every flow above).**

```mermaid
graph LR
    A["Session A (st.session_state: session_id A)"] --> RA["SessionRegistry"]
    B["Session B (st.session_state: session_id B)"] --> RA
    RA --> SA["Store A: private in-memory SQLite + lock"]
    RA --> SB["Store B: private in-memory SQLite + lock"]
    C["Embedding_Cache / Output_Cache (immutable, read-only)"] --> SA
    C --> SB
```

- The `SessionRegistry` in `db.py` maps `session_id` to a `SessionStore`. Each store owns exactly one connection, which is never handed to another session and never held in a module-level global of its own.
- The registry is bounded: at most `MAX_SESSIONS` stores (default 20) and an idle TTL of `SESSION_TTL_SECONDS` (default 1800). On each access the registry evicts expired stores, and when full it evicts the least recently used store. Eviction closes the connection and, if the file fallback is in use, deletes the temp file.
- A demo portfolio in SQLite is a few thousand rows, so one in-memory store is well under 5 MB. 20 stores plus the loaded app stay inside the 1 GB budget (Req 19.10), provided the Embedding_Model is not loaded for demo sessions.
- If a session's store was evicted or the server restarted, the next access creates a new empty store and the page shows the "session expired" message with the "Load demo portfolio" action (see Error Handling).

## Components and Interfaces

### Tier 1 components

**`src/config.py` — Threshold_Config**
Single source of truth for: state thresholds (0.95, 0.85, 1.15), confidence band limits (0.80, 0.60), discrepancy margin (15), Session_Rate_Limit, `MAX_SESSIONS` (20), `SESSION_TTL_SECONDS` (1800), `SESSION_DB_MODE` ("memory" or "file"), Embedding_Model name, `LLM_PROVIDER` default (`gemini`; accepted `bedrock`, `gemini`), Bedrock and Gemini model identifiers, `BEDROCK_REGION_DEFAULT` (`us-east-2`), Status_Date default, `PV_DISTRIBUTION` (`linear` default), `TOP3_ACCURACY_TARGET` (0.85, never lowered) and the abbreviation list. Plain module-level constants or a frozen dataclass, imported everywhere else instead of literals.

```python
@dataclass(frozen=True)
class AbbreviationEntry:
    abbr: str            # e.g. "Sold."
    expansion: str       # e.g. "soldadura"
    case_sensitive: bool # True for "END"

ABBREVIATIONS: tuple[AbbreviationEntry, ...] = (...)   # at least Sold., Mov., Inst., Tub., END, Ing.
def validate_abbreviations(entries) -> None: ...        # raises ConfigError naming the entry whose expansion contains an abbreviation (Req 27.5)
```
`validate_abbreviations` runs when `config.py` is imported, so an invalid list stops the app at start with a message that names the offending entry. This also guarantees the normalizer is idempotent.

**`src/db.py` — Data_Store access (per session)**
```python
@dataclass
class SessionStore:
    session_id: str
    conn: sqlite3.Connection      # private to this session, never shared
    lock: threading.RLock         # Streamlit may run reruns on different threads
    created_at: float
    last_access: float

# Session lifecycle (no module-level global connection; the registry holds many stores, one per session)
def get_store(session_id: str) -> tuple[SessionStore, bool]: ...   # (store, created_new); creates empty store with schema, evicts expired/LRU
def close_store(session_id: str) -> None: ...                       # close connection, delete temp file if any
def evict_expired(now: float | None = None) -> int: ...            # TTL sweep, returns number evicted
def seed_demo(store: SessionStore, bundle: DemoBundle) -> None: ... # one transaction: replace demo rows, keep non-demo rows
def load_demo_bundle() -> DemoBundle: ...                           # reads data/synthetic/ + caches once; returns immutable data

# Data access: every function takes the session's store explicitly
def init_schema(conn: sqlite3.Connection) -> None: ...
def upsert_project(store: SessionStore, ...) -> int: ...
def upsert_work_packages(store: SessionStore, project_id: int, rows: list[dict]) -> None: ...
def upsert_cbs_rows(store: SessionStore, project_id: int, rows: list[CbsRow]) -> None: ...   # Chapter_Rows and Cost_Items
def save_matches(store: SessionStore, rows: list[MatchRecord]) -> None: ...                  # top-1 row plus 3 candidate rows per Cost_Item
def save_change_orders(store: SessionStore, project_id: int, rows: list[ChangeOrderRecord]) -> None: ...
def get_change_orders(store: SessionStore, project_id: int) -> list[ChangeOrderRecord]: ...
def save_snapshots(store: SessionStore, project_id: int, rows: list[SnapshotRecord]) -> None: ...  # insert only
def append_snapshot(store: SessionStore, row: SnapshotRecord) -> None: ...                         # used by submit_progress_report
def advance_status_date(store: SessionStore, project_id: int, new_date: date) -> date: ...         # sets status_date = max(current, new_date); returns the result; used by submit_progress_report
def get_snapshots(store: SessionStore, project_id: int) -> list[SnapshotRecord]: ...
# No update or delete function exists for Weekly_Snapshots (Req 26.4).
def get_project(store: SessionStore, project_id: int) -> ProjectRecord: ...
def list_projects(store: SessionStore) -> list[ProjectRecord]: ...
def get_work_packages(store: SessionStore, project_id: int) -> list[WorkPackageRecord]: ...
def get_cbs_rows(store: SessionStore, project_id: int) -> list[CbsRow]: ...
def get_cost_items(store: SessionStore, project_id: int) -> list[CostItemRecord]: ...         # row_type == "item" only
def get_matches(store: SessionStore, project_id: int) -> list[MatchRecord]: ...
def run_in_transaction(store: SessionStore, fn: Callable[[sqlite3.Connection], T]) -> T: ...  # takes store.lock, rollback on exception
```
- All callers go through this module only (Req 14.3). No function in `db.py` opens a connection by path or reads a global connection; the only way to reach data is a `SessionStore` obtained from `get_store(session_id)`. A connection is never passed between sessions.
- The app layer helper `current_store()` (in `app/`) reads or creates `session_id` (a `uuid4` string) in `st.session_state` and calls `get_store`. If `created_new` is true for a session that already had data (evicted or restarted), it shows the session-expired message.
- Storage mode: in-memory SQLite (`sqlite3.connect(":memory:", check_same_thread=False)`) by default. If a configuration flag `SESSION_DB_MODE="file"` is set, the store uses a temp file under a dedicated directory created with `tempfile.mkdtemp`, named by session id. `close_store`, TTL eviction and a sweep of that directory at process start delete the files. No absolute path is committed or stored in a table (Req 16.10).
- `run_in_transaction` holds `store.lock` and wraps multi-table writes so a failure leaves prior data of that session untouched (Req 14.5).
- `seed_demo` copies rows from the immutable `DemoBundle` into the session database. The bundle (demo WBS/CBS rows, Embedding_Cache matches, Output_Cache outputs) is loaded once per process, held as tuples and read-only mappings, and is never written to by any session.

**`src/io.py` — Schema_Validator, File_Parser, File_Printer**
```python
@dataclass
class ValidationError:
    row: int | None
    column: str | None
    message: str

ISO_DATE_FORMAT = "%Y-%m-%d"
def parse_iso_date(value: object, row: int, column: str) -> tuple[date | None, ValidationError | None]: ...
    # str: strict regex ^\d{4}-\d{2}-\d{2}$ then datetime.strptime; anything else -> error
    #   "Row {row}, column {column}: expected date format YYYY-MM-DD, got '{value}'"
    # datetime/date/pd.Timestamp (Native_Date_Cell) -> accepted; never calls dateutil or any locale parser

def validate_wbs(df: pd.DataFrame) -> list[ValidationError]: ...            # scope_description optional; ISO dates; unique wbs_code per project
def validate_cbs(df: pd.DataFrame, known_project_ids: set[str]) -> list[ValidationError]: ...   # includes validate_cbs_hierarchy
def validate_cbs_hierarchy(rows: list[CbsRow]) -> list[ValidationError]: ...
def validate_change_orders(df, packages_by_project: dict[str, dict[str, WorkPackageRecord]]) -> list[ValidationError]: ...
def validate_snapshots(df, packages_by_project: dict[str, dict[str, WorkPackageRecord]]) -> list[ValidationError]: ...
@dataclass(frozen=True)
class BudgetTotalWarning:
    project_id: str
    cbs_total: float      # sum of Cost_Item totals, USD
    wbs_total: float      # sum of Work_Package budgets, USD
    difference: float     # cbs_total - wbs_total

def check_budget_totals(cbs_rows: list[CbsRow], packages: list[WorkPackageRecord], tolerance: float = 0.01) -> list[BudgetTotalWarning]: ...
    # one warning per project whose |cbs_total - wbs_total| > tolerance; pure, never raises, never blocks a write
def parse_wbs_file(file) -> list[WorkPackageRecord]: ...
def parse_cbs_file(file) -> list[CbsRow]: ...                                 # Chapter_Rows and Cost_Items
def parse_change_order_file(file) -> list[ChangeOrderRecord]: ...
def parse_snapshot_file(file) -> list[SnapshotRecord]: ...
def print_wbs(records: list[WorkPackageRecord]) -> str:  # CSV text, scope_description column always written
def print_cbs(rows: list[CbsRow]) -> str: ...            # chapters before their children
def print_change_orders(records: list[ChangeOrderRecord]) -> str: ...
def print_snapshots(records: list[SnapshotRecord]) -> str: ...
```
Validation always runs before any `db.py` write (Req 1.4); `validate_*` returns a list (empty = valid) so the caller can display every error at once (Req 1.7).

**BOQ hierarchy validator (Req 1.14-1.18).** `validate_cbs_hierarchy` works on parsed rows in this order:
1. Code form by regex: `^\d+\.$` (chapter), `^\d+\.\d+$` (sub-chapter), `^\d+\.\d+\.\d+$` (line item). The row type follows from the form. Codes are unique per project.
2. Parent existence: the parent of `N.N` is `N.`, the parent of `N.N.N` is `N.N`, both in the same project.
3. Row fields: a Chapter_Row has empty `unit`, `quantity`, `unit_price`; a Cost_Item has a non-empty `unit`, `quantity > 0` and a `unit_price`.
4. `abs(total - quantity * unit_price) <= 0.01` for each Cost_Item, with the stated and expected total in the error message.
5. For each Chapter_Row, `abs(total - sum(direct children totals)) <= 0.01`, evaluated from the deepest level up, with the stated and expected total in the error message.
6. `amount` absent or within 0.01 of `total`; the parser stores `amount = total`.
Errors from every check are collected, not just the first.

**ISO_Date rules (Req 1.24-1.28, 25.14, 26.11).** Every date column goes through `parse_iso_date`: `planned_start` and `planned_finish` in `validate_wbs`, `date` in `validate_change_orders`, `snapshot_date` in `validate_snapshots`, and any later date column. Readers load date columns as raw text (`dtype=str` for CSV, `converters` or `dtype=object` for .xlsx) so pandas never auto-parses "3/11/25" with a locale guess. A string is accepted only when it matches `YYYY-MM-DD` and is a real calendar date; a `datetime`, `date` or `Timestamp` from an .xlsx Native_Date_Cell is accepted and stored as ISO text. Each error names the row, the column and `YYYY-MM-DD`. The printers write dates with `date.isoformat()`, so parse, print, parse is stable. The `planned_finish` before `planned_start` check (Req 1.6) runs only for rows whose two dates parsed.

**Duplicate codes (Req 1.29-1.31).** `validate_cbs_hierarchy` step 1 groups Cost_Item rows by (`project_id`, `code`) and reports every group of size above 1 with the project id, the code and all row numbers. `validate_wbs` does the same for (`project_id`, `wbs_code`). The same code in two projects is not an error.

**WBS and scope.** The required WBS columns are `project_id`, `wbs_code`, `wbs_name`, `budget`, `planned_start`, `planned_finish`, `percent_complete`. A missing `scope_description` column or an empty value yields an empty string. `print_wbs` always writes the column, so parse, print, parse is stable (Req 1.11, 1.20, 1.21). Floats print with `repr`, so numbers round-trip exactly.

**Budget-total warning (Req 1.22, 1.23).** `check_budget_totals` sums `total` over Cost_Items (Chapter_Rows excluded, so nothing is counted twice) and `budget` over Work_Packages per project, and emits a `BudgetTotalWarning` only when the absolute difference exceeds 0.01 USD. The upload page calls it after each successful WBS or CBS store, once both files of a project are present, and renders `st.warning` with the CBS_Total, the WBS_Total and the signed difference, all in USD. The data is stored regardless.

**Change_Order and snapshot rules.** `validate_change_orders` checks `status in {approved, pending}`, a numeric `amount_usd` of either sign, a valid `date`, unique `co_id` per project, known project and `wbs_code`, and that no package ends with a negative budget when original budget plus all its approved Change_Orders is summed (Req 25.2, 25.3, 25.12, 25.13). `validate_snapshots` checks percent in 0..100, cost >= 0, valid date, known project and code, unique (`wbs_code`, `snapshot_date`), and that the latest snapshot percent of each package equals its WBS `percent_complete` (Req 26.2, 26.3).

**`src/matching.py` — Matcher**
```python
@dataclass(frozen=True)
class Candidate:
    work_package_code: str
    score: float

@dataclass
class MatchRecord:
    cost_item_id: int
    work_package_code: str | None      # top-1, or the manual choice
    score: float                       # top-1 cosine similarity
    band: Literal["high", "review", "unmatched"]
    candidates: tuple[Candidate, ...]  # Top3_Candidates, descending score, at most 3 (fewer if the project has fewer packages)
    manual: bool = False

@dataclass(frozen=True)
class AccuracyReport:
    n: int
    top1: float            # share with top-1 == Ground_Truth
    top3: float            # share with Ground_Truth in the Top3_Candidates
    target: float          # config.TOP3_ACCURACY_TARGET (0.85)
    meets_target: bool     # top3 >= target
    name_only_top1: float  # same measure, package text = normalized name only (scope_description ignored)
    name_only_top3: float
    name_only_meets_target: bool  # name_only_top3 >= target

def package_embedding_text(name: str, scope_description: str | None) -> str: ...   # normalizer applied; name alone when scope is blank
def item_embedding_text(description: str) -> str: ...                              # normalizer applied
def match_project(project_id: int, use_cache: bool) -> list[MatchRecord]: ...
def band_for_score(score: float) -> str: ...  # reads Threshold_Config
def top_candidates(scores: Sequence[float], codes: Sequence[str], k: int = 3) -> tuple[Candidate, ...]: ...
def compute_accuracy(matches: Mapping[str, MatchRecord], ground_truth: Mapping[str, str],
                     name_only_matches: Mapping[str, MatchRecord]) -> AccuracyReport: ...
    # name_only_matches come from matching with package_embedding_text(name, None); no data or abbreviation edit
```
`match_project` reads from the Embedding_Cache when `use_cache=True` (demo projects) and never imports `sentence_transformers` in that path (Req 19.2). For live projects it loads the model lazily through a `st.cache_resource`-wrapped loader (Req 19.4/19.5), embeds `item_embedding_text` and `package_embedding_text`, computes cosine similarity, and returns one `MatchRecord` per Cost_Item with its Top3_Candidates, preserving any row already flagged `manual=True` (Req 6.4). Chapter_Rows never reach the Matcher. The top-1 is always `candidates[0]`. A band depends only on the top-1 score.

`package_embedding_text` and `item_embedding_text` are the only places that build embedding input. `scripts/generate_caches.py` and the live path import them, so the text composition and the normalizer cannot diverge (Req 19.13, 27.3). `compute_accuracy` is also the only accuracy implementation; the cache script, the Match page and the accuracy test call it.

**Accuracy loop (Req 4.10, 4.16, 4.17).** The cache script computes `AccuracyReport`, writes `accuracy.json` next to the embeddings, and rewrites the README block between `<!-- ACCURACY:START -->` and `<!-- ACCURACY:END -->` with the measured Top1 and Top3 and the 85 percent target. When `meets_target` is false it prints the shortfall and the measured values and exits with status 0, so the owner decides next steps: improve the generator Scope_Descriptions and `ABBREVIATIONS`, then rerun. The constant `TOP3_ACCURACY_TARGET` stays 0.85. The Match page shows Top1, Top3 and the target in demo mode. The script also matches every Cost_Item against name-only package texts, and `accuracy.json`, the README block and the Match page show the name-only Top1 and Top3 next to the name-plus-scope figures, each pair labeled (Req 4.19-4.21, 19.14).

**`src/normalizer.py` — Abbreviation_Normalizer (pure)**
```python
def normalize(text: str, entries: Sequence[AbbreviationEntry] = config.ABBREVIATIONS) -> str: ...
```
One compiled alternation regex over all entries, longest abbreviation first, applied once per call. Each abbreviation matches only as a whole token: `(?<!\w)` before and `(?!\w)` after, with the escaped abbreviation (so `Sold.` matches `Sold.` but not `xSold.` and `END` does not match `ENDURO`). Entries marked `case_sensitive` keep their case; others match with `re.IGNORECASE`. The function then collapses whitespace. It never changes the stored text (Req 27.4); only the embedding input is normalized. Idempotence (Req 27.6) holds because `validate_abbreviations` guarantees no expansion contains an abbreviation as a whole token and the replacement is a single pass.

**`src/evm.py` — EVM_Engine (pure, typed, no I/O)**
```python
@dataclass
class PackageMetrics:
    code: str; bac: float; pv: float; ev: float; ac: float        # bac = current budget at the Status_Date
    cv: float; sv: float; cpi: float | None; spi: float | None
    eac: float | None; etc: float | None; vac: float | None; tcpi: float | None

@dataclass
class ProjectMetrics:
    bac: float                  # BAC_current at the Status_Date
    bac_original: float
    approved_total: float       # Approved_Total, may be negative
    pending_total: float        # Pending_Total
    pv: float; ev: float; ac: float
    pv_unmatched: float         # PV of Unmatched Cost_Items, included in pv
    cv: float; sv: float; cpi: float | None; spi: float | None
    eac: float | None; etc: float | None; vac: float | None; tcpi: float | None
    packages: list[PackageMetrics]

@dataclass(frozen=True)
class WeeklyPoint:
    date: date
    bac: float; pv: float; ev: float; ac: float
    cpi: float | None; spi: float | None

def bac_current(bac_original: float, change_orders: Sequence[ChangeOrderInput], on: date) -> float: ...
def current_budget(package: WorkPackageInput, change_orders: Sequence[ChangeOrderInput], on: date) -> float: ...
def latest_snapshot_on_or_before(snapshots: Sequence[SnapshotInput], code: str, on: date) -> SnapshotInput | None: ...
def compute_package_metrics(package: WorkPackageInput, matched_total: float, change_orders: Sequence[ChangeOrderInput],
                            snapshot: SnapshotInput | None, status_date: date, dist: str) -> PackageMetrics: ...
def compute_project_metrics(packages: list[WorkPackageInput], cost_items: list[CostItemInput], matches: Mapping[str, str | None],
                            change_orders: list[ChangeOrderInput], snapshots: list[SnapshotInput], status_date: date,
                            dist: str = config.PV_DISTRIBUTION) -> ProjectMetrics: ...
def compute_weekly_series(packages, cost_items, matches, change_orders, snapshots, status_date, dist) -> list[WeeklyPoint]: ...
def classify_state(cpi: float | None, spi: float | None, eac: float | None, bac: float) -> Literal["alive", "zombie", "flatline", "undetermined"]: ...
def main_variance_driver(packages: list[PackageMetrics]) -> PackageMetrics: ...
def top_k_by_variance(packages: list[PackageMetrics], k: int) -> list[PackageMetrics]: ...
```
`None` represents an Undefined_Metric (Req 8); the UI layer renders `None` as "n/d" (single rendering helper `format_metric`). Raises `ValueError` naming the offending field for negative amounts or percent outside 0-100 (Req 8.7); never raises for a zero denominator (Req 8.8). Change_Order amounts are the one signed input: a negative `amount_usd` is valid, while a negative resulting package budget is rejected at upload.

**Metrics at the Status_Date.**
- `bac = bac_current(bac_original, change_orders, status_date)`. Only `status == "approved"` and `co.date <= status_date` count. Pending orders and approved orders dated later are ignored (Req 7.18, 25.6, 25.7).
- Package current budget uses the same filter on the package code. EV = sum of current budget x `percent_complete` / 100.
- Package AC is the `actual_cost_usd` of the latest snapshot on or before the Status_Date (0 without a snapshot, so CPI is "n/d", Req 26.6). Project AC is the sum of package ACs.
- PV is `pv.project_pv(...)` at the Status_Date: matched Cost_Item totals per package plus Unmatched totals over the project duration (calendarized budget) plus the full amounts of the approved Change_Orders dated on or before the Status_Date.
- `compute_weekly_series` evaluates the same formulas at each snapshot date of the project, with `bac`, current budgets and snapshots taken as of that date (Req 26.5). Package percent is the latest snapshot percent on or before the date (0 without one).

**`src/pv.py` — calendarized PV (pure, no I/O)**
```python
Distribution = Literal["linear", "front_loaded", "back_loaded", "s_curve"]

def cdf(t: float, dist: Distribution) -> float: ...                       # F(t): t, 1-(1-t)^2, t^2, 3t^2-2t^3; clamps t to 0..1
def fraction_at(d: date, start: date, finish: date, dist: Distribution) -> float: ...
    # 0 before start, 1 after finish, else F(k/N) with k = (d - start).days + 1 and N = (finish - start).days + 1
def spread_amount(total: float, start: date, finish: date, dist: Distribution) -> dict[date, float]: ...
    # daily amounts total * (F(k/N) - F((k-1)/N)); they sum to total within float error (Req 7.16)
def project_pv(on: date, package_totals: Mapping[str, float], package_dates: Mapping[str, tuple[date, date]],
               unmatched_total: float, project_dates: tuple[date, date],
               change_orders: Sequence[ChangeOrderInput], dist: Distribution) -> PvBreakdown: ...
def pv_series(start: date, end: date, ..., dist: Distribution) -> list[tuple[date, float]]: ...   # daily cumulative PV for the S_Curve
```
`project_pv` computes, per package, `matched_total x fraction_at(on, ...)`, then `unmatched_total x fraction_at(on, project_start, project_finish, ...)`, then for each Change_Order with `status == "approved"` and `co.date <= on` adds `co.amount` in full (no `fraction_at`). The Change_Order term is 0 before its date and the whole amount from its date, so the cumulative curve jumps by exactly `co.amount` on that date, the step required by A7 and A8. A package's PV is its calendarized budget plus the full amounts of its effective Change_Orders. After the latest planned finish every fraction is 1, so PV equals the sum of Cost_Item totals plus effective Change_Orders, which equals BAC_current when the Cost_Item totals sum to BAC_original (Req 7.17). A package without dates is rejected earlier by the Schema_Validator, and an empty project has PV 0. Approved orders dated after `on` are excluded by the date test and pending ones by the status test. The S_Curve PV line for dates after the Status_Date therefore shows the approved future orders as steps on their dates, while the Status_Date metrics exclude them.

Monotonicity (Req 7.15). The calendarized part never decreases because every Cost_Item total is non-negative and `F` is non-decreasing. The Change_Order part changes only on Change_Order dates, by the signed amount. Hence for d1 < d2: `PV(d2) - PV(d1) >= sum(amount of deductive approved Change_Orders with d1 < date <= d2)`. When no approved Change_Order is deductive the right side is 0 and PV is monotonic non-decreasing. With a deductive order PV is not monotonic: it drops by exactly that amount on its date (and rises with the calendarized part otherwise).

**`src/diagnosis.py` — Diagnosis_Generator, Diagnosis_Validator**
```python
@dataclass
class CheckedNumber:
    value: float
    kind: Literal["money", "percent", "index"]

def build_context(metrics: ProjectMetrics, state: str, driver: PackageMetrics, discrepancy: DiscrepancyInfo | None) -> dict: ...
    # context = {"money": {eac, bac_current, bac_original, approved_total, pending_total, ...}, "percent": {...}, "index": {...},
    #            "identifiers": [wbs codes, package names, cost descriptions]}
def extract_checked_numbers(text: str) -> list[CheckedNumber]: ...
def validate_numbers(text: str, context: dict) -> bool: ...
def generate_diagnosis(project_id: int, language: str, demo_mode: bool) -> str: ...
def template_diagnosis(context: dict, language: str) -> str: ...
```
`extract_checked_numbers` returns only three kinds of numbers: monetary amounts (a number with `$`, `USD` or `US$`, or a magnitude suffix such as M/MM/million/millones), percentages (a number followed by `%`), and EVM indices (a number directly after the labels CPI, SPI or TCPI). All other numbers are out of scope and never cause a rejection: WBS codes such as 3.2, kilometers, pipe sizes in inches, dates and counts. `validate_numbers` checks each in-scope number, rounded to the displayed precision of its kind (money 0 decimals, percent 0 decimals, index 2 decimals), against the rounded values of the same kind in `context`. A number is also accepted if it appears as a numeric token in any entry of `context["identifiers"]` (WBS codes, package names and cost descriptions passed in the context). Change_Order totals (`approved_total`, possibly negative, and `pending_total`) are money values in the context; money comparison uses the absolute value, so a text that writes a deductive total as "a reduction of USD 40,000" matches the context value -40,000 (Req 12.2). The same validator is used for the site report (Req 23.9, 23.13). `generate_diagnosis` calls `llm.generate_text`, validates, retries once on failure, then falls back to `template_diagnosis` (Req 12.6/12.7). Undefined metrics are dropped from `context` before it reaches the LLM (Req 8.6).

**`src/llm.py` â€” LLM_Client (two providers behind one interface)**
```python
def generate_text(prompt: str, language: str, max_tokens: int = 400) -> str: ...
def analyze_image(image_bytes: bytes, prompt: str) -> LLMVisionResult: ...   # visible_progress, description, provider, model_id
def active_provider() -> str: ...          # "gemini" | "bedrock"
def last_call_info() -> LLMCallInfo | None  # provider and model_id of the latest text call
```
`LLM_PROVIDER` is read from `os.environ` / `st.secrets` and falls back to `config.LLM_PROVIDER` (`gemini`). Any other value raises `LLMConfigError` naming the accepted values (Req 12.12). Two private adapters implement one internal contract `complete(model_id, system, parts, max_tokens) -> str`:
- **Bedrock adapter:** `boto3` `bedrock-runtime` Converse API, model `config.BEDROCK_*_MODEL_ID` (`amazon.nova-lite-v1:0`), region from `AWS_REGION` (default `us-east-2`), credentials `AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY` (+ optional `AWS_SESSION_TOKEN`).
- **Gemini adapter:** `google-genai` SDK (`genai.Client(api_key=...)`, `client.models.generate_content`), model `config.GEMINI_TEXT_MODEL_ID` / `GEMINI_VISION_MODEL_ID` (a multimodal Flash model), image sent as an inline `Part.from_bytes`, system text as `system_instruction`; credential `GEMINI_API_KEY`. The SDK is imported lazily inside the adapter.

Everything else is shared and provider-neutral: the Session_Rate_Limit counter (one counter, consumed before any call), the vision-response parser (`_parse_vision`), the sanitized error classes (`LLMCredentialsMissingError`, `LLMAuthError`, `LLMRateLimitError`, `LLMCallError`, `LLMConfigError`) and the client factories (`client_factory` per provider, overridable in tests). Each adapter maps its SDK failures to the shared classes by error code or HTTP status (401/403, `PERMISSION_DENIED`, `UNAUTHENTICATED`, `API_KEY_INVALID`, AWS access errors become `LLMAuthError`); the raw exception text is never kept. No credential value is logged or placed in any message (Req 16.11). The Diagnosis_Validator and the Site_Report validation sit above the LLM_Client and are unchanged (Req 12.13). Each result carries `provider` and `model_id` (Req 12.14), which the cache script stores in the Output_Cache.

**`src/i18n.py` — i18n_Dictionary**
```python
STRINGS: dict[str, dict[Literal["en", "es"], str]]
def t(key: str, lang: str) -> str: ...
```

### Tier 2 components

**`src/vision.py` — Vision_Analyzer**
```python
@dataclass
class VisionResult:
    visible_progress: float
    description: str

@dataclass
class DiscrepancyInfo:
    reported_percent: float
    visible_progress: float
    difference: float
    flagged: bool

def analyze_photo(photo_path: str, work_package: WorkPackageInput, demo_mode: bool) -> VisionResult: ...
def is_discrepancy(reported_percent: float, visible_progress: float, margin: float) -> bool: ...
```
`is_discrepancy` is the pure predicate behind Req 20.4/20.5/20.13; `analyze_photo` wraps `llm.analyze_image` (or `Output_Cache` in Demo_Mode), validates the returned `visible_progress` is within 0-100, and discards out-of-range/missing results (Req 20.11).

**`src/report.py` — Site_Report, Report_Exporter**
```python
SECTIONS = ["Estado general", "Avance por paquete", "Hallazgos de inspección", "Partidas sin asignar", "Acciones recomendadas"]

def build_site_report(project_id: int, period_start: date, period_end: date, demo_mode: bool) -> SiteReport: ...
def render_markdown(report: SiteReport) -> str: ...
def render_html(report: SiteReport) -> str: ...
```
`build_site_report` composes the five fixed sections using `evm.py` (state + metrics + `top_k_by_variance(..., k=5)`), `vision.py` (discrepancies in the period), and the Unmatched Cost_Item list from `db.py`, then calls `llm.generate_text` (or `Output_Cache`) to write prose around those computed values, validated the same way as the diagnosis (Req 23.9).

**`src/samples.py` — Sample_Files (Req 1.32-1.34).** `sample_wbs_csv() -> str` and `sample_cbs_csv() -> str` build one small synthetic project in code (`project_id` `SAMPLE-01`, a flowline with 4 Work_Packages and a BOQ with 2 chapters of resource and specialist lines, all dates ISO, CBS_Total equal to WBS_Total) and write it with `io.print_wbs` and `io.print_cbs`. Constants `SAMPLE_WBS_FILENAME` and `SAMPLE_CBS_FILENAME`. The upload page passes the strings to two `st.download_button` widgets placed before the file uploaders. No file is stored in the repository, so the samples cannot drift from the schema. A unit test parses and validates both files and ingests them into a fresh store.
**Home empty state (Req 2.9, 2.10).** `Home.py` shows, when `portfolio_rows(store)` is empty, a primary-type "Load demo portfolio" button that calls `demo.load_demo_portfolio(store)` and then reruns, so the dashboard (Portfolio_Board and Table_View) renders in the same page. The same message and upload-page link stay below the button. With at least one project the button is not rendered.
**Project type labels (Req 10.9, 11.9).** `ui_helpers.project_type_label(type_id)` (pure, in `app/ui_helpers.py`) maps `pipeline`, `flowline`, `compressor_plant`, `separation_battery` and `well_pad` through a `PROJECT_TYPE_LABELS` dictionary; an unknown identifier becomes the identifier with underscores replaced by spaces and the first letter capitalized. The Dashboard table, the detail page header and every other place that prints `project.type` use it.
### Shared UI helpers (`app/`)

- `format_metric(value)` → "n/d" for `None`, else formatted with "USD" suffix where the metric is monetary.
- `fiscal_fantasma(page_key, lang)` → one-line ghost caption rendered at the top of every page.
- `demo_label(lang)` → renders the "Synthetic demo scenario" label on pages and photo checks shown in Demo_Mode (Req 15.12, 20.15).
- `friendly_error(exc, lang)` → catches unexpected exceptions at the page level, logs internally, shows a humor-toned message with a next step, never a stack trace (Req 15.10).
- `build_s_curve_figure(series, status_date, bac_steps, pv_daily=None)` → `SCurve(figure, message_key)` (exactly one is set; `bac_step_points(...)` builds `bac_steps`; `change_order_table(orders, bac_original, status_date)` → `ChangeOrderTable`); the figure is a Plotly figure with daily PV, EV and AC at snapshot dates, a vertical Status_Date marker, BAC_current as a step line on each approved Change_Order date (the PV line steps up or down by the full Change_Order amount on the same date), and the y-axis titled "USD" (Req 11.5, 26.7). With fewer than 2 snapshot dates the page shows the "upload a Snapshot_File or save Progress_Reports" message instead (Req 26.8).
- `change_order_table(project)` → table of `co_id`, `wbs_code`, `description`, `amount_usd`, `status`, `date` with a flag column ("in effect", "not yet in effect", "not counted"), plus BAC_original, BAC_current, Approved_Total and Pending_Total (Req 11.8, 25.9).
- `accuracy_panel(report)` → Top1, Top3 and the 85 percent target on the Match page while Demo_Mode is active, shown whether or not the target is met (Req 4.12, 4.17).
- Match page reassignment control lists the Top3_Candidates (with scores) first, then the remaining packages of the same project; only Review and Unmatched items are offered (Req 4.14, 6.1, 6.8).

### UI shell: language, profile, theme, board, footer (Req 15, 28-31)

The shell is shared by every page through two modules, so no page repeats layout code. Pure rules sit in `src/` and `app/ui_helpers.py` (unit-testable without Streamlit); Streamlit calls sit in `app/chrome.py` and `app/theme.py`.

**Navigation and language (Req 28).** `.streamlit/config.toml` sets `[client] showSidebarNavigation = false`, so Streamlit does not draw its own file-name menu (which cannot be translated). `chrome.sidebar(lang)` draws the menu with `st.page_link` from `chrome.NAV_ITEMS`, an ordered list of `(page_key, file, icon)` for the seven pages (`dashboard` → `Home.py`, `project_upload`, `semantic_match`, `evm_control`, `visual_inspection`, `progress_report`, `site_report`). Labels come from `t("nav.<page_key>", lang)`: English Dashboard, Project Upload, Semantic Match, EVM Control, Visual Inspection, Progress Report, Site Report; Spanish Panel, Carga de proyecto, Match semántico, Control EVM, Inspección visual, Parte de avance, Reporte de obra. Items are drawn with Material icons (`:material/dashboard:`, `upload_file`, `hub`, `monitoring`, `photo_camera`, `edit_note`, `description`). A page whose file does not exist yet is skipped (`Path.is_file()`), so no menu item leads to an unbuilt page (Req 28.4); if `st.page_link` cannot resolve a page (for example when a page runs as the AppTest entry point), the item falls back to a plain label. The language is `st.session_state["lang"]`, default `"en"`, changed by an EN/ES `st.radio` in the sidebar.

**`src/i18n.py`.** Adds the `nav.*`, `tip.*` (one Ghost_Tip per page), `profile.*`, `board.*`, `footer.*` and `role.*` keys. Every key has `en` and `es` (Property 22). `t(key, lang)` falls back to English for an unknown language and returns the key itself for an unknown key, never raises.

**`src/profile.py` — Session_Profile rules (pure, no Streamlit).**
```python
ROLES = ("project_manager", "field_inspector", "cost_controller")   # labels via t("role.<id>", lang)
MAX_NAME_LENGTH = 30
@dataclass(frozen=True)
class Profile:
    name: str
    role: Optional[str]            # None only for Guest
GUEST = Profile("Guest", None)
def validate_profile(name: str, role: Optional[str]) -> tuple[Optional[Profile], list[str]]: ...  # returns (profile, fields_to_fix)
def initials(name: str) -> str: ...          # first letter of up to 2 words, upper case; "" -> "G"
def reported_by(profile: Optional[Profile]) -> tuple[str, Optional[str]]: ...   # (name, role); None -> ("Guest", None)
```
`validate_profile` trims the name, drops control characters, collapses inner spaces, and returns the field names to fix (`"name"`, `"role"`) when invalid. The profile lives only in `st.session_state["profile"]` (a dict of name and role). Nothing is written to the Data_Store except the `reported_by` and `reported_role` text copied into a Progress_Report or Site_Report at save time (Tier 2, in that session's in-memory store). The name never goes into an LLM prompt or an Output_Cache file (Req 29.4, 29.9).

**Profile card and header (Req 29).** `chrome.profile_gate(lang)` is called only by `Home.py`. With no `profile` in the session state it renders the profile card (name input, Role select, "Continue", "Skip as Guest") and calls `st.stop()` after the page header. "Skip as Guest" sets `GUEST` with one click. Other pages never block: `chrome.current_profile()` returns the session profile or `GUEST`. `chrome.header(lang)` renders the initials avatar (a circle drawn with HTML and CSS; the name goes through `html.escape`), "Welcome back, <name>", the Role label and a "Change profile" button that deletes `profile` and reruns.

**Palette and CSS (`app/theme.py`, Req 30).** One frozen `PALETTE` dict is the single source of colors:

| Token | Value | Use |
|---|---|---|
| `background` | `#0F0D14` | page, near-black charcoal |
| `sidebar` | `#151020` | sidebar |
| `surface` | `#1F1533` | dark purple card surface |
| `border` | `#6D3FC4` at 45 % alpha | card border; glow is `0 0 18px` of `#8B5CF6` at 25 % alpha |
| `accent` | `#FF7A1A` | pumpkin orange: primary buttons, active menu item, links |
| `text` / `muted` | `#F4EFFA` / `#BFB5D1` | body text / captions |
| `alive` / `zombie` / `flatline` / `undetermined` | `#7CFF3F` / `#FFB020` / `#FF3B5C` / `#9A90AE` | toxic green, amber, crimson, grey |

A unit test computes the WCAG contrast of `text`, `muted` and each state color against `surface` and `background` and requires at least 4.5:1 (Req 30.4); the hex values above are the starting values and may be tuned to pass. `theme.apply()` injects the custom CSS once per render: rounded cards (`border-radius: 16px`, `padding: 20px`, `gap: 16px`), the glowing border, the orange primary button, sidebar styling, the font stack (`"Inter", "Segoe UI", system-ui, sans-serif`, 16 px base) and the Project_Card, avatar and footer classes. `.streamlit/config.toml` sets the base theme (`base = "dark"`, `primaryColor`, `backgroundColor`, `secondaryBackgroundColor`, `textColor`) from the same values. `ui_helpers.STATE_COLORS` reads from `PALETTE`, so state colors stay consistent on every page (Req 15.3).

**Plotly template.** `theme.plotly_template()` returns a `go.layout.Template` built from the Palette (transparent paper, `surface`-tinted plot area, muted purple grid, same font). `charts.build_s_curve_figure` uses it and styles the series: PV lilac `#B79CFF` solid, EV `alive` green with markers, AC `accent` orange with markers, BAC grey dashed step, Status_Date white dotted. Legend names are "PV (planned value)", "EV (earned value)", "AC (actual cost)", "BAC (current)"; the last point of PV, EV and AC carries a direct text label ("PV", "EV", "AC"), and each series differs by color and line style so the chart is not color-only. The y-axis stays titled "USD" (Req 11.7).

**Portfolio_Board (Req 10).** `ui_helpers.progress_fraction(ev, bac) -> Optional[float]` is pure: `None` when `ev` is `None` or `bac <= 0`, otherwise `ev / bac` clamped to 0..1. `ui_helpers.board_columns(rows) -> dict[str, list[PortfolioRow]]` groups rows by state with `sort_by_severity` inside each group. `PortfolioRow` gains `ev: Optional[float]` (from `ProjectMetrics.ev`). `Home.py` renders three `st.columns` (Alive, Zombie, Flatline) with a count header, one `chrome.project_card(row)` per project (name, Project_Type_Label, a progress bar from `progress_fraction`, CPI, SPI, EAC via `format_metric`, and a "View details" `st.button` keyed by `project_id`). The button stores `selected_project` and calls `st.switch_page("pages/3_EVM_Control.py")`. Undetermined projects appear in a group below the columns. The Table_View (`st.dataframe`, sortable, row selection opens the detail page) follows under the heading "Table view" and is built from the same `rows`.

**Ghost tips and footer (Req 31).** `chrome.fiscal_fantasma(page_key, lang)` renders `t("tip.<page_key>", lang)` in a ghost-styled caption. Tips are at most 140 characters and contain no digits (a test over all keys and both languages). `chrome.footer(lang)` renders `t("footer.built_with", lang)` ("Built with Kiro" / "Hecho con Kiro") and `config.LICENSE_NAME` ("AGPL-3.0", matching the `LICENSE` file) at the bottom of every page. Every page starts with `chrome.page_setup(page_key)` (page config, theme, sidebar, header, title, ghost tip) and wraps its body in `with chrome.page_guard(lang):`, which turns an unexpected exception into the friendly message and draws the footer at the end. Streamlit refuses output after `st.stop()`, so a page that stops early (empty state, profile card) calls `chrome.stop_page(lang)`, which draws the footer and then stops.

### Progress charts and help panel (Req 32, 33)
**Percent series (`src/progress_series.py`, pure, no I/O).** `percent_series(weekly, pv_daily, status_date) -> PercentSeries` returns `planned: list[(date, pct)]` (pv / BAC_current at each daily date, 0..100) and `actual: list[(date, pct)]` (EV / BAC_current at each Weekly_Snapshot date on or before the Status_Date), plus `gap_points: Optional[float]` = actual at the last actual date minus planned at the same date, rounded to one decimal, and `gap_date`. `gap_label_key(gap)` returns `"ahead"`, `"behind"` or `"on_plan"`. A date with BAC_current <= 0 yields no point. AC never enters this module.
`detail.build_series_data` extends `pv_daily` so it runs from the project start to the planned finish (the latest of the package finish dates and the Status_Date) and adds `bac_by_date` so Planned % divides by BAC_current at each date. The existing S_Curve inputs are not changed.
**Chart (`app/charts.py`).** `build_percent_figure(percent_series, status_date, lang)` builds the "Physical progress (%)" figure: Planned % line, Actual % line with markers and `"{:.1f}%"` text labels, y-axis fixed to 0..100, a Status_Date marker and an annotation with the gap callout. `build_s_curve_figure` is unchanged and is the "Cost performance (USD)" view. `chrome.progress_chart(data, status_date, lang, key)` renders `st.radio` (horizontal, `help=` tooltip per view) and the chosen figure with the physical-progress caption; pages 3 and 6 call it (page 6 shows it above the report text, with its own widget key).
**Mascot (`app/mascot.py`).** `mascot_svg(size, title)` returns an original inline SVG string (ghost body, hard hat, vest with two reflective stripes, clipboard) whose fills come from `theme.PALETTE` (new tokens `hardhat`, `vest`, `reflective`). `chrome.fiscal_fantasma` and `chrome.empty_state` render it beside the text. No external image, no third-party character.
**Help panel (`src/glossary.py` + `chrome.help_panel`).** `GLOSSARY_TERMS` is an ordered tuple of `(term_label, i18n_key)`; every key is an existing `help.*` key (reuse of the tooltip text) except `help.s_curve` and `help.physical_progress`, added to `src/i18n.py`. `glossary_entries(lang)` returns `[(label, text)]` with thresholds filled by `ui.metric_help`. `chrome.sidebar` draws the panel in a `st.expander("Ask Fiscal Fantasma")` with the mascot, so every page has it. Tests check that all terms have non-empty EN and ES text.
### Scripts (dataset generator and caches)

**`scripts/generate_synthetic.py` — Dataset_Generator.** Deterministic for a seed. Output in `data/synthetic/`: WBS, CBS (BOQ), `change_orders.csv`, `snapshots.csv`, ground-truth files (Cost_Item to `wbs_code`, `wbs_code` to Construction_Stage) and the dataset metadata (Status_Date, Currency). Steps per project:
1. Pick the stage list (all six for pipelines and flowlines; a subset for plants and batteries) and create Work_Packages per stage with Spanish names and an optional-but-written Scope_Description.
2. **Dates precedence (Req 3.18).** Planned start and finish are generated stage by stage with `start[i] >= start[i-1]` and `finish[i] >= finish[i-1]`, independent of WBS code order.
3. **Percent precedence (Req 3.19, 3.20).** Targets are drawn so percent is non-increasing along the stage order. Photo-linked packages (P01, P03, P05, P07) keep `reported_progress` unchanged (Req 3.7, 3.25) and act as fixed inputs; the generator clamps its other draws around them and stops with a message naming project, package and rule if no valid assignment exists.
4. **BOQ lines (Req 3.15-3.17).** Chapters and sub-chapters with resource lines (hours, days, m3, ton-km) and specialist lines (soldadura, END, prueba hidrostatica for pipelines and flowlines). Quantities and unit prices are scaled so that the sum of Cost_Item totals equals BAC_original within 0.01 USD. Chapter totals are computed bottom-up. Each line is assigned one Work_Package, recorded in the ground truth.
5. **Snapshots (Req 3.21).** For each package, between 12 and 20 weekly snapshots ending on the Status_Date. `actual_percent` follows a non-decreasing path ending at the package `percent_complete`. `actual_cost_usd` follows a non-decreasing path ending at the target AC, chosen from the package CPI target so the project state is reached by construction. Photo-linked packages use the same path logic with their fixed final percent.
6. **Change_Orders (Req 3.22, 3.23).** At least one project with approved orders (including one deductive and one dated after the Status_Date) and one with pending orders. After adding them, the generator recomputes BAC_current and the states with `src/evm.py`; if the Alive >= 1, Zombie >= 3, Flatline >= 2 counts or the P03 Flatline break, it retunes the AC targets deterministically and stops with a message if it cannot satisfy them. Photo values never change.

**`scripts/generate_caches.py` — Embedding_Cache.** Builds embedding texts with `package_embedding_text` and `item_embedding_text` (the same functions as the live Matcher), embeds on CPU, computes top-1 and Top3_Candidates per Cost_Item, bands from `band_for_score`, then `compute_accuracy` against the ground truth. Writes `embeddings.npz`, `matches.json` (one record per Cost_Item with code, score, band and candidates), `accuracy.json` (`n`, `top1`, `top3`, `target`, `meets_target`) and the README accuracy block. Prints the shortfall when `top3 < target`.

**`scripts/generate_output_cache.py` — Output_Cache.** Diagnoses (es, en) use the new context (BAC_original, BAC_current, Approved_Total, Pending_Total). Every entry in `diagnoses.json`, `photo_checks.json` and `site_reports.json` stores `provider` and `model_id` (Req 13.9). Photo checks call the real vision model of the selected provider (task 2.3 stays on hold until credentials of that provider exist). Site reports follow in Tier 2.

## Data Models

SQLite schema, created by `db.init_schema` for each new session store (Req 14.2). Every session has its own copy of these tables in its own in-memory database; no `data/app.db` file is shared or committed:

```mermaid
erDiagram
    PROJECT ||--o{ WORK_PACKAGE : has
    PROJECT ||--o{ CBS_ROW : has
    PROJECT ||--o{ CHANGE_ORDER : has
    PROJECT ||--o{ WEEKLY_SNAPSHOT : has
    CBS_ROW ||--o| MATCH : "item matched by"
    MATCH ||--o{ MATCH_CANDIDATE : "lists top 3"
    WORK_PACKAGE ||--o{ MATCH : receives
    WORK_PACKAGE ||--o{ CHANGE_ORDER : "budget modified by"
    WORK_PACKAGE ||--o{ WEEKLY_SNAPSHOT : "tracked weekly by"
    WORK_PACKAGE ||--o{ PROGRESS_REPORT : tracked_by
    PROGRESS_REPORT ||--o| WEEKLY_SNAPSHOT : appends
    PROGRESS_REPORT ||--o| PHOTO_CHECK : triggers

    PROJECT {
        int id PK
        string project_id
        string name
        string type
        date status_date
        bool is_demo
    }
    WORK_PACKAGE {
        int id PK
        int project_id FK
        string wbs_code
        string wbs_name
        string scope_description "optional, empty string when absent"
        float budget "original budget in USD"
        date planned_start
        date planned_finish
        float percent_complete
    }
    CBS_ROW {
        int id PK
        int project_id FK
        string code "N. or N.N or N.N.N, unique per project"
        string parent_code "null for chapters"
        string row_type "chapter or item"
        string description
        string unit "null for chapters"
        float quantity "null for chapters"
        float unit_price "null for chapters"
        float total
        float amount "equals total"
    }
    MATCH {
        int id PK
        int cbs_row_id FK "row_type item only"
        string work_package_code "top-1 or manual choice"
        float score "top-1 score"
        string band
        bool manual
    }
    MATCH_CANDIDATE {
        int id PK
        int match_id FK
        int rank "1 to 3"
        string work_package_code
        float score
    }
    CHANGE_ORDER {
        int id PK
        int project_id FK
        string wbs_code
        string co_id "unique per project"
        string description
        float amount_usd "negative for deductive"
        string status "approved or pending"
        date co_date
    }
    WEEKLY_SNAPSHOT {
        int id PK
        int project_id FK
        string wbs_code
        date snapshot_date "unique per wbs_code"
        float actual_percent
        float actual_cost_usd "cumulative"
    }
    PROGRESS_REPORT {
        int id PK
        int work_package_id FK
        date report_date
        float percent_complete
        string comment
        string photo_path
    }
    PHOTO_CHECK {
        int id PK
        int progress_report_id FK
        float visible_progress "AI estimate"
        string description
        bool discrepancy_flagged
        string model_id "vision model that produced the result"
        string provider "bedrock or gemini"
    }
```

Notes:
- `project_id` (string, from the uploaded file) is distinct from the internal `id` (integer PK); CBS/WBS files reference the string id.
- `total`, `amount`, `unit_price`, `budget` and `amount_usd` are USD floats; no separate currency column. `Currency` is a fixed constant documented in the glossary and enforced by the Schema_Validator.
- `CBS_ROW` holds Chapter_Rows and Cost_Items. Only `row_type = "item"` rows have a `MATCH`. The ERD name `COST_ITEM` of the earlier design is now the item subset of `CBS_ROW`.
- `MATCH` has one row per Cost_Item (top-1 or the manual choice). `MATCH_CANDIDATE` keeps the 3 ranked candidates and scores for the Match page. A manual reassignment sets `MATCH.work_package_code` and `manual = 1` and leaves the candidates unchanged.
- `CHANGE_ORDER` and `WEEKLY_SNAPSHOT` have unique keys (`project_id`, `co_id`) and (`project_id`, `wbs_code`, `snapshot_date`). `WEEKLY_SNAPSHOT` is insert-only: `db.py` has no update or delete for it (Req 26.4).
- A `PROGRESS_REPORT` appends one `WEEKLY_SNAPSHOT` dated on the report date, with the reported percent and the previous cost carried forward (0 without an earlier snapshot). The report has no cost field.
- `PHOTO_CHECK.model_id` and `PHOTO_CHECK.provider` record the model and provider that produced the visible-progress estimate (Req 20.12, 20.14). It is null only for a pending check.
- EVM metrics (`PV`, `EV`, `AC`, `CPI`, ...), `BAC_current` and the weekly series are **not stored**; they are always derived on read by `evm.py` and `pv.py` from `WORK_PACKAGE`, `CBS_ROW`, `MATCH`, `CHANGE_ORDER` and `WEEKLY_SNAPSHOT`, so there is no stale-metric risk after a reassignment or a new Progress_Report.
- `WORK_PACKAGE.percent_complete` equals the `actual_percent` of the latest snapshot of that package (Req 26.3, 26.10). The upload validator enforces it, and `submit_progress_report` updates both in one transaction.
- `MATCH.manual` persists a user reassignment across re-matching runs (Req 6.4).
- `PHOTO_CHECK` is 0-or-1 per `PROGRESS_REPORT` and is also written directly by the standalone inspection page (Req 20) when no Progress_Report exists yet; in that case `progress_report_id` is nullable and a `work_package_id` column is used instead (modeled as a nullable FK pair, enforced in application code rather than a DB constraint for SQLite simplicity).

**Requirement 14 mapping (per-session Data_Store).**

| Criterion | Design treatment |
|---|---|
| 14.1 one SQLite file for all data | One SQLite database per session holds all entity types. Not one file shared across sessions |
| 14.2 create on first start | `get_store` creates the database and schema on a session's first access |
| 14.3 access only through `src/db.py` | Unchanged. All functions take a `SessionStore` |
| 14.4 writes visible to all modules | Visible to all modules within the same session, never to other sessions |
| 14.5 rollback on failed write | `run_in_transaction` on the session's store |
| 14.6 exclude `data/app.db` from version control | No `data/app.db` exists. Keep it in `.gitignore` as a safeguard |

File-level records (not in SQLite, read-only and shared by all sessions, loaded once per process as immutable data): `Embedding_Cache` (`data/synthetic/cache/embeddings.npz`, `matches.json` with one record per Cost_Item holding the top-1 code, score, band and Top3_Candidates, and `accuracy.json` with `n`, `top1`, `top3`, `target`, `meets_target`) and `Output_Cache` (`data/synthetic/cache/diagnoses.json`, `photo_checks.json`, `site_reports.json`), keyed by `project_id` (+ `wbs_code` for photo checks); every entry carries `provider` and `model_id`. `Photo_Metadata_File` (`data/photos/metadata.json`) is a flat list of `{file, source, license, ai_generated, project_id, wbs_code, visible_progress, reported_progress, description}`. Here `visible_progress` is the human expert ground-truth estimate and `reported_progress` is the synthetic contractor report. The Dataset_Generator copies `reported_progress` unchanged into the linked Work_Package `percent_complete` (project ids P01-P10; P01, P03, P05, P07 match the metadata). Each `photo_checks.json` entry stores the real vision model output (AI `visible_progress`, description, `provider`, `model_id`, `discrepancy_flagged`). The cache generation script calls the real vision model and never copies the metadata `visible_progress` into the cache (Req 20.12, 20.14). The inspection page shows the AI Visible_Progress next to the human ground-truth estimate, and the Discrepancy is computed from the AI value against the reported percent.

**Synthetic demo labeling (Req 15.12, 20.15).** While Demo_Mode is active, every page that shows Demo_Portfolio data, and every demo photo check, carries the label "Synthetic demo scenario". The label is an i18n key rendered by a shared helper in `app/chrome.py`.

## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system—essentially, a formal statement about what the system should do. Properties serve as the bridge between human-readable specifications and machine-verifiable correctness guarantees.*

**Test status legend (6-day build scope):** `[REQUIRED]` properties must have a passing property-based test. `[OPTIONAL]` properties are implemented only if time allows. Their requirements stay covered by unit tests where the Testing Strategy says so.

### Property 1: Validation precedes storage [OPTIONAL]
*For all* file contents (valid or invalid) submitted for upload, if validation reports any error, no record from that file is written to the Data_Store.

**Validates: Requirements 1.4**

### Property 2: Numeric range acceptance [OPTIONAL]
*For all* generated `percent_complete` values, the Schema_Validator accepts the value if and only if it is within 0 to 100; *for all* generated `budget` and `amount` values, the Schema_Validator accepts the value if and only if it is greater than or equal to 0.

**Validates: Requirements 1.5**

### Property 3: Date-order rejection [OPTIONAL]
*For all* generated pairs of `planned_start` and `planned_finish`, the Schema_Validator rejects the row if and only if `planned_finish` is earlier than `planned_start`, and the reported error names that row.

**Validates: Requirements 1.6**

### Property 4: Malformed-row error shape [OPTIONAL]
*For all* generated rows containing exactly one malformed field (missing column, wrong type, or out-of-range value), the Schema_Validator's error list contains an entry naming that row and that column.

**Validates: Requirements 1.7**

### Property 5: Unknown project_id detection [OPTIONAL]
*For all* generated sets of WBS project ids and CBS project ids, the Schema_Validator rejects the CBS_File if and only if at least one CBS project id is absent from the WBS project id set, and every such id appears in the reported errors.

**Validates: Requirements 1.8**

### Property 6: Parse-print round trip [REQUIRED]
*For all* valid generated sets of WBS records (with and without a `scope_description`) or CBS records (hierarchies of Chapter_Rows and Cost_Items with `unit`, `quantity` and `unit_price`), parsing a file, printing it, and parsing the result again produces records equivalent to the original set.

**Validates: Requirements 1.9, 1.10, 1.11, 1.19, 1.20, 1.21**

### Property 7: Matcher totality and shape [OPTIONAL]
*For all* generated sets of Cost_Items and Work_Packages belonging to the same project, with at least one Work_Package, the Matcher returns exactly one match record per Cost_Item (none for Chapter_Rows), each with a Match_Score in the range 0 to 1, a top-1 Work_Package of that project, and Top3_Candidates of that project in descending score order whose first entry equals the top-1 (at most 3 entries, fewer only when the project has fewer packages).

**Validates: Requirements 4.3, 4.4, 4.5, 4.18**

### Property 8: No packages means all unmatched [OPTIONAL]
*For all* generated sets of Cost_Items belonging to a project with no Work_Packages, every resulting match is classified Unmatched.

**Validates: Requirements 4.9**

### Property 9: Confidence band boundaries [REQUIRED]
*For all* generated Match_Score values in the range 0 to 1, the Matcher assigns the High band if and only if the score is greater than or equal to the configured high limit, the Review band if and only if the score is in the configured review range, and the Unmatched band if and only if the score is below the configured review limit.

**Validates: Requirements 5.1, 5.2, 5.3, 5.4**

### Property 10: Manual reassignment survives re-matching [OPTIONAL]
*For all* Cost_Items manually reassigned to a Work_Package of the same project, re-running the Matcher for that project leaves the manual assignment, its Work_Package and its `manual` flag unchanged, excludes it from the Unmatched list, and spreads its total over the planned dates of the chosen package in PV rather than over the project duration.

**Validates: Requirements 6.3, 6.4, 6.5, 6.7**

### Property 11: Cross-project reassignment is rejected [OPTIONAL]
*For all* attempted reassignments of a Cost_Item to a Work_Package belonging to a different project, the Platform rejects the reassignment and the Cost_Item's stored match is unchanged.

**Validates: Requirements 6.6**

### Property 12: EVM algebraic identities [REQUIRED]
*For all* valid project and package inputs, the EVM_Engine returns CV equal to EV minus AC, SV equal to EV minus PV, and VAC equal to BAC minus EAC whenever EAC is defined.

**Validates: Requirements 7.9**

### Property 13: EV aggregation [REQUIRED]
*For all* valid sets of Work_Packages, the EVM_Engine returns a project-level EV equal to the sum of the package-level EV values (this includes, as a generated edge case, the instance where every package has percent complete of 100, for which EV equals BAC).

**Validates: Requirements 7.10, 7.11**

### Property 14: No crash on zero denominators [REQUIRED]
*For all* valid inputs including AC equal to zero, PV equal to zero, CPI equal to zero, or BAC equal to AC, the EVM_Engine returns without raising an exception, and returns exactly the Undefined_Metrics specified for each zero-denominator case (CPI/EAC/ETC/VAC when AC is zero or CPI is zero, SPI when PV is zero, TCPI when BAC equals AC).

**Validates: Requirements 8.1, 8.2, 8.3, 8.4, 8.8**

### Property 15: Invalid numeric input is rejected with a named field [OPTIONAL]
*For all* generated inputs containing a negative amount or a percent complete outside 0 to 100, the EVM_Engine raises a validation error that names the invalid field.

**Validates: Requirements 8.7**

### Property 16: Classification totality and idempotence [REQUIRED]
*For all* valid metric inputs, `classify_state` returns exactly one defined Project_State, and calling it twice on the same inputs returns the same state both times.

**Validates: Requirements 9.9, 9.11**

### Property 17: Classification monotonicity [REQUIRED]
*For all* pairs of generated metric inputs that share the same EAC and BAC, the input with the higher min(CPI, SPI) does not classify to a more severe Project_State than the one with the lower min(CPI, SPI), where severity order is Flatline > Zombie > Alive.

**Validates: Requirements 9.10**

### Property 18: Dashboard severity ordering [OPTIONAL]
*For all* generated lists of projects with arbitrary Project_States and min(CPI, SPI) values, the Dashboard orders the list with Flatline before Zombie before Alive before Undetermined, and within a state, ascending min(CPI, SPI) first.

**Validates: Requirements 10.2**

### Property 19: Top-k variance driver selection [OPTIONAL]
*For all* generated lists of Work_Packages, the package (or packages, for k greater than 1) selected by `top_k_by_variance` as the top k by absolute cost variance have an absolute CV greater than or equal to the absolute CV of every package not selected, for k equal to 1 (main variance driver) and k equal to 5 (site report section 2).

**Validates: Requirements 11.3, 23.5**

### Property 20: Budget split consistency [OPTIONAL]
*For all* generated sets of matched and unmatched Cost_Items for a project, the displayed matched amount plus the displayed Unmatched amount equals the sum of the Cost_Item totals (BAC_original).

**Validates: Requirements 11.4**

### Property 21: Diagnosis number fidelity [REQUIRED]
*For all* generated texts and contexts, the Diagnosis_Validator accepts the text if and only if every in-scope number in the text (monetary amounts, percentages and the indices CPI, SPI and TCPI) equals, after rounding to the displayed precision of its kind, a value of the same kind in the context, or appears as a numeric token in the context's WBS codes, package names or cost descriptions. Numbers outside those three kinds (WBS codes such as 3.2, kilometers, pipe sizes) never cause a rejection.

**Validates: Requirements 12.5**

### Property 22: i18n completeness and selection [OPTIONAL]
*For all* keys in the i18n_Dictionary, both an English and a Spanish string are defined, and after the user selects a language, every UI string sourced from that key equals the dictionary entry for the selected language.

**Validates: Requirements 15.6, 15.7**

### Property 23: Embedding_Model load state machine [OPTIONAL]
*For all* sequences of Demo_Portfolio loads and non-demo file uploads, the Embedding_Model is reported as not loaded after any number of demo-only loads, is loaded at most once across any number of subsequent non-demo operations, and the same loaded instance is reused for every non-demo operation after the first.

**Validates: Requirements 19.2, 19.3, 19.4, 19.5**

### Property 24: Discrepancy rule [REQUIRED]
*For all* pairs of reported percent complete and Visible_Progress in the range 0 to 100, the Platform flags a Discrepancy if and only if reported percent minus Visible_Progress is greater than the configured margin.

**Validates: Requirements 20.4, 20.5, 20.13**

### Property 25: Work_Package filter by project [OPTIONAL]
*For all* generated sets of projects and Work_Packages, selecting a project on the Progress_Report form filters the Work_Package list to exactly those whose project id matches the selected project.

**Validates: Requirements 21.3**

### Property 26: Progress decrease requires a comment [OPTIONAL]
*For all* generated triples of current percent complete, reported percent complete and comment text, the Platform rejects the save if and only if the reported percent is lower than the current percent and the comment is empty or whitespace-only.

**Validates: Requirements 21.8**

### Property 27: Form field validation [OPTIONAL]
*For all* generated Progress_Report form payloads containing exactly one invalid or missing required field, the Platform rejects the save and names that field.

**Validates: Requirements 21.9**

### Property 28: Report history append-only growth [REQUIRED]
*For all* generated sequences of N valid Progress_Report saves for a Work_Package (with strictly increasing report dates, each after the latest project snapshot date), the Report_History for that Work_Package contains exactly N entries afterward, and every entry saved earlier in the sequence remains present and unchanged.

**Validates: Requirements 22.2, 22.6**

### Property 29: Markdown-to-HTML section fidelity [OPTIONAL]
*For all* generated valid Site_Report texts built from the five fixed section headings with randomized body content, converting the exported Markdown to HTML and extracting its visible text contains every section heading of the report.

**Validates: Requirements 24.6**

### Property 30: Session isolation [REQUIRED]
*For all* pairs of distinct session ids A and B and all generated sequences of writes in session A (upload, demo load, reassignment, progress report), the full contents of session B's Data_Store are identical before and after the sequence, `get_store(A)` and `get_store(B)` never return the same connection, and the shared demo bundle is byte-for-byte unchanged.

**Validates: Requirements 14.3, 14.4**

*Note: Requirement 14 is read here with one store per session instead of one shared store. See the Requirement 14 mapping in Data Models.*

### Property 31: Abbreviation normalizer idempotence [REQUIRED]
*For all* input texts (including texts built from abbreviations, punctuation, mixed case and repeated whitespace), `normalize(normalize(text))` equals `normalize(text)`.

**Validates: Requirements 27.1, 27.6**

### Property 32: Embedding text composition [OPTIONAL]
*For all* Work_Package names and Scope_Descriptions (blank, whitespace-only or non-empty), the package embedding text equals the normalized name when the scope is blank, and equals the normalized name followed by the normalized scope otherwise, and the original stored texts are unchanged.

**Validates: Requirements 4.2, 19.13, 27.3, 27.4, 27.7**

### Property 33: Top-3 candidates and accuracy ordering [OPTIONAL]
*For all* generated score vectors over the packages of a project, `top_candidates` returns candidates in descending score order, with distinct codes, whose first entry is the maximum score; and *for all* generated match sets with a ground truth, `compute_accuracy` returns Top1_Accuracy less than or equal to Top3_Accuracy, both in the range 0 to 1.

**Validates: Requirements 4.3, 4.12, 4.18**

### Property 34: PV distribution conservation [REQUIRED]
*For all* budget lines of either sign, intervals of N days (N from 1 upward) and each PV_Distribution, the daily amounts from `spread_amount` sum to the line total within 0.01 USD, and the cumulative fraction is 0 before the interval and 1 after it.

**Validates: Requirements 7.12, 7.16**

### Property 35: Cumulative PV steps with Change_Orders and converges to BAC_current [REQUIRED]
*For all* valid projects whose Cost_Item totals sum to BAC_original, each PV_Distribution and all dates d1 < d2, `PV(d2) - PV(d1)` is greater than or equal to the sum of the amounts of the deductive approved Change_Orders dated after d1 and on or before d2 (so PV is monotonic non-decreasing exactly when no approved Change_Order is deductive, and otherwise decreases only on a deductive Change_Order date, by at most that amount); PV at d equals the calendarized budget PV at d plus the sum of the approved Change_Order amounts dated on or before d; and on every date on or after the latest planned finish of the project PV equals BAC_current at that date within 0.01 USD.

**Validates: Requirements 7.14, 7.15, 7.17**

### Property 36: BAC_current by date [REQUIRED]
*For all* sets of Change_Orders (additive and deductive, approved and pending) and all dates d, BAC_current at d minus BAC_original equals the sum of the `amount_usd` of the approved Change_Orders with `date` on or before d, and the sum of the package current budgets at d equals BAC_current at d.

**Validates: Requirements 25.6, 25.8, 25.11**

### Property 37: Ineffective Change_Orders leave Status_Date metrics unchanged [REQUIRED]
*For all* valid projects, adding, removing or changing the amount of a pending Change_Order, or of an approved Change_Order dated after the Status_Date, leaves BAC, PV, EV, AC and every derived metric at the Status_Date unchanged.

**Validates: Requirements 7.18, 25.7, 25.11**

### Property 38: Change_Order round trip [REQUIRED]
*For all* valid sets of Change_Orders (including negative amounts), parsing, printing and parsing again produces records equivalent to the original set.

**Validates: Requirements 25.4, 25.5, 25.12**

### Property 39: Snapshot append preserves history and carries cost forward [OPTIONAL]
*For all* sequences of saved Progress_Reports for a package with strictly increasing report dates after the latest project snapshot date, each save appends exactly one Weekly_Snapshot dated on the report date with the reported percent and the `actual_cost_usd` of the latest earlier snapshot (0 when none), and every earlier Weekly_Snapshot is unchanged. The project Status_Date after each save equals the maximum of its previous value and the report date, so all metrics (PV, EV, AC, state, S_Curve) are evaluated at one data date (Req 21.15, 21.16).

**Validates: Requirements 21.5, 26.4**

### Property 40: Weekly series consistency [OPTIONAL]
*For all* valid snapshot histories with non-decreasing `actual_cost_usd` per package, the project AC series over the snapshot dates does not decrease, and the project AC at the Status_Date equals the sum of the last `actual_cost_usd` values of its packages.

**Validates: Requirements 26.5, 26.9, 26.10**

### Property 41: BOQ hierarchy validation [OPTIONAL]
*For all* generated BOQ hierarchies with at most one injected defect (bad code form, duplicate code, missing parent, wrong Cost_Item total, wrong chapter sum, conflicting `amount`), the Schema_Validator rejects the file if and only if a defect was injected, and the error names the row of the defect.

**Validates: Requirements 1.14, 1.15, 1.16, 1.17, 1.18**

### Property 42: ISO_Date validation [OPTIONAL]
*For all* text values in a date column, the Schema_Validator accepts the value if and only if it is a real calendar date written as `YYYY-MM-DD`, and otherwise returns an error that names the row, the column and the expected format `YYYY-MM-DD`, whatever the locale. *For all* valid dates, printing a date and parsing it back produces the same date.

**Validates: Requirements 1.24, 1.25, 1.26, 1.28, 25.14, 26.11**

### Property 43: Duplicate codes within a project [OPTIONAL]
*For all* generated CBS_Files and WBS_Files, the Schema_Validator rejects the file for a duplicate if and only if a `code` (CBS) or `wbs_code` (WBS) appears more than once within the same project, the error lists each duplicated code with the row numbers, and the same code in different projects is accepted.

**Validates: Requirements 1.29, 1.30, 1.31**

### Property 44: Session_Profile validation and initials [OPTIONAL]
*For all* display names and role choices, `validate_profile` returns a profile if and only if the trimmed name has 1 to 30 characters and the role is one of the three roles; the returned name contains no control characters and no leading or trailing spaces; `initials(name)` has 1 or 2 upper-case characters taken from the first letters of the first two words and equals "G" for the Guest name; and `reported_by(None)` equals ("Guest", None).
**Validates: Requirements 29.2, 29.3, 29.5**

### Property 45: Board grouping and progress fraction [OPTIONAL]
*For all* lists of portfolio rows, `board_columns` places each row in exactly one group, the group of its state, with the groups ordered by `sort_by_severity`; the total number of cards equals the number of rows; and `progress_fraction(ev, bac)` is `None` when `ev` is `None` or `bac <= 0`, otherwise a number between 0 and 1 inclusive.
**Validates: Requirements 10.1, 10.2, 10.3**

## Error Handling

| Failure | Handling | Requirement |
|---|---|---|
| Upload file not CSV/.xlsx | Reject with message naming accepted formats | 1.12 |
| Schema validation errors | Reject whole file; return full error list (row, column, reason) before any write | 1.4, 1.6, 1.7, 1.8 |
| Non-ISO or ambiguous text date (for example "3/11/25") in `planned_start`, `planned_finish`, Change_Order `date`, `snapshot_date` or any other date column, or an ISO-form impossible date such as `2026-02-30` | Reject the whole file; error names the row, the column and the expected format `YYYY-MM-DD`; day/month order is never inferred. A Native_Date_Cell in an .xlsx file is accepted | 1.24-1.28, 25.14, 26.11 |
| Duplicate Cost_Item `code` within a project (CBS_File) or duplicate `wbs_code` within a project (WBS_File) | Reject the whole file; error lists each duplicated code, the project id and the row numbers. The same code in two projects is accepted | 1.29-1.31 |
| Demo dataset files missing | Message pointing to `python scripts/generate_synthetic.py` | 2.6 |
| Demo photo or metadata entry missing | Load rest of demo portfolio; message pointing to `data/photos/` and the metadata file | 2.8 |
| Embedding_Model fails to load | Keep uploaded data, mark matching pending, message to retry from Match page; no crash | 4.8, 19.8 |
| Project has no Work_Packages | All Cost_Items marked Unmatched; message to upload a WBS_File | 4.9 |
| Embedding_Cache entry missing for a demo project | Mark matching pending; message to run cache generation script; do not load the model | 19.9 |
| Reassignment to a package of a different project | Reject; message to pick a package of the same project | 6.6 |
| BOQ hierarchy error (code form, duplicate code, missing parent, wrong total or chapter sum, conflicting `amount`) | Reject the whole CBS_File; list each error with row, stated total and expected total | 1.14-1.18 |
| WBS_File without `scope_description` | Accept; embed the normalized name alone | 1.20, 27.7 |
| Change_Order_File error (bad status, non-numeric amount, bad date, duplicate `co_id`, unknown project or `wbs_code`, negative resulting package budget) | Reject the file; list each error with row and column. A negative `amount_usd` is valid | 25.2, 25.3, 25.12, 25.13 |
| Snapshot_File error (range, date, unknown code, duplicate date, latest percent differs from `percent_complete`) | Reject the file; list each error, naming `wbs_code`, both values and the snapshot date for the consistency error | 26.2, 26.3 |
| Fewer than 2 snapshot dates for a project | Show the message to upload a Snapshot_File or save Progress_Reports instead of the S_Curve | 26.8 |
| Approved Change_Order dated after the Status_Date | Excluded from BAC, PV and EV at the Status_Date; listed as "not yet in effect"; shown as a step on its date in the S_Curve | 7.18, 11.8 |
| Measured Top3_Accuracy below the 85 percent target | Cache script prints the shortfall; Match page and README show the measured Top1 and Top3 with the target; target unchanged | 4.10, 4.16, 4.17 |
| Measured Name_Only_Top3_Accuracy below the 85 percent target | Cache script prints the name-only shortfall next to the main one; Match page, README and `accuracy.json` show the name-only Top1 and Top3 next to the main figures; target, data and abbreviations unchanged | 4.19-4.21, 19.14 |
| Abbreviation list entry whose expansion contains an abbreviation | `config.py` import raises `ConfigError` naming the entry | 27.5 |
| Progress report dated on or before the latest Weekly_Snapshot date of its project (project level, any package) | Reject the save and store nothing; the message shows the report date and the latest snapshot date and asks for a later date, so snapshots are never overwritten and the last snapshot stays equal to the package percent | 21.12, 21.13, 26.4, 26.10 |
| CBS_Total differs from WBS_Total by more than 0.01 USD | Warn (do not block); show both totals and the difference in USD; records are stored | 1.22, 1.23 |
| Diagnosis or report text contains a monetary amount, percentage or CPI/SPI/TCPI value that is not in the context (other numbers such as WBS codes are not checked) | Discard, retry once, then fall back to template diagnosis | 12.6 |
| LLM call fails or times out (diagnosis, photo check, site report) | Fall back to template-based output; message to retry/regenerate later | 12.7, 20.10, 23.11 |
| Session_Rate_Limit reached | Stop live calls for the session; message to use cached demo content or start a new session | 13.5 |
| Output_Cache entry missing for a demo item | Show template-based output; message to run cache generation script | 13.6 |
| LLM provider authorization error (Bedrock or Gemini) | Message to check credentials/provider permission; never show credential values or raw error text | 16.7 |
| Unknown `LLM_PROVIDER` value | Configuration error naming the accepted values (`bedrock`, `gemini`) | 12.12 |
| LLM_Credentials missing when a live call is requested | Message to set credentials or use the demo portfolio | 16.4 |
| Data_Store write fails | Roll back via `run_in_transaction` on that session's store; keep earlier data; message to retry | 14.5 |
| Session store lost (idle TTL eviction, LRU eviction at capacity, server restart or reconnect with a new session) | `current_store()` creates a new empty store and shows a friendly message: the session timed out and its uploads were cleared; use "Load demo portfolio" or upload the files again. Other sessions are unaffected | 14.2, 15.9, 15.11 |
| Session capacity reached (`MAX_SESSIONS`) | Evict the least recently used store; the evicted user gets the session-lost message on the next action | 14.2, 19.10 |
| Temp file cleanup fails (`SESSION_DB_MODE="file"` only) | Log internally without paths in the UI; sweep the temp directory at next process start | 16.10 |
| Unexpected exception on any page | Friendly, lightly humorous message with next step; no raw stack trace | 15.10 |
| Page has no data | Empty-state message with link/instruction (e.g. "load demo portfolio") | 10.6, 15.11 |
| Vision_Analyzer returns out-of-range/missing Visible_Progress | Discard result; message to retry | 20.11 |
| Photo format unsupported or vision call fails | Keep photo stored; message to retry or upload JPG/PNG | 20.10 |
| Progress_Report save with decreasing percent and no comment | Reject; message to add a comment | 21.8 |
| Photo check fails after report saved | Keep report; mark photo check pending; message to retry the check | 21.10 |

## Testing Strategy

**Unit tests** (pytest) cover concrete examples, UI wiring and infrastructure/configuration checks that are not meaningfully input-varying: file-format acceptance (Req 1.1, 1.12, 1.13), demo portfolio load scenarios (Req 2), dataset generator output on the fixed seed (Req 3), match-page filtering and progress display (Req 4.6-4.8, 5.5-5.7), demo-mode cache routing and rate limiting (Req 13), Data_Store schema creation and rollback (Req 14), theme/ghost/empty-state text (Req 15), secrets handling and repo scans for committed credentials or `data/app.db` (Req 16), deployment file presence (Req 18), and — for Tier 2 — the inspection/progress-report/site-report orchestration flows with a mocked `LLM_Client` (both providers are tested only through fake SDK clients) (Req 20-24 non-property ACs). Every EVM_Engine function additionally has hand-computed unit tests (Req 7.8) and explicit threshold-boundary unit tests at 0.95, 0.85 and 1.15 (Req 9.12).

**Required vs optional tests (6-day build scope).**

| Status | Tests |
|---|---|
| REQUIRED property tests | 6 (parse-print round trip, BOQ and optional scope), 9 (confidence band boundaries), 12 (EVM identities), 13 (EV aggregation), 14 (zero denominators), 16 (classification totality and idempotence), 17 (classification monotonicity), 21 (diagnosis number fidelity, scoped), 24 (discrepancy rule), 28 (report history append-only), 30 (session isolation), 31 (normalizer idempotence), 34 (PV distribution conservation), 35 (PV Change_Order steps and convergence), 36 (BAC_current by date), 37 (ineffective Change_Orders), 38 (Change_Order round trip) |
| REQUIRED unit tests | Every EVM_Engine function with hand-computed values (Req 7.8); threshold boundaries at 0.95, 0.85 and 1.15 (Req 9.12); hand-computed PV spreading and full-amount Change_Order step (Req 17.17); budget-total warning (Req 1.22, 1.23); progress report date rule (Req 21.12, 21.13); accuracy figures test (Req 17.14); same normalizer in cache script and live Matcher (Req 17.15) |
| OPTIONAL property tests (only if time allows) | 1, 2, 3, 4, 5, 7, 8, 10, 11, 15, 18, 19, 20, 22, 23, 25, 26, 27, 29, 32, 33, 39, 40, 41, 44, 45 |

Other unit tests listed above (Schema_Validator error types, band limits, dataset counts, Diagnosis_Validator pass/fail pair, cache completeness, model-not-loaded on demo load) remain in scope as planned; they cover the requirements of the optional properties in the meantime. Session handling also gets example tests in addition to Property 30: two sessions loading the demo and reassigning in one leaves the other unchanged, TTL eviction closes the store and a new access returns an empty store with the session-lost message, and the registry never holds more than `MAX_SESSIONS` stores.

**Property-based tests** (Hypothesis) implement the 41 properties above, each as a single test tagged with its design property, run at a minimum of 100 iterations. Required ones come first in the schedule; optional ones are added only if time allows:

```python
# Feature: frankenstein-fiscal-platform, Property 12: EVM algebraic identities
@given(project_inputs())
@settings(max_examples=100)
def test_evm_identities(inputs):
    m = compute_project_metrics(*inputs)
    assert m.cv == pytest.approx(m.ev - m.ac)
    assert m.sv == pytest.approx(m.ev - m.pv)
    if m.eac is not None:
        assert m.vac == pytest.approx(m.bac - m.eac)
```

Hypothesis strategies are centralized in `tests/strategies.py`: `percent()`, `money()`, `date_pair()`, `work_package()`, `cost_item()`, `project_inputs()`, `match_score()`, so every property test shares the same input generators and shrinking behavior. Properties whose subject is a pure function (`evm.py`, `matching.py` scoring/banding, `vision.is_discrepancy`, `io.py` parse/print, `diagnosis.validate_numbers`, `report.py` markdown/HTML rendering) run entirely in memory with no network access, satisfying the offline test-suite requirement (Req 17.9). Properties that touch orchestration state (Embedding_Model load state machine, Property 23) use a mocked loader so no real model weights are downloaded during `pytest -q`.

**Date and duplicate-code tests (Req 17.22-17.25).** Unit tests in `tests/test_io.py` cover, for each date column of the WBS_File, Change_Order_File and Snapshot_File, a valid ISO_Date, "3/11/25", "03-11-2025", `2026-02-30` and an .xlsx Native_Date_Cell, and assert that each error contains the row, the column and `YYYY-MM-DD`; further unit tests cover duplicate Cost_Item codes, duplicate `wbs_code` values and the same code in two projects. Properties 42 and 43 are optional Hypothesis tests. The accuracy test of Req 17.14 also recomputes the name-only figures (Req 17.25).

**Dual coverage mapping to Req 17:** unit tests for every EVM function (17.1), Hypothesis tests for the EVM invariants (17.2 → Properties 12-14), Hypothesis tests for state classification (17.3 → Properties 16-17), Hypothesis round-trip test for File_Parser/File_Printer (17.4 → Property 6), unit tests for confidence band limits (17.5, complemented by Property 9), unit tests per Schema_Validator error type (17.6, complemented by Properties 2-5), a dataset-generator count test (17.7), a Diagnosis_Validator pass/fail pair (17.8, complemented by Property 21), an offline-suite marker test (17.9), demo-load model-not-loaded test (17.10 → Property 23), Embedding_Cache completeness test (17.11), and the photo-metadata reported-progress test (17.12: each photo-linked Work_Package `percent_complete` equals `reported_progress` in the metadata, with no Discrepancy required for every photo). The photo check cache test (20.12) asserts that each cached AI Visible_Progress is present, within 0-100, carries the model id as provenance, and that the cached discrepancy flag equals `is_discrepancy(reported, AI value, margin)`. It does not assert equality with the metadata `visible_progress`.

**Mapping for the revised requirements (Req 17.14-17.21):**
- **17.14 accuracy.** `tests/tier1/test_accuracy.py` recomputes `compute_accuracy` from `matches.json` and the ground truth and asserts equality with `accuracy.json` and with the README block, and asserts `TOP3_ACCURACY_TARGET == 0.85`. When the recomputed Top3 is below the target the test is marked `pytest.xfail` with the measured value in the reason, so a shortfall is visible and the target is never lowered. Top1 is asserted to be computed and reported, with no minimum.
- **17.15 normalizer.** Property 31 for idempotence. An example test patches `src.normalizer.normalize` with a spy and asserts that both `scripts/generate_caches.py` text building and the live Matcher call the same function object through `package_embedding_text` and `item_embedding_text`.
- **17.16 validators.** Unit tests per BOQ rule (code form, duplicate, parent, total, chapter sum, amount), optional `scope_description` (column absent, value empty), Change_Order rules (negative amount accepted, negative resulting budget rejected) and Snapshot rules (including the last-percent consistency error).
- **17.17 PV.** Properties 34 and 35 for each PV_Distribution, plus hand-computed unit tests: a 10-day line of 1000 USD under `linear` gives 100 per day; `front_loaded`, `back_loaded` and `s_curve` give the cumulative values F(k/N) x 1000 at k = 5; a Change_Order of 500 USD dated on day 5 of a 10-day package steps PV by 500 x F(5/10) on that date.
- **17.18 BAC and Change_Orders.** Properties 36 and 37 with generated additive, deductive, pending and future-dated orders.
- **17.19 generated dataset.** Unit tests on the generator output: snapshot count per package is 12 to 20, spacing 7 days, last date equals the Status_Date, non-decreasing percent and cost, last percent equals `percent_complete` (photo-linked included), sum of last costs equals project AC, plus planned-date precedence and percent precedence per Construction_Stage using the ground-truth stage file.
- **17.20 progress snapshots.** Property 39 plus an example test with a mocked store.
- **17.21 optional scope.** Property 32 plus an example test with a WBS file that has no `scope_description` column.

**Tier separation in the test suite:** `tests/` is organized as `tests/tier1/` (Req 1-19 properties and units, must be green before any Tier 2 work starts per SDD Contract Checkpoint) and `tests/tier2/` (Req 20-24). Tier 2 property tests (Properties 24-29) can be written and run independently of Tier 2 UI wiring since they target pure functions (`vision.is_discrepancy`, `report.py` selection/rendering, form validation predicates).
