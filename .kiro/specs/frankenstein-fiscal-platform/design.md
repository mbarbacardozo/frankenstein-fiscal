# Design Document

## Overview

Frankenstein Fiscal is a Streamlit multipage application that gives oil & gas project control engineers an automated, explainable view of project health. It stitches together three kinds of technology that rarely live in one tool: NLP semantic matching (CBS→WBS), classic earned value management arithmetic, and a vision-capable LLM that checks field photos against reported progress. A text LLM turns computed numbers into a short diagnosis and a weekly site report.

This design follows the two-tier sequencing fixed in requirements.md and in the SDD Contract §5:

- **Tier 1 (build and ship first):** Upload (Req 1), demo portfolio load (Req 2), synthetic dataset generation (Req 3), semantic matching (Req 4-6), EVM engine (Req 7-9), dashboard and detail view (Req 10-11), LLM diagnosis (Req 12), demo mode (Req 13), shared data store (Req 14), theme/i18n (Req 15), secrets (Req 16), tests (Req 17), deployment (Req 18), memory budget (Req 19).
- **Tier 2 (only after Tier 1 works end to end):** visual inspection (Req 20), progress report form (Req 21), report history (Req 22), weekly site report (Req 23), site report export (Req 24).

Within each tier, components are grouped so that Tier 2 modules depend only on stable Tier 1 interfaces (`src/evm.py`, `src/db.py`, `src/llm.py`), never the reverse. A reviewer can read this document top to bottom and build Tier 1 completely before opening the Tier 2 sections.

Design decisions carry over the non-negotiables from steering: the LLM never computes a number (AH-03/AH-04), only synthetic data ships in the repo (AH-05), credentials never enter source or logs (AH-06/AH-07), and the demo must run with the Embedding_Model unloaded and with zero Bedrock calls (tech.md memory and cost constraints).

Two further design decisions shape the data and validation layers:

- **Per-session Data_Store.** On Streamlit Community Cloud all visitors share one server process, so a single shared `data/app.db` would let one visitor's uploads, reassignments or progress reports change what another visitor sees. Each Streamlit session therefore owns a private in-memory SQLite database, created on demand and seeded by copying the bundled demo portfolio when the user clicks "Load demo portfolio". Only the demo embeddings, matches and LLM outputs (Embedding_Cache, Output_Cache) stay global, and they are read-only and immutable. Session state is bounded by a maximum session count and an idle TTL so many visitors fit in the roughly 1 GB host.
- **Scoped Diagnosis_Validator.** The validator checks only monetary amounts, percentages and EVM indices (CPI, SPI, TCPI). WBS codes such as 3.2, kilometers, pipe sizes and similar identifiers are not metrics and are not checked. Any number that appears in the WBS codes, package names or cost descriptions passed in the context is also allowed.

## Architecture

```mermaid
graph TB
    subgraph "app/ (Streamlit UI, Tier 1)"
        Home["Home.py — Dashboard"]
        P1["pages/1_Carga_de_proyecto.py"]
        P2["pages/2_Match_semantico.py"]
        P3["pages/3_Control_EVM.py"]
    end
    subgraph "app/ (Streamlit UI, Tier 2)"
        P4["pages/4_Inspeccion_visual.py"]
        P5["pages/5_Parte_de_avance.py"]
        P6["pages/6_Reporte_de_obra.py"]
    end

    subgraph "src/ (Tier 1 logic)"
        IO["io.py — Schema_Validator, File_Parser, File_Printer"]
        MATCH["matching.py — Matcher"]
        EVM["evm.py — EVM_Engine, classification"]
        DIAG["diagnosis.py — Diagnosis_Generator, Diagnosis_Validator"]
        DB["db.py — Data_Store access"]
        CFG["config.py — Threshold_Config"]
        LLM["llm.py — LLM_Client"]
        I18N["i18n.py — i18n_Dictionary"]
    end
    subgraph "src/ (Tier 2 logic)"
        VISION["vision.py — Vision_Analyzer"]
        REPORT["report.py — Site_Report, Report_Exporter"]
    end

    subgraph "External"
        BEDROCK["Amazon Bedrock (bedrock-runtime, Converse API)"]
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
    P3 --> DIAG --> LLM
    Home --> EVM
    Home --> DB

    P4 --> VISION --> LLM
    P5 --> EVM
    P5 --> VISION
    P6 --> REPORT --> LLM

    MATCH --> ST
    MATCH -. demo projects .-> SYN
    DIAG -. demo projects .-> SYN
    VISION -. demo projects .-> SYN
    LLM --> BEDROCK
    DB --> SQLITE
    SYN -. "copied into the session DB on Load demo portfolio" .-> DB
    VISION --> PHOTOS

    CFG --> EVM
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
1. User uploads WBS/CBS files or clicks "Load demo portfolio" (`io.py` or demo loader → `db.py`). Every write goes to that session's own Data_Store. "Load demo portfolio" copies the bundled demo files into the session database; the shared Embedding_Cache and Output_Cache are only read.
2. `matching.py` assigns each Cost_Item to a Work_Package (live model for user uploads, Embedding_Cache for demo projects) and writes match rows to `db.py`.
3. `evm.py` reads projects/packages/matches from `db.py`, computes metrics and Project_State on demand (not persisted — always recomputed from current data).
4. `Home.py` and the detail page render `evm.py` output; `diagnosis.py` turns it into prose via `llm.py` (or reads `Output_Cache` in Demo_Mode).

**Data flow for a Tier 2 session (builds on the above):**
5. `vision.py` compares a photo against the Work_Package's reported percent (via `llm.py` or `Output_Cache`) and stores a Discrepancy flag.
6. `5_Parte_de_avance.py` saves a Progress_Report, updates the Work_Package percent, triggers `evm.py` recompute and, if a photo is attached, `vision.py`.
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
Single source of truth for: state thresholds (0.95, 0.85, 1.15), confidence band limits (0.80, 0.60), discrepancy margin (15), Session_Rate_Limit, `MAX_SESSIONS` (20), `SESSION_TTL_SECONDS` (1800), `SESSION_DB_MODE` ("memory" or "file"), Embedding_Model name, Bedrock provider/model identifiers, Status_Date default. Plain module-level constants or a frozen dataclass, imported everywhere else instead of literals.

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
def upsert_cost_items(store: SessionStore, project_id: int, rows: list[dict]) -> None: ...
def save_matches(store: SessionStore, rows: list[MatchRecord]) -> None: ...
def get_project(store: SessionStore, project_id: int) -> ProjectRecord: ...
def list_projects(store: SessionStore) -> list[ProjectRecord]: ...
def get_work_packages(store: SessionStore, project_id: int) -> list[WorkPackageRecord]: ...
def get_cost_items(store: SessionStore, project_id: int) -> list[CostItemRecord]: ...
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

def validate_wbs(df: pd.DataFrame) -> list[ValidationError]: ...
def validate_cbs(df: pd.DataFrame, known_project_ids: set[str]) -> list[ValidationError]: ...
def parse_wbs_file(file) -> list[WorkPackageRecord]: ...
def parse_cbs_file(file) -> list[CostItemRecord]: ...
def print_wbs(records: list[WorkPackageRecord]) -> str:  # CSV text
def print_cbs(records: list[CostItemRecord]) -> str: ...
```
Validation always runs before any `db.py` write (Req 1.4); `validate_*` returns a list (empty = valid) so the caller can display every error at once (Req 1.7).

**`src/matching.py` — Matcher**
```python
@dataclass
class MatchRecord:
    cost_item_id: int
    work_package_code: str | None
    score: float
    band: Literal["high", "review", "unmatched"]
    manual: bool = False

def match_project(project_id: int, use_cache: bool) -> list[MatchRecord]: ...
def band_for_score(score: float) -> str: ...  # reads Threshold_Config
```
`match_project` reads from the Embedding_Cache when `use_cache=True` (demo projects) and never imports `sentence_transformers` in that path (Req 19.2). For live projects it loads the model lazily through a `st.cache_resource`-wrapped loader (Req 19.4/19.5), embeds descriptions/names, computes cosine similarity, and returns one `MatchRecord` per Cost_Item, preserving any row already flagged `manual=True` (Req 6.4).

**`src/evm.py` — EVM_Engine (pure, typed, no I/O)**
```python
@dataclass
class PackageMetrics:
    code: str; bac: float; pv: float; ev: float; ac: float
    cv: float; sv: float; cpi: float | None; spi: float | None
    eac: float | None; etc: float | None; vac: float | None; tcpi: float | None

@dataclass
class ProjectMetrics:
    bac: float; pv: float; ev: float; ac: float; ac_matched: float; ac_unmatched: float
    cv: float; sv: float; cpi: float | None; spi: float | None
    eac: float | None; etc: float | None; vac: float | None; tcpi: float | None
    packages: list[PackageMetrics]

def compute_package_metrics(package: WorkPackageInput, ac: float, status_date: date) -> PackageMetrics: ...
def compute_project_metrics(packages: list[WorkPackageInput], cost_items: list[CostItemInput], status_date: date) -> ProjectMetrics: ...
def classify_state(cpi: float | None, spi: float | None, eac: float | None, bac: float) -> Literal["alive", "zombie", "flatline", "undetermined"]: ...
def main_variance_driver(packages: list[PackageMetrics]) -> PackageMetrics: ...
def top_k_by_variance(packages: list[PackageMetrics], k: int) -> list[PackageMetrics]: ...
```
`None` represents an Undefined_Metric (Req 8); the UI layer renders `None` as "n/d" (single rendering helper `format_metric`). Raises `ValueError` naming the offending field for negative amounts or percent outside 0-100 (Req 8.7); never raises for a zero denominator (Req 8.8).

**`src/diagnosis.py` — Diagnosis_Generator, Diagnosis_Validator**
```python
@dataclass
class CheckedNumber:
    value: float
    kind: Literal["money", "percent", "index"]

def build_context(metrics: ProjectMetrics, state: str, driver: PackageMetrics, discrepancy: DiscrepancyInfo | None) -> dict: ...
    # context = {"money": {...}, "percent": {...}, "index": {...}, "identifiers": [wbs codes, package names, cost descriptions]}
def extract_checked_numbers(text: str) -> list[CheckedNumber]: ...
def validate_numbers(text: str, context: dict) -> bool: ...
def generate_diagnosis(project_id: int, language: str, demo_mode: bool) -> str: ...
def template_diagnosis(context: dict, language: str) -> str: ...
```
`extract_checked_numbers` returns only three kinds of numbers: monetary amounts (a number with `$`, `USD` or `US$`, or a magnitude suffix such as M/MM/million/millones), percentages (a number followed by `%`), and EVM indices (a number directly after the labels CPI, SPI or TCPI). All other numbers are out of scope and never cause a rejection: WBS codes such as 3.2, kilometers, pipe sizes in inches, dates and counts. `validate_numbers` checks each in-scope number, rounded to the displayed precision of its kind (money 0 decimals, percent 0 decimals, index 2 decimals), against the rounded values of the same kind in `context`. A number is also accepted if it appears as a numeric token in any entry of `context["identifiers"]` (WBS codes, package names and cost descriptions passed in the context). The same validator is used for the site report (Req 23.9). `generate_diagnosis` calls `llm.generate_text`, validates, retries once on failure, then falls back to `template_diagnosis` (Req 12.6/12.7). Undefined metrics are dropped from `context` before it reaches the LLM (Req 8.6).

**`src/llm.py` — LLM_Client (Bedrock_Provider behind one interface)**
```python
def generate_text(prompt: str, language: str, max_tokens: int = 400) -> str: ...
def analyze_image(image_bytes: bytes, prompt: str) -> VisionResult: ...
```
Implemented with `boto3` `bedrock-runtime` Converse API. Credentials resolved only from `os.environ` / `st.secrets` (Req 16.1). Provider/model ids come from `Threshold_Config` (Req 12.11). Authorization errors are caught and re-raised as a `LLMAuthError` with a sanitized message (no key values, no raw AWS error text) (Req 16.7).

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

### Shared UI helpers (`app/`)

- `format_metric(value)` → "n/d" for `None`, else formatted with "USD" suffix where the metric is monetary.
- `fiscal_fantasma(page_key, lang)` → one-line ghost caption rendered at the top of every page.
- `demo_label(lang)` → renders the "Synthetic demo scenario" label on pages and photo checks shown in Demo_Mode (Req 15.12, 20.15).
- `friendly_error(exc, lang)` → catches unexpected exceptions at the page level, logs internally, shows a humor-toned message with a next step, never a stack trace (Req 15.10).

## Data Models

SQLite schema, created by `db.init_schema` for each new session store (Req 14.2). Every session has its own copy of these tables in its own in-memory database; no `data/app.db` file is shared or committed:

```mermaid
erDiagram
    PROJECT ||--o{ WORK_PACKAGE : has
    PROJECT ||--o{ COST_ITEM : has
    COST_ITEM ||--o| MATCH : "matched by"
    WORK_PACKAGE ||--o{ MATCH : receives
    WORK_PACKAGE ||--o{ PROGRESS_REPORT : tracked_by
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
        float budget
        date planned_start
        date planned_finish
        float percent_complete
    }
    COST_ITEM {
        int id PK
        int project_id FK
        string description
        float amount
    }
    MATCH {
        int id PK
        int cost_item_id FK
        string work_package_code
        float score
        string band
        bool manual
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
        float visible_progress
        string description
        bool discrepancy_flagged
    }
```

Notes:
- `project_id` (string, from the uploaded file) is distinct from the internal `id` (integer PK); CBS/WBS files reference the string id.
- `amount`, `budget` are USD floats; no separate currency column — `Currency` is a fixed constant documented in the glossary and enforced by the Schema_Validator.
- EVM metrics (`PV`, `EV`, `AC`, `CPI`, ...) are **not stored**; they are always derived on read by `evm.py` from `WORK_PACKAGE`, `COST_ITEM` and `MATCH`, so there is no stale-metric risk after a reassignment or a new Progress_Report.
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

File-level records (not in SQLite, read-only and shared by all sessions, loaded once per process as immutable data): `Embedding_Cache` (`data/synthetic/cache/embeddings.*`, `matches.json`) and `Output_Cache` (`data/synthetic/cache/diagnoses.json`, `photo_checks.json`, `site_reports.json`), keyed by `project_id` (+ `wbs_code` for photo checks). `Photo_Metadata_File` (`data/photos/metadata.json`) is a flat list of `{file, source, license, ai_generated, project_id, wbs_code, visible_progress, reported_progress, description}`. Here `visible_progress` is the human expert ground-truth estimate and `reported_progress` is the synthetic contractor report. The Dataset_Generator copies `reported_progress` unchanged into the linked Work_Package `percent_complete` (project ids P01-P10; P01, P03, P05, P07 match the metadata). Each `photo_checks.json` entry stores the real Bedrock vision model output (AI `visible_progress`, description, `model_id`, `discrepancy_flagged`). The cache generation script calls the real vision model and never copies the metadata `visible_progress` into the cache (Req 20.12, 20.14). The inspection page shows the AI Visible_Progress next to the human ground-truth estimate, and the Discrepancy is computed from the AI value against the reported percent.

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
*For all* valid generated sets of WBS or CBS records, parsing a file, printing it, and parsing the result again produces records equivalent to the original set.

**Validates: Requirements 1.9, 1.10, 1.11**

### Property 7: Matcher totality and shape [OPTIONAL]
*For all* generated sets of Cost_Items and Work_Packages belonging to the same project, with at least one Work_Package, the Matcher returns exactly one match record per Cost_Item, each with a Match_Score in the range 0 to 1 and a reference to a Work_Package of that project.

**Validates: Requirements 4.3, 4.4, 4.5**

### Property 8: No packages means all unmatched [OPTIONAL]
*For all* generated sets of Cost_Items belonging to a project with no Work_Packages, every resulting match is classified Unmatched.

**Validates: Requirements 4.9**

### Property 9: Confidence band boundaries [REQUIRED]
*For all* generated Match_Score values in the range 0 to 1, the Matcher assigns the High band if and only if the score is greater than or equal to the configured high limit, the Review band if and only if the score is in the configured review range, and the Unmatched band if and only if the score is below the configured review limit.

**Validates: Requirements 5.1, 5.2, 5.3, 5.4**

### Property 10: Manual reassignment survives re-matching [OPTIONAL]
*For all* Cost_Items manually reassigned to a Work_Package of the same project, re-running the Matcher for that project leaves the manual assignment, its Work_Package and its `manual` flag unchanged, excludes it from the Unmatched list, and includes its amount in that package's AC.

**Validates: Requirements 6.3, 6.4, 6.5**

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

### Property 20: AC split consistency [OPTIONAL]
*For all* generated sets of matched and unmatched Cost_Items for a project, the displayed matched AC plus the displayed Unmatched AC equals the project's total AC.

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
*For all* generated sequences of N valid Progress_Report saves for a Work_Package, the Report_History for that Work_Package contains exactly N entries afterward, and every entry saved earlier in the sequence remains present and unchanged.

**Validates: Requirements 22.2, 22.6**

### Property 29: Markdown-to-HTML section fidelity [OPTIONAL]
*For all* generated valid Site_Report texts built from the five fixed section headings with randomized body content, converting the exported Markdown to HTML and extracting its visible text contains every section heading of the report.

**Validates: Requirements 24.6**

### Property 30: Session isolation [REQUIRED]
*For all* pairs of distinct session ids A and B and all generated sequences of writes in session A (upload, demo load, reassignment, progress report), the full contents of session B's Data_Store are identical before and after the sequence, `get_store(A)` and `get_store(B)` never return the same connection, and the shared demo bundle is byte-for-byte unchanged.

**Validates: Requirements 14.3, 14.4**

*Note: Requirement 14 is read here with one store per session instead of one shared store. See the Requirement 14 mapping in Data Models.*

## Error Handling

| Failure | Handling | Requirement |
|---|---|---|
| Upload file not CSV/.xlsx | Reject with message naming accepted formats | 1.12 |
| Schema validation errors | Reject whole file; return full error list (row, column, reason) before any write | 1.4, 1.6, 1.7, 1.8 |
| Demo dataset files missing | Message pointing to `python scripts/generate_synthetic.py` | 2.6 |
| Demo photo or metadata entry missing | Load rest of demo portfolio; message pointing to `data/photos/` and the metadata file | 2.8 |
| Embedding_Model fails to load | Keep uploaded data, mark matching pending, message to retry from Match page; no crash | 4.8, 19.8 |
| Project has no Work_Packages | All Cost_Items marked Unmatched; message to upload a WBS_File | 4.9 |
| Embedding_Cache entry missing for a demo project | Mark matching pending; message to run cache generation script; do not load the model | 19.9 |
| Reassignment to a package of a different project | Reject; message to pick a package of the same project | 6.6 |
| Diagnosis or report text contains a monetary amount, percentage or CPI/SPI/TCPI value that is not in the context (other numbers such as WBS codes are not checked) | Discard, retry once, then fall back to template diagnosis | 12.6 |
| LLM call fails or times out (diagnosis, photo check, site report) | Fall back to template-based output; message to retry/regenerate later | 12.7, 20.10, 23.11 |
| Session_Rate_Limit reached | Stop live calls for the session; message to use cached demo content or start a new session | 13.5 |
| Output_Cache entry missing for a demo item | Show template-based output; message to run cache generation script | 13.6 |
| Bedrock authorization error | Message to check credentials/IAM permission; never show credential values or raw error text | 16.7 |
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

**Unit tests** (pytest) cover concrete examples, UI wiring and infrastructure/configuration checks that are not meaningfully input-varying: file-format acceptance (Req 1.1, 1.12, 1.13), demo portfolio load scenarios (Req 2), dataset generator output on the fixed seed (Req 3), match-page filtering and progress display (Req 4.6-4.8, 5.5-5.7), demo-mode cache routing and rate limiting (Req 13), Data_Store schema creation and rollback (Req 14), theme/ghost/empty-state text (Req 15), secrets handling and repo scans for committed credentials or `data/app.db` (Req 16), deployment file presence (Req 18), and — for Tier 2 — the inspection/progress-report/site-report orchestration flows with a mocked `LLM_Client` (Req 20-24 non-property ACs). Every EVM_Engine function additionally has hand-computed unit tests (Req 7.8) and explicit threshold-boundary unit tests at 0.95, 0.85 and 1.15 (Req 9.12).

**Required vs optional tests (6-day build scope).**

| Status | Tests |
|---|---|
| REQUIRED property tests | 6 (parse-print round trip), 9 (confidence band boundaries), 12 (EVM identities), 13 (EV aggregation), 14 (zero denominators), 16 (classification totality and idempotence), 17 (classification monotonicity), 21 (diagnosis number fidelity, scoped), 24 (discrepancy rule), 28 (report history append-only), 30 (session isolation) |
| REQUIRED unit tests | Every EVM_Engine function with hand-computed values (Req 7.8); threshold boundaries at 0.95, 0.85 and 1.15 (Req 9.12) |
| OPTIONAL property tests (only if time allows) | 1, 2, 3, 4, 5, 7, 8, 10, 11, 15, 18, 19, 20, 22, 23, 25, 26, 27, 29 |

Other unit tests listed above (Schema_Validator error types, band limits, dataset counts, Diagnosis_Validator pass/fail pair, cache completeness, model-not-loaded on demo load) remain in scope as planned; they cover the requirements of the optional properties in the meantime. Session handling also gets example tests in addition to Property 30: two sessions loading the demo and reassigning in one leaves the other unchanged, TTL eviction closes the store and a new access returns an empty store with the session-lost message, and the registry never holds more than `MAX_SESSIONS` stores.

**Property-based tests** (Hypothesis) implement the 30 properties above, each as a single test tagged with its design property, run at a minimum of 100 iterations. Required ones come first in the schedule; optional ones are added only if time allows:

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

**Dual coverage mapping to Req 17:** unit tests for every EVM function (17.1), Hypothesis tests for the EVM invariants (17.2 → Properties 12-14), Hypothesis tests for state classification (17.3 → Properties 16-17), Hypothesis round-trip test for File_Parser/File_Printer (17.4 → Property 6), unit tests for confidence band limits (17.5, complemented by Property 9), unit tests per Schema_Validator error type (17.6, complemented by Properties 2-5), a dataset-generator count test (17.7), a Diagnosis_Validator pass/fail pair (17.8, complemented by Property 21), an offline-suite marker test (17.9), demo-load model-not-loaded test (17.10 → Property 23), Embedding_Cache completeness test (17.11), and the photo-metadata reported-progress test (17.12: each photo-linked Work_Package `percent_complete` equals `reported_progress` in the metadata, with no Discrepancy required for every photo). The photo check cache test (20.12) asserts that each cached AI Visible_Progress is present, within 0-100, carries the model id as provenance, and that the cached discrepancy flag equals `is_discrepancy(reported, AI value, margin)`. It does not assert equality with the metadata `visible_progress`.

**Tier separation in the test suite:** `tests/` is organized as `tests/tier1/` (Req 1-19 properties and units, must be green before any Tier 2 work starts per SDD Contract Checkpoint) and `tests/tier2/` (Req 20-24). Tier 2 property tests (Properties 24-29) can be written and run independently of Tier 2 UI wiring since they target pure functions (`vision.is_discrepancy`, `report.py` selection/rendering, form validation predicates).
