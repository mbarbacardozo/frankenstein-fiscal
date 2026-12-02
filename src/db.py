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
    Candidate,
    CbsRow,
    ChangeOrderRecord,
    SnapshotRecord,
    CostItemRecord,
    MatchRecord,
    PhotoCheckRecord,
    ProgressReportRecord,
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
    scope_description TEXT NOT NULL DEFAULT '',
    budget           REAL NOT NULL,
    planned_start    TEXT NOT NULL,
    planned_finish   TEXT NOT NULL,
    percent_complete REAL NOT NULL,
    UNIQUE (project_id, wbs_code)
);
-- Chapter_Rows and Cost_Items of the BOQ. Only row_type = 'item' rows get a match.
CREATE TABLE IF NOT EXISTS cbs_rows (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id  INTEGER NOT NULL REFERENCES projects(id),
    code        TEXT NOT NULL,
    parent_code TEXT,
    row_type    TEXT NOT NULL CHECK (row_type IN ('chapter', 'item')),
    description TEXT NOT NULL,
    unit        TEXT,
    quantity    REAL,
    unit_price  REAL,
    total       REAL NOT NULL,
    amount      REAL,
    UNIQUE (project_id, code)
);
CREATE TABLE IF NOT EXISTS matches (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    cbs_row_id        INTEGER NOT NULL UNIQUE REFERENCES cbs_rows(id),
    work_package_code TEXT,
    score             REAL NOT NULL,
    band              TEXT NOT NULL,
    manual            INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS match_candidates (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    match_id          INTEGER NOT NULL REFERENCES matches(id),
    rank              INTEGER NOT NULL CHECK (rank BETWEEN 1 AND 3),
    work_package_code TEXT NOT NULL,
    score             REAL NOT NULL,
    UNIQUE (match_id, rank)
);
CREATE TABLE IF NOT EXISTS change_orders (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id  INTEGER NOT NULL REFERENCES projects(id),
    co_id       TEXT NOT NULL,
    wbs_code    TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    amount_usd  REAL NOT NULL,            -- signed: negative for a deductive order
    status      TEXT NOT NULL CHECK (status IN ('approved', 'pending')),
    co_date     TEXT NOT NULL,
    UNIQUE (project_id, co_id)
);
-- Insert-only: db.py has no function that updates or deletes a snapshot.
CREATE TABLE IF NOT EXISTS weekly_snapshots (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id      INTEGER NOT NULL REFERENCES projects(id),
    wbs_code        TEXT NOT NULL,
    snapshot_date   TEXT NOT NULL,
    actual_percent  REAL NOT NULL,
    actual_cost_usd REAL NOT NULL,
    UNIQUE (project_id, wbs_code, snapshot_date)
);
CREATE TABLE IF NOT EXISTS progress_reports (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    work_package_id  INTEGER NOT NULL REFERENCES work_packages(id),
    report_date      TEXT NOT NULL,
    percent_complete REAL NOT NULL,
    comment          TEXT NOT NULL DEFAULT '',
    photo_path       TEXT,
    photo_data       BLOB,
    reported_by      TEXT NOT NULL DEFAULT 'Guest',
    reported_role    TEXT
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
    pending             INTEGER NOT NULL DEFAULT 0,
    provider            TEXT,
    source              TEXT NOT NULL DEFAULT 'llm',
    photo_path          TEXT,
    photo_data          BLOB
);
CREATE INDEX IF NOT EXISTS idx_wp_project ON work_packages(project_id);
CREATE INDEX IF NOT EXISTS idx_cbs_project ON cbs_rows(project_id);
CREATE INDEX IF NOT EXISTS idx_co_project ON change_orders(project_id);
CREATE INDEX IF NOT EXISTS idx_ws_project ON weekly_snapshots(project_id);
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
    load_count: int = 0                   # +1 per demo load or upload; the Deviation_Board regenerates on change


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
               (project_id, wbs_code, wbs_name, scope_description, budget,
                planned_start, planned_finish, percent_complete)
               VALUES (?,?,?,?,?,?,?,?)
               ON CONFLICT(project_id, wbs_code) DO UPDATE SET
                 wbs_name=excluded.wbs_name, scope_description=excluded.scope_description,
                 budget=excluded.budget,
                 planned_start=excluded.planned_start, planned_finish=excluded.planned_finish,
                 percent_complete=excluded.percent_complete""",
            (project_id, str(r["wbs_code"]), r["wbs_name"], str(r.get("scope_description") or ""),
             float(r["budget"]),
             _d(r["planned_start"]), _d(r["planned_finish"]), float(r["percent_complete"])),
        )


def _delete_project_cbs(conn: sqlite3.Connection, project_id: int) -> None:
    """Remove a project's CBS rows with their matches and candidates."""
    ids = "(SELECT id FROM cbs_rows WHERE project_id = ?)"
    conn.execute(
        f"DELETE FROM match_candidates WHERE match_id IN "
        f"(SELECT id FROM matches WHERE cbs_row_id IN {ids})", (project_id,))
    conn.execute(f"DELETE FROM matches WHERE cbs_row_id IN {ids}", (project_id,))
    conn.execute("DELETE FROM cbs_rows WHERE project_id = ?", (project_id,))


def _opt_float(v: Any) -> Optional[float]:
    return None if v is None or v == "" else float(v)


def _insert_cbs_rows(conn: sqlite3.Connection, project_id: int, rows: list[CbsRow]) -> None:
    for r in rows:
        conn.execute(
            """INSERT INTO cbs_rows
               (project_id, code, parent_code, row_type, description, unit,
                quantity, unit_price, total, amount)
               VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (project_id, r.code, r.parent_code, r.row_type, r.description, r.unit,
             _opt_float(r.quantity), _opt_float(r.unit_price), float(r.total),
             _opt_float(r.amount)),
        )


def _purge_project(conn: sqlite3.Connection, pid: int) -> None:
    """Remove a project and everything it owns (used when replacing demo rows)."""
    _delete_project_cbs(conn, pid)
    conn.execute(
        "DELETE FROM photo_checks WHERE work_package_id IN "
        "(SELECT id FROM work_packages WHERE project_id = ?) "
        "OR progress_report_id IN (SELECT pr.id FROM progress_reports pr "
        "JOIN work_packages w ON w.id = pr.work_package_id WHERE w.project_id = ?)",
        (pid, pid),
    )
    conn.execute(
        "DELETE FROM progress_reports WHERE work_package_id IN "
        "(SELECT id FROM work_packages WHERE project_id = ?)", (pid,),
    )
    conn.execute("DELETE FROM change_orders WHERE project_id = ?", (pid,))
    conn.execute("DELETE FROM weekly_snapshots WHERE project_id = ?", (pid,))
    conn.execute("DELETE FROM work_packages WHERE project_id = ?", (pid,))
    conn.execute("DELETE FROM projects WHERE id = ?", (pid,))


def _insert_change_orders(conn: sqlite3.Connection, project_id: int,
                          rows: list[ChangeOrderRecord]) -> None:
    for r in rows:
        conn.execute(
            """INSERT INTO change_orders
               (project_id, co_id, wbs_code, description, amount_usd, status, co_date)
               VALUES (?,?,?,?,?,?,?)""",
            (project_id, r.co_id, r.wbs_code, r.description, float(r.amount_usd),
             r.status, _d(r.date)),
        )


def _insert_snapshots(conn: sqlite3.Connection, project_id: int,
                      rows: list[SnapshotRecord]) -> None:
    for r in rows:
        conn.execute(
            """INSERT INTO weekly_snapshots
               (project_id, wbs_code, snapshot_date, actual_percent, actual_cost_usd)
               VALUES (?,?,?,?,?)""",
            (project_id, r.wbs_code, _d(r.snapshot_date), float(r.actual_percent),
             float(r.actual_cost_usd)),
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
    store.load_count += 1


def upsert_cost_items(store: SessionStore, project_id: int, rows: list[dict]) -> None:
    """Replace the project's cost items (and their matches) with rows.

    Convenience wrapper over `upsert_cbs_rows` for flat items without a BOQ
    hierarchy. Row keys: description, amount.
    """
    items = [
        CbsRow(project_id="", code=f"1.1.{i}", parent_code="1.1", row_type="item",
               description=r["description"], unit="", quantity=1.0,
               unit_price=float(r["amount"]), total=float(r["amount"]))
        for i, r in enumerate(rows, start=1)
    ]
    upsert_cbs_rows(store, project_id, items)


def upsert_cbs_rows(store: SessionStore, project_id: int, rows: list[CbsRow]) -> None:
    """Replace the project's CBS (Chapter_Rows and Cost_Items) with rows.

    A new upload replaces the previous set, so earlier matches and candidates
    of the project are removed with it. One transaction.
    """
    def _do(c: sqlite3.Connection) -> None:
        _delete_project_cbs(c, project_id)
        _insert_cbs_rows(c, project_id, rows)
    run_in_transaction(store, _do)
    store.load_count += 1


def save_matches(store: SessionStore, rows: list[MatchRecord]) -> None:
    """Insert or replace one match per Cost_Item and its Top3_Candidates.

    Candidates are rewritten only when the record carries some, so a manual
    reassignment (no candidates) leaves the stored ones unchanged.
    """
    def _do(c: sqlite3.Connection) -> None:
        for m in rows:
            c.execute(
                """INSERT INTO matches (cbs_row_id, work_package_code, score, band, manual)
                   VALUES (?,?,?,?,?)
                   ON CONFLICT(cbs_row_id) DO UPDATE SET
                     work_package_code=excluded.work_package_code, score=excluded.score,
                     band=excluded.band, manual=excluded.manual""",
                (m.cost_item_id, m.work_package_code, float(m.score), m.band, int(m.manual)),
            )
            if not m.candidates:
                continue
            mid = c.execute("SELECT id FROM matches WHERE cbs_row_id = ?",
                            (m.cost_item_id,)).fetchone()[0]
            c.execute("DELETE FROM match_candidates WHERE match_id = ?", (mid,))
            for rank, cand in enumerate(m.candidates[:3], start=1):
                c.execute(
                    "INSERT INTO match_candidates (match_id, rank, work_package_code, score) "
                    "VALUES (?,?,?,?)",
                    (mid, rank, cand.work_package_code, float(cand.score)),
                )
    run_in_transaction(store, _do)


def save_change_orders(store: SessionStore, project_id: int,
                       rows: list[ChangeOrderRecord]) -> None:
    """Replace the project's Change_Orders with rows (signed amounts allowed)."""
    def _do(c: sqlite3.Connection) -> None:
        c.execute("DELETE FROM change_orders WHERE project_id = ?", (project_id,))
        _insert_change_orders(c, project_id, rows)
    run_in_transaction(store, _do)


def get_change_orders(store: SessionStore, project_id: int) -> list[ChangeOrderRecord]:
    with store.lock:
        rows = store.conn.execute(
            """SELECT o.id, p.project_id, o.co_id, o.wbs_code, o.description,
                      o.amount_usd, o.status, o.co_date
               FROM change_orders o JOIN projects p ON p.id = o.project_id
               WHERE o.project_id = ? ORDER BY o.id""",
            (project_id,),
        ).fetchall()
    return [
        ChangeOrderRecord(id=r[0], project_id=r[1], co_id=r[2], wbs_code=r[3],
                          description=r[4], amount_usd=r[5], status=r[6],
                          date=date.fromisoformat(r[7]))
        for r in rows
    ]


def save_snapshots(store: SessionStore, project_id: int, rows: list[SnapshotRecord]) -> None:
    """Insert Weekly_Snapshots. Insert only: a duplicate key fails and rolls back."""
    run_in_transaction(store, lambda c: _insert_snapshots(c, project_id, rows))


def append_snapshot(store: SessionStore, row: SnapshotRecord) -> None:
    """Append one Weekly_Snapshot for the project named by `row.project_id`."""
    def _do(c: sqlite3.Connection) -> None:
        r = c.execute("SELECT id FROM projects WHERE project_id = ?",
                      (row.project_id,)).fetchone()
        if r is None:
            raise KeyError(f"Project {row.project_id!r} not found")
        _insert_snapshots(c, int(r[0]), [row])
    run_in_transaction(store, _do)


def advance_status_date(store: SessionStore, project_id: int, new_date: date) -> date:
    """Set the project Status_Date to `new_date` when it is later; never moves backwards.
    Returns the Status_Date after the call. Joins an outer transaction (Req 21.15)."""
    def _do(c: sqlite3.Connection) -> date:
        r = c.execute("SELECT status_date FROM projects WHERE id = ?", (project_id,)).fetchone()
        if r is None:
            raise KeyError(f"Project {project_id!r} not found")
        current = date.fromisoformat(r[0])
        if new_date > current:
            c.execute("UPDATE projects SET status_date = ? WHERE id = ?", (_d(new_date), project_id))
            return new_date
        return current
    return run_in_transaction(store, _do)
def get_snapshots(store: SessionStore, project_id: int) -> list[SnapshotRecord]:
    with store.lock:
        rows = store.conn.execute(
            """SELECT s.id, p.project_id, s.wbs_code, s.snapshot_date,
                      s.actual_percent, s.actual_cost_usd
               FROM weekly_snapshots s JOIN projects p ON p.id = s.project_id
               WHERE s.project_id = ? ORDER BY s.snapshot_date, s.id""",
            (project_id,),
        ).fetchall()
    return [
        SnapshotRecord(id=r[0], project_id=r[1], wbs_code=r[2],
                       snapshot_date=date.fromisoformat(r[3]),
                       actual_percent=r[4], actual_cost_usd=r[5])
        for r in rows
    ]


# --- Progress_Reports (append-only) and photo checks (Req 20.3, 21.4, 22) ---------------------------
# There is deliberately no update or delete function for a Progress_Report.

def _check_relative(path: Optional[str]) -> None:
    if path and (Path(path).is_absolute() or re.match(r"^[A-Za-z]:", path)):
        raise ValueError("photo_path must be a file name or a repository-relative path")


def save_progress_report(store: SessionStore, report: ProgressReportRecord) -> int:
    """Append one Progress_Report and return its id. Joins an outer transaction."""
    _check_relative(report.photo_path)
    def _do(c: sqlite3.Connection) -> int:
        cur = c.execute(
            """INSERT INTO progress_reports (work_package_id, report_date, percent_complete,
                   comment, photo_path, photo_data, reported_by, reported_role)
               VALUES (?,?,?,?,?,?,?,?)""",
            (report.work_package_id, _d(report.report_date), float(report.percent_complete),
             report.comment or "", report.photo_path, report.photo_data,
             report.reported_by or "Guest", report.reported_role))
        return int(cur.lastrowid)
    return run_in_transaction(store, _do)


def set_package_percent(store: SessionStore, work_package_id: int, percent: float) -> None:
    """Set a Work_Package percent complete (used only by a saved Progress_Report)."""
    run_in_transaction(store, lambda c: c.execute(
        "UPDATE work_packages SET percent_complete = ? WHERE id = ?", (float(percent), work_package_id)))


_PR_COLS = """pr.id, pr.work_package_id, pr.report_date, pr.percent_complete, pr.comment,
              pr.photo_path, pr.photo_data, pr.reported_by, pr.reported_role"""


def _report_from_row(r: tuple) -> ProgressReportRecord:
    return ProgressReportRecord(
        id=r[0], work_package_id=r[1], report_date=date.fromisoformat(r[2]),
        percent_complete=r[3], comment=r[4], photo_path=r[5], photo_data=r[6],
        reported_by=r[7], reported_role=r[8])


def list_progress_reports(store: SessionStore, project_id: Optional[int] = None,
                          work_package_id: Optional[int] = None) -> list[ProgressReportRecord]:
    """Report_History, newest first (report date, then insertion order), optionally filtered."""
    sql = (f"SELECT {_PR_COLS} FROM progress_reports pr "
           "JOIN work_packages w ON w.id = pr.work_package_id WHERE 1=1")
    args: list[Any] = []
    if project_id is not None:
        sql += " AND w.project_id = ?"
        args.append(project_id)
    if work_package_id is not None:
        sql += " AND pr.work_package_id = ?"
        args.append(work_package_id)
    sql += " ORDER BY pr.report_date DESC, pr.id DESC"
    with store.lock:
        rows = store.conn.execute(sql, args).fetchall()
    return [_report_from_row(r) for r in rows]


def save_photo_check(store: SessionStore, check: PhotoCheckRecord) -> int:
    """Store one photo check (linked to a report or to a Work_Package) and return its id."""
    if check.progress_report_id is None and check.work_package_id is None:
        raise ValueError("A photo check needs a progress_report_id or a work_package_id")
    _check_relative(check.photo_path)
    def _do(c: sqlite3.Connection) -> int:
        cur = c.execute(
            """INSERT INTO photo_checks (progress_report_id, work_package_id, reported_percent,
                   visible_progress, description, discrepancy_flagged, model_id, pending,
                   provider, source, photo_path, photo_data)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
            (check.progress_report_id, check.work_package_id, check.reported_percent,
             check.visible_progress, check.description or "", int(bool(check.discrepancy_flagged)),
             check.model_id, int(bool(check.pending)), check.provider, check.source or "llm",
             check.photo_path, check.photo_data))
        return int(cur.lastrowid)
    return run_in_transaction(store, _do)


def mark_photo_check_pending(store: SessionStore, *, progress_report_id: Optional[int] = None,
                             work_package_id: Optional[int] = None,
                             reported_percent: Optional[float] = None,
                             photo_path: Optional[str] = None,
                             photo_data: Optional[bytes] = None) -> int:
    """Record a failed check as pending (Req 21.10); the photo is kept with it."""
    return save_photo_check(store, PhotoCheckRecord(
        reported_percent=reported_percent, progress_report_id=progress_report_id,
        work_package_id=work_package_id, pending=True, photo_path=photo_path,
        photo_data=photo_data))


def get_photo_checks(store: SessionStore, project_id: Optional[int] = None, *,
                     work_package_id: Optional[int] = None,
                     progress_report_id: Optional[int] = None) -> list[PhotoCheckRecord]:
    """Photo checks, newest first. The Work_Package of a report-linked check is the report's."""
    sql = """SELECT pc.id, pc.progress_report_id, COALESCE(pc.work_package_id, pr.work_package_id),
                    pc.reported_percent, pc.visible_progress, pc.description,
                    pc.discrepancy_flagged, pc.model_id, pc.provider, pc.pending, pc.source,
                    pc.photo_path, pc.photo_data
             FROM photo_checks pc
             LEFT JOIN progress_reports pr ON pr.id = pc.progress_report_id
             JOIN work_packages w ON w.id = COALESCE(pc.work_package_id, pr.work_package_id)
             WHERE 1=1"""
    args: list[Any] = []
    if project_id is not None:
        sql += " AND w.project_id = ?"
        args.append(project_id)
    if work_package_id is not None:
        sql += " AND w.id = ?"
        args.append(work_package_id)
    if progress_report_id is not None:
        sql += " AND pc.progress_report_id = ?"
        args.append(progress_report_id)
    sql += " ORDER BY pc.id DESC"
    with store.lock:
        rows = store.conn.execute(sql, args).fetchall()
    return [PhotoCheckRecord(
        id=r[0], progress_report_id=r[1], work_package_id=r[2], reported_percent=r[3],
        visible_progress=r[4], description=r[5], discrepancy_flagged=bool(r[6]), model_id=r[7],
        provider=r[8], pending=bool(r[9]), source=r[10], photo_path=r[11], photo_data=r[12])
        for r in rows]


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
                      w.planned_start, w.planned_finish, w.percent_complete,
                      w.scope_description
               FROM work_packages w JOIN projects p ON p.id = w.project_id
               WHERE w.project_id = ? ORDER BY w.id""",
            (project_id,),
        ).fetchall()
    return [
        WorkPackageRecord(
            id=r[0], project_id=r[1], wbs_code=r[2], wbs_name=r[3], budget=r[4],
            planned_start=date.fromisoformat(r[5]), planned_finish=date.fromisoformat(r[6]),
            percent_complete=r[7], scope_description=r[8],
        )
        for r in rows
    ]


def get_cbs_rows(store: SessionStore, project_id: int) -> list[CbsRow]:
    """All BOQ rows of a project (Chapter_Rows and Cost_Items) in insertion order."""
    with store.lock:
        rows = store.conn.execute(
            """SELECT c.id, p.project_id, c.code, c.parent_code, c.row_type, c.description,
                      c.unit, c.quantity, c.unit_price, c.total, c.amount
               FROM cbs_rows c JOIN projects p ON p.id = c.project_id
               WHERE c.project_id = ? ORDER BY c.id""",
            (project_id,),
        ).fetchall()
    return [
        CbsRow(id=r[0], project_id=r[1], code=r[2], parent_code=r[3], row_type=r[4],
               description=r[5], unit=r[6], quantity=r[7], unit_price=r[8],
               total=r[9], amount=r[10])
        for r in rows
    ]


def get_cost_items(store: SessionStore, project_id: int) -> list[CostItemRecord]:
    """Cost_Items only (row_type 'item'); `amount` is the item total."""
    with store.lock:
        rows = store.conn.execute(
            """SELECT c.id, p.project_id, c.description, c.total
               FROM cbs_rows c JOIN projects p ON p.id = c.project_id
               WHERE c.project_id = ? AND c.row_type = 'item' ORDER BY c.id""",
            (project_id,),
        ).fetchall()
    return [CostItemRecord(id=r[0], project_id=r[1], description=r[2], amount=r[3]) for r in rows]


def get_cost_item_project(store: SessionStore, cost_item_id: int) -> Optional[int]:
    """Internal project id that owns the Cost_Item, or None when unknown."""
    with store.lock:
        r = store.conn.execute(
            "SELECT project_id FROM cbs_rows WHERE id = ? AND row_type = 'item'",
            (cost_item_id,),
        ).fetchone()
    return None if r is None else int(r[0])


def get_matches(store: SessionStore, project_id: int) -> list[MatchRecord]:
    with store.lock:
        rows = store.conn.execute(
            """SELECT m.id, m.cbs_row_id, m.work_package_code, m.score, m.band, m.manual
               FROM matches m JOIN cbs_rows c ON c.id = m.cbs_row_id
               WHERE c.project_id = ? ORDER BY m.cbs_row_id""",
            (project_id,),
        ).fetchall()
        cands: dict[int, list[Candidate]] = {}
        for mid, code, score in store.conn.execute(
            """SELECT k.match_id, k.work_package_code, k.score
               FROM match_candidates k
               JOIN matches m ON m.id = k.match_id
               JOIN cbs_rows c ON c.id = m.cbs_row_id
               WHERE c.project_id = ? ORDER BY k.match_id, k.rank""",
            (project_id,),
        ):
            cands.setdefault(mid, []).append(Candidate(work_package_code=code, score=score))
    return [
        MatchRecord(cost_item_id=r[1], work_package_code=r[2], score=r[3], band=r[4],
                    manual=bool(r[5]), candidates=tuple(cands.get(r[0], ())))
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
    cost_items: tuple[Mapping[str, Any], ...]   # CBS rows as read from cbs.csv
    change_orders: tuple[Mapping[str, Any], ...] = ()
    snapshots: tuple[Mapping[str, Any], ...] = ()
    # Embedding_Cache / Output_Cache JSON, keyed by file stem. Empty when absent.
    # "matches" holds top-1 and Top3_Candidates; "accuracy" holds accuracy.json.
    caches: Mapping[str, Any] = MappingProxyType({})


_CACHE_FILES = ("matches", "accuracy", "diagnoses", "photo_checks", "site_reports",
                "board_explanations")
_bundle: Optional[DemoBundle] = None
_bundle_lock = threading.Lock()


def output_provenance(entry: Any) -> Optional[tuple[str, str]]:
    """Return (provider, model_id) of one Output_Cache entry, or None when the
    entry lacks either field (Req 13.9). Works on cached diagnoses, photo
    checks and site reports alike."""
    if not hasattr(entry, "get"):
        return None
    provider, model_id = entry.get("provider"), entry.get("model_id")
    if not provider or not model_id:
        return None
    return str(provider), str(model_id)


# Keys that mark a dict as one Output_Cache entry (diagnosis, photo check or site report).
_ENTRY_MARKERS = ("text", "markdown", "visible_progress")
def entries_missing_provenance(data: Any, _path: str = "") -> list[str]:
    """Paths of the Output_Cache entries in `data` that lack `provider` or `model_id`.
    `data` is the content of a diagnoses.json, photo_checks.json or site_reports.json
    file (nested dicts and lists); an entry is any dict holding one of the entry
    markers. An empty list means every entry records its provider and model (Req 13.9).
    """
    if hasattr(data, "get") and any(k in data for k in _ENTRY_MARKERS):
        return [] if output_provenance(data) else [_path or "<root>"]
    if hasattr(data, "items"):
        out: list[str] = []
        for key, value in data.items():
            out += entries_missing_provenance(value, f"{_path}/{key}" if _path else str(key))
        return out
    if isinstance(data, (list, tuple)):
        out = []
        for i, value in enumerate(data):
            out += entries_missing_provenance(value, f"{_path}[{i}]")
        return out
    return []
def _freeze(obj: Any) -> Any:
    if isinstance(obj, dict):
        return MappingProxyType({k: _freeze(v) for k, v in obj.items()})
    if isinstance(obj, list):
        return tuple(_freeze(v) for v in obj)
    return obj


def _read_csv(path: Path, optional: bool = False) -> list[dict]:
    if not path.is_file():
        if optional:
            return []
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
        change_orders = _read_csv(syn / "change_orders.csv", optional=True)
        snapshots = _read_csv(syn / "snapshots.csv", optional=True)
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
            change_orders=tuple(MappingProxyType(r) for r in change_orders),
            snapshots=tuple(MappingProxyType(r) for r in snapshots),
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
            _purge_project(c, pid)

        taken = {r[0] for r in c.execute("SELECT project_id FROM projects")}
        by: dict[str, dict[str, list[dict]]] = {
            k: {} for k in ("wbs", "cbs", "co", "snap")}
        for key, source in (("wbs", bundle.work_packages), ("cbs", bundle.cost_items),
                            ("co", bundle.change_orders), ("snap", bundle.snapshots)):
            for r in source:
                by[key].setdefault(r["project_id"], []).append(dict(r))
        cached_matches = bundle.caches.get("matches") or {}

        for p in bundle.projects:
            key = p["project_id"]
            if key in taken:
                continue
            pid = _insert_project(c, key, p["name"], p["type"], bundle.status_date, True)
            _insert_work_packages(c, pid, by["wbs"].get(key, []))
            _insert_cbs_rows(c, pid, _demo_cbs_rows(key, by["cbs"].get(key, [])))
            _insert_change_orders(c, pid, [
                ChangeOrderRecord(
                    project_id=key, co_id=r["co_id"], wbs_code=r["wbs_code"],
                    description=r.get("description") or "",
                    amount_usd=float(r["amount_usd"]), status=r["status"],
                    date=date.fromisoformat(r["date"]))
                for r in by["co"].get(key, [])])
            _insert_snapshots(c, pid, [
                SnapshotRecord(
                    project_id=key, wbs_code=r["wbs_code"],
                    snapshot_date=date.fromisoformat(r["snapshot_date"]),
                    actual_percent=float(r["actual_percent"]),
                    actual_cost_usd=float(r["actual_cost_usd"]))
                for r in by["snap"].get(key, [])])
            _seed_cached_matches(c, pid, cached_matches.get(key) if hasattr(
                cached_matches, "get") else None)
            cached_photos = bundle.caches.get("photo_checks") or {}
            _seed_cached_photo_checks(c, pid, cached_photos.get(key) if hasattr(
                cached_photos, "get") else None)

    run_in_transaction(store, _do)
    store.load_count += 1


def _demo_cbs_rows(project_key: str, rows: list[dict]) -> list[CbsRow]:
    """Turn cbs.csv rows into CbsRow objects.

    Accepts the BOQ layout (code, unit, quantity, unit_price, total) and, as a
    fallback, the flat layout (description, amount) as items under chapter 1.1.
    """
    out: list[CbsRow] = []
    for i, r in enumerate(rows, start=1):
        if "code" in r:
            code = r["code"]
            is_chapter = not (r.get("unit") or r.get("quantity") or r.get("unit_price"))
            parent = code.rsplit(".", 1)[0] if code.count(".") >= 2 else None
            if is_chapter and code.count(".") == 1 and not code.endswith("."):
                parent = code.split(".")[0] + "."
            out.append(CbsRow(
                project_id=project_key, code=code, parent_code=parent or None,
                row_type="chapter" if is_chapter else "item",
                description=r["description"],
                unit=None if is_chapter else r.get("unit"),
                quantity=None if is_chapter else _opt_float(r.get("quantity")),
                unit_price=None if is_chapter else _opt_float(r.get("unit_price")),
                total=float(r["total"]), amount=_opt_float(r.get("amount"))))
        else:
            amt = float(r["amount"])
            out.append(CbsRow(
                project_id=project_key, code=f"1.1.{i}", parent_code="1.1", row_type="item",
                description=r["description"], unit="", quantity=1.0, unit_price=amt,
                total=amt))
    return out


def _seed_cached_photo_checks(c: sqlite3.Connection, pid: int, entries: Any) -> None:
    """Copy the Output_Cache photo checks of one demo project (keyed by wbs_code) as source "cache".
    An entry without provider, model id or a valid AI value is skipped. The flag is recomputed."""
    from src import vision
    if not entries or not hasattr(entries, "items"):
        return
    ids = {r[0]: r[1] for r in c.execute(
        "SELECT wbs_code, id FROM work_packages WHERE project_id = ?", (pid,))}
    for code, e in entries.items():
        visible = vision.valid_progress(e.get("visible_progress")) if hasattr(e, "get") else None
        reported = vision.valid_progress(e.get("reported_percent")) if hasattr(e, "get") else None
        if code not in ids or visible is None or reported is None or output_provenance(e) is None:
            continue
        c.execute(
            "INSERT INTO photo_checks (work_package_id, reported_percent, visible_progress, description, "
            "discrepancy_flagged, model_id, pending, provider, source, photo_path) "
            "VALUES (?,?,?,?,?,?,0,?, 'cache', ?)",
            (ids[code], reported, visible, str(e.get("description", "")),
             int(vision.is_discrepancy(reported, visible)), str(e["model_id"]), str(e["provider"]),
             str(e["file"]) if e.get("file") else None))
def _seed_cached_matches(c: sqlite3.Connection, pid: int, entries: Any) -> None:
    """Copy Embedding_Cache matches (top-1 and candidates) for one project.

    Entries are linked to Cost_Items by `code`, else by `description`. Entries
    that match no item are skipped; the matching layer reports them as pending.
    """
    if not entries:
        return
    items = c.execute(
        "SELECT id, code, description FROM cbs_rows WHERE project_id = ? AND row_type = 'item'",
        (pid,),
    ).fetchall()
    by_code = {r[1]: r[0] for r in items}
    by_desc = {r[2]: r[0] for r in items}
    for e in entries:
        row_id = by_code.get(e.get("code")) or by_desc.get(e.get("description"))
        if row_id is None or e.get("work_package_code") is None and not e.get("band"):
            continue
        cands = tuple(
            Candidate(work_package_code=k["work_package_code"], score=float(k["score"]))
            for k in (e.get("candidates") or ()))
        c.execute(
            "INSERT OR REPLACE INTO matches (cbs_row_id, work_package_code, score, band, manual) "
            "VALUES (?,?,?,?,0)",
            (row_id, e.get("work_package_code"), float(e.get("score", 0.0)),
             e.get("band", "unmatched")),
        )
        mid = c.execute("SELECT id FROM matches WHERE cbs_row_id = ?", (row_id,)).fetchone()[0]
        for rank, cand in enumerate(cands[:3], start=1):
            c.execute(
                "INSERT INTO match_candidates (match_id, rank, work_package_code, score) "
                "VALUES (?,?,?,?)", (mid, rank, cand.work_package_code, cand.score))
