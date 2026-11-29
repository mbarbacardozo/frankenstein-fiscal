"""Schema_Validator, File_Parser and File_Printer for WBS, CBS, Change_Order and Snapshot files.

Amounts (`budget`, `amount`) are USD. Row numbers in errors are spreadsheet
rows: the header is row 1, so the first data row is row 2.
Validation always runs before any record is built, so nothing invalid is
returned to callers for storage (Req 1.4).
"""
from __future__ import annotations

import csv
import io as _io
import math
import os
import re
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Iterable, Optional

import pandas as pd

from src.models import ChangeOrderRecord, CbsRow, SnapshotRecord, WorkPackageRecord

WBS_COLUMNS = [
    "project_id", "wbs_code", "wbs_name", "budget",
    "planned_start", "planned_finish", "percent_complete",
]
WBS_PRINT_COLUMNS = [
    "project_id", "wbs_code", "wbs_name", "scope_description", "budget",
    "planned_start", "planned_finish", "percent_complete",
]
# Required CBS columns; `amount` is optional and never printed.
CBS_COLUMNS = [
    "project_id", "code", "description", "unit", "quantity", "unit_price", "total",
]
TOLERANCE = 0.01  # USD
_TOL = TOLERANCE + 1e-9
_CHAPTER_RE = re.compile(r"^\d+\.$")
_SUB_RE = re.compile(r"^\d+\.\d+$")
_ITEM_RE = re.compile(r"^\d+\.\d+\.\d+$")
ACCEPTED_FORMATS = ("csv", "xlsx")

FORMAT_MESSAGE = (
    "Unsupported file format. Accepted formats are CSV (.csv) and Excel (.xlsx). "
    "Please export the file again in one of these formats."
)


@dataclass
class ValidationError:
    row: Optional[int]
    column: Optional[str]
    message: str


class FileFormatError(ValueError):
    """Raised when a file is not CSV or .xlsx, or cannot be read as one."""


class SchemaValidationError(ValueError):
    """Raised by the parse functions when validation finds any error."""

    def __init__(self, errors: list[ValidationError]):
        self.errors = errors
        super().__init__("; ".join(_format_error(e) for e in errors))


def _format_error(e: ValidationError) -> str:
    where = []
    if e.row is not None:
        where.append(f"row {e.row}")
    if e.column is not None:
        where.append(f"column '{e.column}'")
    prefix = (", ".join(where) + ": ") if where else ""
    return prefix + e.message


# ---------------------------------------------------------------- cell helpers

def _is_blank(v: Any) -> bool:
    if v is None:
        return True
    if isinstance(v, float) and math.isnan(v):
        return True
    if v is pd.NaT:
        return True
    return isinstance(v, str) and v.strip() == ""


def _to_number(v: Any) -> Optional[float]:
    """Return a finite float or None when the value is not a number."""
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        f = float(v)
    elif isinstance(v, str):
        try:
            f = float(v.strip())
        except ValueError:
            return None
    else:
        try:
            f = float(v)  # numpy scalars
        except (TypeError, ValueError):
            return None
    return f if math.isfinite(f) else None


_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
ISO_DATE_FORMAT = "YYYY-MM-DD"


def _iso_or_none(v: Any) -> Optional[date]:
    """Strict ISO reading of a cell: text must be `YYYY-MM-DD` and a real calendar
    date; native date cells (datetime, date, Timestamp) are accepted. No locale or
    day/month inference is ever applied."""
    if isinstance(v, pd.Timestamp):
        return None if v is pd.NaT else v.date()
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    if isinstance(v, str):
        s = v.strip()
        if not _ISO_DATE_RE.match(s):
            return None
        try:
            return date.fromisoformat(s)
        except ValueError:
            return None
    return None


def parse_iso_date(value: Any, row: Optional[int],
                   column: str) -> tuple[Optional[date], Optional[ValidationError]]:
    """Parse one date cell. Returns (date, None) or (None, ValidationError).

    The error names the row, the column and the expected format YYYY-MM-DD.
    """
    if _is_blank(value):
        return None, ValidationError(
            row, column, f"value is required (expected a date {ISO_DATE_FORMAT})")
    d = _iso_or_none(value)
    if d is None:
        shown = value.strip() if isinstance(value, str) else str(value)
        return None, ValidationError(
            row, column,
            f"wrong type (expected a real calendar date as {ISO_DATE_FORMAT}, "
            f"for example 2026-11-30; got '{shown}')")
    return d, None


def _to_date(v: Any) -> Optional[date]:
    """Date of an already validated cell (strict ISO, see `parse_iso_date`)."""
    return _iso_or_none(v)

def _check_text(row: int, col: str, v: Any, errs: list[ValidationError]) -> None:
    if _is_blank(v):
        errs.append(ValidationError(row, col, "value is required (expected non-empty text)"))
    elif not isinstance(v, str):
        # numeric ids/codes from Excel are accepted and converted to text later
        if isinstance(v, bool) or _to_number(v) is None:
            errs.append(ValidationError(row, col, "wrong type (expected text)"))


def _check_number(row: int, col: str, v: Any, lo: float, hi: Optional[float],
                  errs: list[ValidationError]) -> Optional[float]:
    rng = f">= {lo:g}" if hi is None else f"between {lo:g} and {hi:g}"
    if _is_blank(v):
        errs.append(ValidationError(row, col, f"value is required (expected a number {rng})"))
        return None
    f = _to_number(v)
    if f is None:
        errs.append(ValidationError(row, col, f"wrong type (expected a number {rng})"))
        return None
    if f < lo or (hi is not None and f > hi):
        errs.append(ValidationError(row, col, f"out of range (expected a number {rng}, got {f:g})"))
        return None
    return f


def _check_date(row: int, col: str, v: Any, errs: list[ValidationError]) -> Optional[date]:
    d, err = parse_iso_date(v, row, col)
    if err is not None:
        errs.append(err)
    return d

def _duplicate_code_errors(keys: list[Optional[tuple[str, str]]],
                           column: str) -> list[ValidationError]:
    """One error per (project_id, code) that occurs more than once (Req 1.29-1.31).

    `keys[i]` belongs to spreadsheet row i + 2 (None skips the row). The error is
    placed on the first repeated row and lists the project id, the code and every
    row number. The same code in two projects is not a duplicate.
    """
    rows_by_key: dict[tuple[str, str], list[int]] = {}
    for i, key in enumerate(keys):
        if key is not None:
            rows_by_key.setdefault(key, []).append(i + 2)
    errs = []
    for (pid, code), rows in rows_by_key.items():
        if len(rows) > 1:
            errs.append(ValidationError(
                rows[1], column,
                f"duplicate {column} '{code}' in project '{pid}' "
                f"(rows {', '.join(map(str, rows))})",
            ))
    return sorted(errs, key=lambda e: e.row)


def _missing_columns(df: pd.DataFrame, required: list[str]) -> list[ValidationError]:
    present = set(map(str, df.columns))
    return [
        ValidationError(None, c, f"required column '{c}' is missing (expected columns: {', '.join(required)})")
        for c in required if c not in present
    ]


# ------------------------------------------------------------------ validators

def validate_wbs(df: pd.DataFrame) -> list[ValidationError]:
    """Return every schema error of a WBS table (empty list = valid)."""
    errs = _missing_columns(df, WBS_COLUMNS)
    if errs:
        return errs
    records = df.to_dict("records")
    for i, r in enumerate(records):
        row = i + 2
        _check_text(row, "project_id", r["project_id"], errs)
        _check_text(row, "wbs_code", r["wbs_code"], errs)
        _check_text(row, "wbs_name", r["wbs_name"], errs)
        _check_number(row, "budget", r["budget"], 0.0, None, errs)
        _check_number(row, "percent_complete", r["percent_complete"], 0.0, 100.0, errs)
        start = _check_date(row, "planned_start", r["planned_start"], errs)
        finish = _check_date(row, "planned_finish", r["planned_finish"], errs)
        if start is not None and finish is not None and finish < start:
            errs.append(ValidationError(
                row, "planned_finish",
                f"planned_finish ({finish.isoformat()}) is earlier than planned_start ({start.isoformat()})",
            ))
    errs.extend(_duplicate_code_errors([
        None if _is_blank(r["project_id"]) or _is_blank(r["wbs_code"])
        else (_as_text(r["project_id"]), _as_text(r["wbs_code"]).strip())
        for r in records
    ], "wbs_code"))
    return errs


def validate_cbs(df: pd.DataFrame, known_project_ids: set[str]) -> list[ValidationError]:
    """Return every schema error of a CBS table, including unknown project ids."""
    errs = _missing_columns(df, CBS_COLUMNS)
    if errs:
        return errs
    has_amount = "amount" in set(map(str, df.columns))
    for i, r in enumerate(df.to_dict("records")):
        row = i + 2
        _check_text(row, "project_id", r["project_id"], errs)
        _check_text(row, "code", r["code"], errs)
        _check_text(row, "description", r["description"], errs)
        _check_number(row, "total", r["total"], 0.0, None, errs)
        for col in ("quantity", "unit_price"):
            if not _is_blank(r[col]):
                _check_number(row, col, r[col], 0.0, None, errs)
        if has_amount and not _is_blank(r["amount"]):
            _check_number(row, "amount", r["amount"], 0.0, None, errs)
        pid = r["project_id"]
        if not _is_blank(pid) and _as_text(pid) not in known_project_ids:
            errs.append(ValidationError(
                row, "project_id",
                f"unknown project_id '{_as_text(pid)}' (not present in the WBS data)",
            ))
    if not errs:
        errs.extend(validate_cbs_hierarchy(_cbs_rows(df)))
    return errs


def _form(code: str) -> Optional[str]:
    """Return "chapter" (N. or N.N), "item" (N.N.N) or None for a bad code."""
    if _CHAPTER_RE.match(code) or _SUB_RE.match(code):
        return "chapter"
    if _ITEM_RE.match(code):
        return "item"
    return None


def _parent_of(code: str) -> Optional[str]:
    if _ITEM_RE.match(code):
        return code.rsplit(".", 1)[0]
    if _SUB_RE.match(code):
        return code.split(".", 1)[0] + "."
    return None


def _fmt(v: float) -> str:
    return f"{v:.2f}"


def validate_cbs_hierarchy(rows: list[CbsRow]) -> list[ValidationError]:
    """Check the BOQ hierarchy of parsed rows (Req 1.14-1.18); collects every error.

    Rows are in file order, so the spreadsheet row of rows[i] is i + 2.
    """
    errs: list[ValidationError] = []
    codes: set[tuple[str, str]] = {(r.project_id, r.code) for r in rows}
    kinds: list[Optional[str]] = []

    # 1. code form and uniqueness, 2. parent existence
    for i, r in enumerate(rows):
        row = i + 2
        kind = _form(r.code)
        kinds.append(kind)
        if kind is None:
            errs.append(ValidationError(
                row, "code",
                f"invalid code '{r.code}' (expected N. for a chapter, N.N for a sub-chapter or N.N.N for a line item)",
            ))
        if r.parent_code is not None and (r.project_id, r.parent_code) not in codes:
            errs.append(ValidationError(
                row, "code",
                f"parent code '{r.parent_code}' of '{r.code}' does not exist in project '{r.project_id}'",
            ))
        elif r.parent_code is None and kind is not None and _parent_of(r.code) is not None:
            errs.append(ValidationError(
                row, "code", f"code '{r.code}' needs a parent row but none is given"))
    # uniqueness per project: every duplicated code with all its row numbers
    errs.extend(_duplicate_code_errors([(r.project_id, r.code) for r in rows], "code"))

    # 3. row fields, 4. item totals
    for i, r in enumerate(rows):
        row = i + 2
        kind = kinds[i] or r.row_type
        if kind == "chapter":
            for col, v in (("unit", r.unit), ("quantity", r.quantity), ("unit_price", r.unit_price)):
                if v is not None and not _is_blank(v):
                    errs.append(ValidationError(
                        row, col, f"a chapter row must have an empty {col} (code '{r.code}')"))
        else:
            if _is_blank(r.unit):
                errs.append(ValidationError(row, "unit", "value is required for a cost item (expected non-empty text)"))
            if r.quantity is None or not r.quantity > 0:
                errs.append(ValidationError(row, "quantity", "a cost item needs a quantity greater than 0"))
            if r.unit_price is None:
                errs.append(ValidationError(row, "unit_price", "value is required for a cost item (expected a number >= 0)"))
            if r.quantity is not None and r.unit_price is not None:
                expected = r.quantity * r.unit_price
                if abs(r.total - expected) > _TOL:
                    errs.append(ValidationError(
                        row, "total",
                        f"total {_fmt(r.total)} differs from quantity x unit_price (expected {_fmt(expected)})",
                    ))

    # 5. chapter totals against direct children
    sums: dict[tuple[str, str], float] = {}
    for r in rows:
        if r.parent_code is not None:
            k = (r.project_id, r.parent_code)
            sums[k] = sums.get(k, 0.0) + r.total
    for i, r in enumerate(rows):
        if (kinds[i] or r.row_type) == "chapter":
            expected = sums.get((r.project_id, r.code), 0.0)
            if abs(r.total - expected) > _TOL:
                errs.append(ValidationError(
                    row=i + 2, column="total",
                    message=f"chapter total {_fmt(r.total)} differs from the sum of its direct children (expected {_fmt(expected)})",
                ))

    # 6. optional amount
    for i, r in enumerate(rows):
        if r.amount is not None and abs(r.amount - r.total) > _TOL:
            errs.append(ValidationError(
                i + 2, "amount",
                f"amount {_fmt(r.amount)} differs from total {_fmt(r.total)}",
            ))
    return errs


def _as_text(v: Any) -> str:
    if isinstance(v, str):
        return v
    f = _to_number(v)
    if f is not None and f == int(f):
        return str(int(f))
    return str(v)


# --------------------------------------------------------------------- reading

def _file_name(file: Any, filename: Optional[str]) -> str:
    if filename:
        return filename
    if isinstance(file, (str, os.PathLike)):
        return os.fspath(file)
    return str(getattr(file, "name", "") or "")


def read_table(file: Any, filename: Optional[str] = None) -> pd.DataFrame:
    """Read a CSV or .xlsx file (path or file-like) into a raw DataFrame.

    Raises FileFormatError with a message naming the accepted formats.
    """
    name = _file_name(file, filename)
    ext = os.path.splitext(name)[1].lower().lstrip(".")
    if ext not in ACCEPTED_FORMATS:
        raise FileFormatError(FORMAT_MESSAGE)
    try:
        if ext == "csv":
            if isinstance(file, (str, os.PathLike)):
                return pd.read_csv(file, dtype=str, keep_default_na=False, encoding="utf-8-sig")
            data = file.read() if hasattr(file, "read") else file
            if isinstance(data, bytes):
                data = data.decode("utf-8-sig")
            return pd.read_csv(_io.StringIO(data), dtype=str, keep_default_na=False)
        if hasattr(file, "seek"):
            file.seek(0)
        return pd.read_excel(file, engine="openpyxl", dtype=object)
    except Exception as exc:  # unreadable or corrupt content
        raise FileFormatError(
            f"The file could not be read as {ext.upper()}. {FORMAT_MESSAGE}"
        ) from exc


# --------------------------------------------------------------------- parsers

def _wbs_records(df: pd.DataFrame) -> list[WorkPackageRecord]:
    return [
        WorkPackageRecord(
            project_id=_as_text(r["project_id"]),
            wbs_code=_as_text(r["wbs_code"]),
            wbs_name=_as_text(r["wbs_name"]),
            budget=float(_to_number(r["budget"])),
            planned_start=_to_date(r["planned_start"]),
            planned_finish=_to_date(r["planned_finish"]),
            percent_complete=float(_to_number(r["percent_complete"])),
            scope_description="" if _is_blank(r.get("scope_description")) else _as_text(r["scope_description"]),
        )
        for r in df.to_dict("records")
    ]


def _opt_number(v: Any) -> Optional[float]:
    return None if _is_blank(v) else _to_number(v)


def _cbs_rows(df: pd.DataFrame) -> list[CbsRow]:
    """Build rows from a table whose cells passed the type and range checks."""
    has_amount = "amount" in set(map(str, df.columns))
    out: list[CbsRow] = []
    for r in df.to_dict("records"):
        code = _as_text(r["code"]).strip()
        total = float(_to_number(r["total"]))
        amount = _opt_number(r["amount"]) if has_amount else None
        out.append(CbsRow(
            project_id=_as_text(r["project_id"]),
            code=code,
            parent_code=_parent_of(code),
            row_type="chapter" if _form(code) == "chapter" else "item",
            description=_as_text(r["description"]),
            unit=None if _is_blank(r["unit"]) else _as_text(r["unit"]),
            quantity=_opt_number(r["quantity"]),
            unit_price=_opt_number(r["unit_price"]),
            total=total,
            amount=amount,
        ))
    return out


def _cbs_records(df: pd.DataFrame) -> list[CbsRow]:
    rows = _cbs_rows(df)
    for r in rows:
        r.amount = r.total  # stored amount always equals total (Req 1.18)
    return rows


def parse_wbs_file(file: Any, filename: Optional[str] = None) -> list[WorkPackageRecord]:
    """Parse a WBS CSV/.xlsx file. Raises FileFormatError or SchemaValidationError."""
    df = read_table(file, filename)
    errs = validate_wbs(df)
    if errs:
        raise SchemaValidationError(errs)
    return _wbs_records(df)


def parse_cbs_file(
    file: Any,
    known_project_ids: Optional[Iterable[str]] = None,
    filename: Optional[str] = None,
) -> list[CbsRow]:
    """Parse a CBS CSV/.xlsx file into Chapter_Rows and Cost_Items.

    Unknown project ids are checked against `known_project_ids`; when it is None,
    the project ids of the file itself are accepted.
    """
    df = read_table(file, filename)
    if known_project_ids is None:
        known = {_as_text(p) for p in df["project_id"]} if "project_id" in df.columns else set()
    else:
        known = set(known_project_ids)
    errs = validate_cbs(df, known)
    if errs:
        raise SchemaValidationError(errs)
    return _cbs_records(df)


# --------------------------------------------------------------------- printers

def _print_csv(header: list[str], rows: list[list[Any]]) -> str:
    buf = _io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(header)
    w.writerows(rows)
    return buf.getvalue()


def print_wbs(records: list[WorkPackageRecord]) -> str:
    """Write WBS records as CSV text that follows the fixed schema."""
    return _print_csv(WBS_PRINT_COLUMNS, [
        [r.project_id, r.wbs_code, r.wbs_name, r.scope_description or "", repr(float(r.budget)),
         r.planned_start.isoformat(), r.planned_finish.isoformat(),
         repr(float(r.percent_complete))]
        for r in records
    ])


def _parent_first(rows: list[CbsRow]) -> list[CbsRow]:
    """Order rows so each Chapter_Row precedes its children; otherwise keep input order."""
    by_key = {(r.project_id, r.code): r for r in rows}
    out: list[CbsRow] = []
    done: set[tuple[str, str]] = set()

    def emit(r: CbsRow) -> None:
        key = (r.project_id, r.code)
        if key in done:
            return
        done.add(key)
        parent = by_key.get((r.project_id, r.parent_code)) if r.parent_code else None
        if parent is not None:
            emit(parent)
        out.append(r)

    for r in rows:
        emit(r)
    return out


def _num_or_empty(v: Optional[float]) -> str:
    return "" if v is None else repr(float(v))


def print_cbs(rows: list[CbsRow]) -> str:
    """Write CBS rows as CSV text in the fixed column order, parents before children."""
    return _print_csv(CBS_COLUMNS, [
        [r.project_id, r.code, r.description, r.unit or "",
         _num_or_empty(r.quantity), _num_or_empty(r.unit_price), repr(float(r.total))]
        for r in _parent_first(rows)
    ])


# ------------------------------------------- Change_Order and Snapshot files

CHANGE_ORDER_COLUMNS = [
    "project_id", "wbs_code", "co_id", "description", "amount_usd", "status", "date",
]
SNAPSHOT_COLUMNS = [
    "project_id", "wbs_code", "snapshot_date", "actual_percent", "actual_cost_usd",
]
CO_STATUSES = ("approved", "pending")

# project_id -> wbs_code -> package
PackagesByProject = dict[str, dict[str, WorkPackageRecord]]


def _check_project_and_code(row: int, r: dict, packages_by_project: PackagesByProject,
                            errs: list[ValidationError]) -> bool:
    """Check project_id and wbs_code against the known WBS; True when both are known."""
    n0 = len(errs)
    _check_text(row, "project_id", r["project_id"], errs)
    _check_text(row, "wbs_code", r["wbs_code"], errs)
    if len(errs) > n0:
        return False
    pid, code = _as_text(r["project_id"]), _as_text(r["wbs_code"])
    pkgs = packages_by_project.get(pid)
    if pkgs is None:
        errs.append(ValidationError(row, "project_id", f"unknown project_id '{pid}' (not present in the WBS data)"))
        return False
    if code not in pkgs:
        errs.append(ValidationError(row, "wbs_code", f"unknown wbs_code '{code}' in project '{pid}'"))
        return False
    return True


def validate_change_orders(
    df: pd.DataFrame, packages_by_project: PackagesByProject
) -> list[ValidationError]:
    """Return every schema error of a Change_Order table (empty list = valid).

    A negative `amount_usd` is valid (deductive order, Req 25.12).
    """
    errs = _missing_columns(df, CHANGE_ORDER_COLUMNS)
    if errs:
        return errs
    seen: set[tuple[str, str]] = set()
    approved: dict[tuple[str, str], float] = {}
    for i, r in enumerate(df.to_dict("records")):
        row = i + 2
        known = _check_project_and_code(row, r, packages_by_project, errs)
        _check_text(row, "co_id", r["co_id"], errs)
        status = r["status"]
        status_ok = isinstance(status, str) and status.strip() in CO_STATUSES
        if not status_ok:
            errs.append(ValidationError(row, "status", "invalid value (expected 'approved' or 'pending')"))
        amount = None
        if _is_blank(r["amount_usd"]):
            errs.append(ValidationError(row, "amount_usd", "value is required (expected a number, negative allowed)"))
        else:
            amount = _to_number(r["amount_usd"])
            if amount is None:
                errs.append(ValidationError(row, "amount_usd", "wrong type (expected a number, negative allowed)"))
        _check_date(row, "date", r["date"], errs)
        if not _is_blank(r["project_id"]) and not _is_blank(r["co_id"]):
            key = (_as_text(r["project_id"]), _as_text(r["co_id"]).strip())
            if key in seen:
                errs.append(ValidationError(
                    row, "co_id", f"duplicate co_id '{key[1]}' in project '{key[0]}'"))
            seen.add(key)
        if known and status_ok and status.strip() == "approved" and amount is not None:
            k = (_as_text(r["project_id"]), _as_text(r["wbs_code"]))
            approved[k] = approved.get(k, 0.0) + amount
    for (pid, code), total in approved.items():
        pkg = packages_by_project[pid][code]
        if pkg.budget + total < 0:
            errs.append(ValidationError(
                None, "wbs_code",
                f"wbs_code '{code}' in project '{pid}': original budget {_fmt(pkg.budget)} plus "
                f"approved Change_Orders {_fmt(total)} is below 0",
            ))
    return errs


def validate_snapshots(
    df: pd.DataFrame, packages_by_project: PackagesByProject
) -> list[ValidationError]:
    """Return every schema error of a Snapshot table (empty list = valid)."""
    errs = _missing_columns(df, SNAPSHOT_COLUMNS)
    if errs:
        return errs
    seen: set[tuple[str, str, date]] = set()
    # (project, code) -> (latest date, percent, row)
    latest: dict[tuple[str, str], tuple[date, float, int]] = {}
    for i, r in enumerate(df.to_dict("records")):
        row = i + 2
        known = _check_project_and_code(row, r, packages_by_project, errs)
        pct = _check_number(row, "actual_percent", r["actual_percent"], 0.0, 100.0, errs)
        _check_number(row, "actual_cost_usd", r["actual_cost_usd"], 0.0, None, errs)
        d = _check_date(row, "snapshot_date", r["snapshot_date"], errs)
        if not known or d is None:
            continue
        pid, code = _as_text(r["project_id"]), _as_text(r["wbs_code"])
        key = (pid, code, d)
        if key in seen:
            errs.append(ValidationError(
                row, "snapshot_date",
                f"duplicate snapshot for wbs_code '{code}' on {d.isoformat()} in project '{pid}'"))
        seen.add(key)
        if pct is not None:
            cur = latest.get((pid, code))
            if cur is None or d > cur[0]:
                latest[(pid, code)] = (d, pct, row)
    for (pid, code), (d, pct, row) in latest.items():
        expected = packages_by_project[pid][code].percent_complete
        if abs(pct - expected) > 1e-9:
            errs.append(ValidationError(
                row, "actual_percent",
                f"wbs_code '{code}': latest snapshot actual_percent {pct:g} on {d.isoformat()} "
                f"differs from the package percent_complete {expected:g}",
            ))
    return errs


def _change_order_records(df: pd.DataFrame) -> list[ChangeOrderRecord]:
    return [
        ChangeOrderRecord(
            project_id=_as_text(r["project_id"]),
            co_id=_as_text(r["co_id"]).strip(),
            wbs_code=_as_text(r["wbs_code"]),
            description="" if _is_blank(r["description"]) else _as_text(r["description"]),
            amount_usd=float(_to_number(r["amount_usd"])),
            status=r["status"].strip(),
            date=_to_date(r["date"]),
        )
        for r in df.to_dict("records")
    ]


def _snapshot_records(df: pd.DataFrame) -> list[SnapshotRecord]:
    return [
        SnapshotRecord(
            project_id=_as_text(r["project_id"]),
            wbs_code=_as_text(r["wbs_code"]),
            snapshot_date=_to_date(r["snapshot_date"]),
            actual_percent=float(_to_number(r["actual_percent"])),
            actual_cost_usd=float(_to_number(r["actual_cost_usd"])),
        )
        for r in df.to_dict("records")
    ]


def parse_change_order_file(
    file: Any,
    packages_by_project: PackagesByProject,
    filename: Optional[str] = None,
) -> list[ChangeOrderRecord]:
    """Parse a Change_Order CSV/.xlsx file. Raises FileFormatError or SchemaValidationError."""
    df = read_table(file, filename)
    errs = validate_change_orders(df, packages_by_project)
    if errs:
        raise SchemaValidationError(errs)
    return _change_order_records(df)


def parse_snapshot_file(
    file: Any,
    packages_by_project: PackagesByProject,
    filename: Optional[str] = None,
) -> list[SnapshotRecord]:
    """Parse a Snapshot CSV/.xlsx file. Raises FileFormatError or SchemaValidationError."""
    df = read_table(file, filename)
    errs = validate_snapshots(df, packages_by_project)
    if errs:
        raise SchemaValidationError(errs)
    return _snapshot_records(df)


def print_change_orders(records: list[ChangeOrderRecord]) -> str:
    """Write Change_Orders as CSV text in the fixed column order."""
    return _print_csv(CHANGE_ORDER_COLUMNS, [
        [r.project_id, r.wbs_code, r.co_id, r.description, repr(float(r.amount_usd)),
         r.status, r.date.isoformat()]
        for r in records
    ])


def print_snapshots(records: list[SnapshotRecord]) -> str:
    """Write Weekly_Snapshots as CSV text in the fixed column order."""
    return _print_csv(SNAPSHOT_COLUMNS, [
        [r.project_id, r.wbs_code, r.snapshot_date.isoformat(),
         repr(float(r.actual_percent)), repr(float(r.actual_cost_usd))]
        for r in records
    ])


@dataclass(frozen=True)
class BudgetTotalWarning:
    """CBS and WBS budgets of one project differ by more than the tolerance (USD)."""
    project_id: str
    cbs_total: float
    wbs_total: float
    difference: float  # cbs_total - wbs_total

    def __str__(self) -> str:
        return (f"Project {self.project_id}: CBS total {self.cbs_total:.2f} USD, "
                f"WBS total {self.wbs_total:.2f} USD, "
                f"difference (CBS minus WBS) {self.difference:+.2f} USD")


def check_budget_totals(
    cbs_rows: Iterable[CbsRow],
    packages: Iterable[WorkPackageRecord],
    tolerance: float = TOLERANCE,
) -> list[BudgetTotalWarning]:
    """Warn per project whose CBS_Total and WBS_Total differ by more than `tolerance`.

    CBS_Total sums Cost_Item totals only; Chapter_Rows are excluded so nothing is
    counted twice. Pure and never raises: it returns warnings and never blocks a write.
    """
    cbs_totals: dict[str, float] = {}
    for r in cbs_rows:
        if r.row_type == "item":
            cbs_totals[r.project_id] = cbs_totals.get(r.project_id, 0.0) + float(r.total)
    wbs_totals: dict[str, float] = {}
    for p in packages:
        wbs_totals[p.project_id] = wbs_totals.get(p.project_id, 0.0) + float(p.budget)

    warnings: list[BudgetTotalWarning] = []
    for pid in sorted(set(cbs_totals) | set(wbs_totals)):
        cbs_total = cbs_totals.get(pid, 0.0)
        wbs_total = wbs_totals.get(pid, 0.0)
        diff = round(cbs_total - wbs_total, 6)
        if abs(diff) > tolerance + 1e-9:
            warnings.append(BudgetTotalWarning(pid, cbs_total, wbs_total, diff))
    return warnings
