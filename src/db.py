"""Per-session Data_Store access.

Every visitor session owns a private SQLite database (in memory by default).
The `SessionRegistry` maps a session id to its `SessionStore`, bounded by
`MAX_SESSIONS` and an idle TTL. There is no module-level connection: the only
way to reach data is a `SessionStore` obtained from `get_store(session_id)`.
No absolute path is ever written to a table.
"""
from __future__ import annotations

import csv
import json
import re
import shutil
import sqlite3
import tempfile
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from types import MappingProxyType
from typing import Any, Callable, Mapping, Optional, TypeVar

from src import config
from src.models import (
    CostItemRecord,
    MatchRecord,
    ProjectRecord,
    WorkPackageRecord,
)

T = TypeVar("T")

_TEMP_DIR_PREFIX = "ff_sessions_"
_SESSION_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
_REPO_ROOT = Path(__file__).resolve().parent.parent


# --------------------------------------------------------------------------
# Schema
# --------------------------------------------------------------------------
_SCHEMA = """
CREATE TABLE IF NOT EXISTS projects (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id  TEXT NOT NULL UNIQUE,
    name        TEXT NOT NULL,
    type        TEXT NOT NULL,
    status_date TEXT NOT NULL,
    is_demo     INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS work_packages (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id       INTEGER NOT NULL REFERENCES projects(id),
    wbs_code         TEXT NOT NULL,
    wbs_name         TEXT NOT NULL,
    budget           REAL NOT NULL,
    planned_start    TEXT NOT NULL,
    planned_finish   TEXT NOT NULL,
    percent_complete REAL NOT NULL,
    UNIQUE (project_id, wbs_code)
);
CREATE TABLE IF NOT EXISTS cost_items (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id  INTEGER NOT NULL REFERENCES projects(id),
    description TEXT NOT NULL,
    amount      REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS matches (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    cost_item_id      INTEGER NOT NULL UNIQUE REFERENCES cost_items(id),
    work_package_code TEXT,
    score             REAL NOT NULL,
    band              TEXT NOT NULL,
    manual            INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS progress_reports (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    work_package_id  INTEGER NOT NULL REFERENCES work_packages(id),
    report_date      TEXT NOT NULL,
    percent_complete REAL NOT NULL,
    comment          TEXT NOT NULL DEFAULT '',
    photo_path       TEXT
);
-- progress_report_id and work_package_id are a nullable pair enforced in
-- application code. model_id records the vision model behind a cached or
-- live result. visible_progress is the AI estimate, reported_percent is the
-- contractor's figure; both are stored so the discrepancy is reproducible.
CREATE TABLE IF NOT EXISTS photo_checks (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    progress_report_id  INTEGER REFERENCES progress_reports(id),
    work_package_id     INTEGER REFERENCES work_packages(id),
    reported_percent    REAL,
    visible_progress    REAL,
    description         TEXT NOT NULL DEFAULT '',
    discrepancy_flagged INTEGER NOT NULL DEFAULT 0,
    model_id            TEXT,
    pending             INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_wp_project ON work_packages(project_id);
CREATE INDEX IF NOT EXISTS idx_ci_project ON cost_items(project_id);
CREATE INDEX IF NOT EXISTS idx_pr_wp ON progress_reports(work_package_id);
CREATE INDEX IF NOT EXISTS idx_pc_wp ON photo_checks(work_package_id);
CREATE INDEX IF NOT EXISTS idx_pc_pr ON photo_checks(progress_report_id);
"""


def init_schema(conn: sqlite3.Connection) -> None:
    """Create all tables if missing. Safe to call more than once."""
    conn.executescript(_SCHEMA)


# --------------------------------------------------------------------------
# SessionStore and SessionRegistry
# --------------------------------------------------------------------------
@dataclass
class SessionStore:
    session_id: str
    conn: sqlite3.Connection              # private to this session, never shared
    lock: threading.RLock                 # reruns may arrive on different threads
    created_at: float
    last_access: float
    db_file: Optional[Path] = None        # only set in file mode; never persisted in a table
    _tx_depth: int = field(default=0, repr=False)


_registry: "OrderedDict[str, SessionStore]" = OrderedDict()  # LRU order: oldest first
_registry_lock = threading.RLock()


def _sweep_stale_temp_dirs() -> None:
    """Delete leftover session temp directories from earlier processes."""
    try:
        base = Path(tempfile.gettempdir())
        for p in base.glob(_TEMP_DIR_PREFIX + "*"):
            if p.is_dir():
                shutil.rmtree(p, ignore_errors=True)
    except OSError:
        pass


_session_dir: Optional[Path] = None


def _get_session_dir() -> Path:
    global _session_dir
    if _session_dir is None or not _session_dir.exists():
        _session_dir = Path(tempfile.mkdtemp(prefix=_TEMP_DIR_PREFIX))
    return _session_dir


def _open_store(session_id: str, now: float) -> SessionStore:
    db_file: Optional[Path] = None
    if config.SESSION_DB_MODE == "file":
        if not _SESSION_ID_RE.match(session_id):
            raise ValueError("Invalid session id for file mode")
        db_file = _get_session_dir() / f"{session_id}.sqlite"
        conn = sqlite3.connect(str(db_file), check_same_thread=False, isolation_level=None)
    else:
        conn = sqlite3.connect(":memory:", check_same_thread=False, isolation_level=None)
    conn.execute("PRAGMA foreign_keys = ON")
    init_schema(conn)
    return SessionStore(
        session_id=session_id,
        conn=conn,
        lock=threading.RLock(),
        created_at=now,
        last_access=now,
        db_file=db_file,
    )


def _dispose(store: SessionStore) -> None:
    with store.lock:
        try:
            store.conn.close()
        except sqlite3.Error:
            pass
        if store.db_file is not None:
            for suffix in ("", "-journal", "-wal", "-shm"):
                try:
                    Path(str(store.db_file) + suffix).unlink()
                except OSError:
                    pass


def _evict_expired_locked(now: float) -> int:
    expired = [
        sid for sid, s in _registry.items()
        if now - s.last_access > config.SESSION_TTL_SECONDS
    ]
    for sid in expired:
        _dispose(_registry.pop(sid))
    return len(expired)


def evict_expired(now: Optional[float] = None) -> int:
    """TTL sweep. Returns the number of stores evicted."""
    now = time.time() if now is None else now
    with _registry_lock:
        return _evict_expired_locked(now)


def get_store(session_id: str) -> tuple[SessionStore, bool]:
    """Return (store, created_new) for a session.

    Evicts expired stores first. When the registry is full, evicts the least
    recently used store to make room.
    """
    now = time.time()
    with _registry_lock:
        _evict_expired_locked(now)
        store = _registry.get(session_id)
        if store is not None:
            store.last_access = now
            _registry.move_to_end(session_id)
            return store, False
        while len(_registry) >= config.MAX_SESSIONS:
            _, lru = _registry.popitem(last=False)
            _dispose(lru)
        store = _open_store(session_id, now)
        _registry[session_id] = store
        return store, True


def close_store(session_id: str) -> None:
    """Close the session's connection and delete its temp file, if any."""
    with _registry_lock:
        store = _registry.pop(session_id, None)
    if store is not None:
        _dispose(store)


def active_session_count() -> int:
    with _registry_lock:
        return len(_registry)


if config.SESSION_DB_MODE == "file":
    _sweep_stale_temp_dirs()


# --------------------------------------------------------------------------
# Transactions
# --------------------------------------------------------------------------
def run_in_transaction(store: SessionStore, fn: Callable[[sqlite3.Connection], T]) -> T:
    """Run fn in one transaction under store.lock; roll back on any exception.

    Nested calls join the outer transaction.
    """
    with store.lock:
        if store._tx_depth > 0:
            return fn(store.conn)
        store.conn.execute("BEGIN")
        store._tx_depth = 1
        try:
            result = fn(store.conn)
        except BaseException:
            store.conn.execute("ROLLBACK")
            raise
        else:
            store.conn.execute("COMMIT")
            return result
        finally:
            store._tx_depth = 0


# --------------------------------------------------------------------------
# Data access
# --------------------------------------------------------------------------
def _d(value: Any) -> str:
    return value.isoformat() if isinstance(value, date) else str(value)


def _insert_project(conn: sqlite3.Connection, project_id: str, name: str, type_: str,
                    status_date: Any, is_demo: bool) -> int:
    row = conn.execute("SELECT id FROM projects WHERE project_id = ?", (project_id,)).fetchone()
    if row is None:
        cur = conn.execute(
            "INSERT INTO projects (project_id, name, type, status_date, is_demo) VALUES (?,?,?,?,?)",
            (project_id, name, type_, _d(status_date), int(is_demo)),
        )
        return int(cur.lastrowid)
    conn.execute(
        "UPDATE projects SET name=?, type=?, status_date=?, is_demo=? WHERE id=?",
        (name, type_, _d(status_date), int(is_demo), row[0]),
    )
    return int(row[0])


def _insert_work_packages(conn: sqlite3.Connection, project_id: int, rows: list[dict]) -> None:
    for r in rows:
        conn.execute(
            """INSERT INTO work_packages
               (project_id, wbs_code, wbs_name, budget, planned_start, planned_finish, percent_complete)
               VALUES (?,?,?,?,?,?,?)
               ON CONFLICT(project_id, wbs_code) DO UPDATE SET
                 wbs_name=excluded.wbs_name, budget=excluded.budget,
                 planned_start=excluded.planned_start, planned_finish=excluded.planned_finish,
                 percent_complete=excluded.percent_complete""",
            (project_id, str(r["wbs_code"]), r["wbs_name"], float(r["budget"]),
             _d(r["planned_start"]), _d(r["planned_finish"]), float(r["percent_complete"])),
        )


def _delete_project_cost_items(conn: sqlite3.Connection, project_id: int) -> None:
    conn.execute(
        "DELETE FROM matches WHERE cost_item_id IN (SELECT id FROM cost_items WHERE project_id = ?)",
        (project_id,),
    )
    conn.execute("DELETE FROM cost_items WHERE project_id = ?", (project_id,))


def _insert_cost_items(conn: sqlite3.Connection, project_id: int, rows: list[dict]) -> None:
    conn.executemany(
        "INSERT INTO cost_items (project_id, description, amount) VALUES (?,?,?)",
        [(project_id, r["description"], float(r["amount"])) for r in rows],
    )


def upsert_project(store: SessionStore, project_id: str, name: str, type: str,
                   status_date: Any, is_demo: bool = False) -> int:
    """Insert or update a project by its string project_id. Returns the internal id."""
    return run_in_transaction(
        store, lambda c: _insert_project(c, project_id, name, type, status_date, is_demo)
    )


def upsert_work_packages(store: SessionStore, project_id: int, rows: list[dict]) -> None:
    """Insert or update packages by (project, wbs_code). Existing ids are kept.

    Row keys: wbs_code, wbs_name, budget, planned_start, planned_finish, percent_complete.
    """
    run_in_transaction(store, lambda c: _insert_work_packages(c, project_id, rows))


def upsert_cost_items(store: SessionStore, project_id: int, rows: list[dict]) -> None:
    """Replace the project's cost items (and their matches) with rows.

    Cost items have no natural key, so a new upload replaces the previous set.
    Row keys: description, amount.
    """
    def _do(c: sqlite3.Connection) -> None:
        _delete_project_cost_items(c, project_id)
        _insert_cost_items(c, project_id, rows)
    run_in_transaction(store, _do)


def save_matches(store: SessionStore, rows: list[MatchRecord]) -> None:
    """Insert or replace one match per cost item, in one transaction."""
    def _do(c: sqlite3.Connection) -> None:
        for m in rows:
            c.execute(
                """INSERT INTO matches (cost_item_id, work_package_code, score, band, manual)
                   VALUES (?,?,?,?,?)
                   ON CONFLICT(cost_item_id) DO UPDATE SET
                     work_package_code=excluded.work_package_code, score=excluded.score,
                     band=excluded.band, manual=excluded.manual""",
                (m.cost_item_id, m.work_package_code, float(m.score), m.band, int(m.manual)),
            )
    run_in_transaction(store, _do)


def _project_from_row(r: tuple) -> ProjectRecord:
    return ProjectRecord(
        id=r[0], project_id=r[1], name=r[2], type=r[3],
        status_date=date.fromisoformat(r[4]), is_demo=bool(r[5]),
    )


_PROJECT_COLS = "id, project_id, name, type, status_date, is_demo"


def get_project(store: SessionStore, project_id: int) -> ProjectRecord:
    with store.lock:
        r = store.conn.execute(
            f"SELECT {_PROJECT_COLS} FROM projects WHERE id = ?", (project_id,)
        ).fetchone()
    if r is None:
        raise KeyError(f"Project {project_id} not found")
    return _project_from_row(r)


def list_projects(store: SessionStore) -> list[ProjectRecord]:
    with store.lock:
        rows = store.conn.execute(f"SELECT {_PROJECT_COLS} FROM projects ORDER BY id").fetchall()
    return [_project_from_row(r) for r in rows]


def get_work_packages(store: SessionStore, project_id: int) -> list[WorkPackageRecord]:
    with store.lock:
        rows = store.conn.execute(
            """SELECT w.id, p.project_id, w.wbs_code, w.wbs_name, w.budget,
                      w.planned_start, w.planned_finish, w.percent_complete
               FROM work_packages w JOIN projects p ON p.id = w.project_id
               WHERE w.project_id = ? ORDER BY w.id""",
            (project_id,),
        ).fetchall()
    return [
        WorkPackageRecord(
            id=r[0], project_id=r[1], wbs_code=r[2], wbs_name=r[3], budget=r[4],
            planned_start=date.fromisoformat(r[5]), planned_finish=date.fromisoformat(r[6]),
            percent_complete=r[7],
        )
        for r in rows
    ]


def get_cost_items(store: SessionStore, project_id: int) -> list[CostItemRecord]:
    with store.lock:
        rows = store.conn.execute(
            """SELECT c.id, p.project_id, c.description, c.amount
               FROM cost_items c JOIN projects p ON p.id = c.project_id
               WHERE c.project_id = ? ORDER BY c.id""",
            (project_id,),
        ).fetchall()
    return [CostItemRecord(id=r[0], project_id=r[1], description=r[2], amount=r[3]) for r in rows]


def get_matches(store: SessionStore, project_id: int) -> list[MatchRecord]:
    with store.lock:
        rows = store.conn.execute(
            """SELECT m.cost_item_id, m.work_package_code, m.score, m.band, m.manual
               FROM matches m JOIN cost_items c ON c.id = m.cost_item_id
               WHERE c.project_id = ? ORDER BY m.cost_item_id""",
            (project_id,),
        ).fetchall()
    return [
        MatchRecord(cost_item_id=r[0], work_package_code=r[1], score=r[2], band=r[3], manual=bool(r[4]))
        for r in rows
    ]


# --------------------------------------------------------------------------
# Demo bundle (read-only, loaded once per process)
# --------------------------------------------------------------------------
class DemoDataMissingError(FileNotFoundError):
    """Raised when data/synthetic/ files are missing."""


@dataclass(frozen=True)
class DemoBundle:
    status_date: date
    projects: tuple[Mapping[str, Any], ...]
    work_packages: tuple[Mapping[str, Any], ...]
    cost_items: tuple[Mapping[str, Any], ...]
    # Embedding_Cache / Output_Cache JSON, keyed by file stem. Empty when absent.
    caches: Mapping[str, Any]


_CACHE_FILES = ("matches", "diagnoses", "photo_checks", "site_reports")
_bundle: Optional[DemoBundle] = None
_bundle_lock = threading.Lock()


def _freeze(obj: Any) -> Any:
    if isinstance(obj, dict):
        return MappingProxyType({k: _freeze(v) for k, v in obj.items()})
    if isinstance(obj, list):
        return tuple(_freeze(v) for v in obj)
    return obj


def _read_csv(path: Path) -> list[dict]:
    if not path.is_file():
        raise DemoDataMissingError(
            f"Missing {path.name}. Run `python scripts/generate_synthetic.py`."
        )
    with path.open(newline="", encoding="utf-8-sig") as fh:
        return list(csv.DictReader(fh))


def load_demo_bundle() -> DemoBundle:
    """Read data/synthetic/ and its caches once; return immutable data."""
    global _bundle
    with _bundle_lock:
        if _bundle is not None:
            return _bundle
        syn = _REPO_ROOT / config.SYNTHETIC_DIR
        cache = _REPO_ROOT / config.CACHE_DIR
        meta_path = syn / "dataset.json"
        if not meta_path.is_file():
            raise DemoDataMissingError(
                "Missing dataset.json. Run `python scripts/generate_synthetic.py`."
            )
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        projects = _read_csv(syn / "projects.csv")
        wbs = _read_csv(syn / "wbs.csv")
        cbs = _read_csv(syn / "cbs.csv")
        caches: dict[str, Any] = {}
        for stem in _CACHE_FILES:
            p = cache / f"{stem}.json"
            if p.is_file():
                caches[stem] = _freeze(json.loads(p.read_text(encoding="utf-8")))
        _bundle = DemoBundle(
            status_date=date.fromisoformat(meta["status_date"]),
            projects=tuple(MappingProxyType(r) for r in projects),
            work_packages=tuple(MappingProxyType(r) for r in wbs),
            cost_items=tuple(MappingProxyType(r) for r in cbs),
            caches=MappingProxyType(caches),
        )
        return _bundle


def seed_demo(store: SessionStore, bundle: DemoBundle) -> None:
    """Replace the demo rows of this session with the bundle, in one transaction.

    Non-demo projects are kept. A demo project whose id collides with a
    non-demo project is skipped so user data is never overwritten.
    """
    def _do(c: sqlite3.Connection) -> None:
        demo_ids = [r[0] for r in c.execute("SELECT id FROM projects WHERE is_demo = 1")]
        for pid in demo_ids:
            _delete_project_cost_items(c, pid)
            c.execute(
                "DELETE FROM photo_checks WHERE work_package_id IN "
                "(SELECT id FROM work_packages WHERE project_id = ?) "
                "OR progress_report_id IN (SELECT pr.id FROM progress_reports pr "
                "JOIN work_packages w ON w.id = pr.work_package_id WHERE w.project_id = ?)",
                (pid, pid),
            )
            c.execute(
                "DELETE FROM progress_reports WHERE work_package_id IN "
                "(SELECT id FROM work_packages WHERE project_id = ?)", (pid,),
            )
            c.execute("DELETE FROM work_packages WHERE project_id = ?", (pid,))
            c.execute("DELETE FROM projects WHERE id = ?", (pid,))

        taken = {r[0] for r in c.execute("SELECT project_id FROM projects")}
        wbs_by: dict[str, list[dict]] = {}
        for r in bundle.work_packages:
            wbs_by.setdefault(r["project_id"], []).append(dict(r))
        cbs_by: dict[str, list[dict]] = {}
        for r in bundle.cost_items:
            cbs_by.setdefault(r["project_id"], []).append(dict(r))

        for p in bundle.projects:
            if p["project_id"] in taken:
                continue
            pid = _insert_project(c, p["project_id"], p["name"], p["type"], bundle.status_date, True)
            _insert_work_packages(c, pid, wbs_by.get(p["project_id"], []))
            _insert_cost_items(c, pid, cbs_by.get(p["project_id"], []))

    run_in_transaction(store, _do)
