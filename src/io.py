"""Schema_Validator, File_Parser and File_Printer for WBS and CBS files.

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
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Iterable, Optional

import pandas as pd

from src.models import CostItemRecord, WorkPackageRecord

WBS_COLUMNS = [
    "project_id", "wbs_code", "wbs_name", "budget",
    "planned_start", "planned_finish", "percent_complete",
]
CBS_COLUMNS = ["project_id", "description", "amount"]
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


def _to_date(v: Any) -> Optional[date]:
    if isinstance(v, pd.Timestamp):
        return v.date()
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    if isinstance(v, str):
        s = v.strip()
        try:
            return date.fromisoformat(s)
        except ValueError:
            pass
        try:
            return datetime.fromisoformat(s).date()
        except ValueError:
            return None
    return None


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
    if _is_blank(v):
        errs.append(ValidationError(row, col, "value is required (expected a date YYYY-MM-DD)"))
        return None
    d = _to_date(v)
    if d is None:
        errs.append(ValidationError(row, col, "wrong type (expected a date YYYY-MM-DD)"))
    return d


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
    for i, r in enumerate(df.to_dict("records")):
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
    return errs


def validate_cbs(df: pd.DataFrame, known_project_ids: set[str]) -> list[ValidationError]:
    """Return every schema error of a CBS table, including unknown project ids."""
    errs = _missing_columns(df, CBS_COLUMNS)
    if errs:
        return errs
    for i, r in enumerate(df.to_dict("records")):
        row = i + 2
        _check_text(row, "project_id", r["project_id"], errs)
        _check_text(row, "description", r["description"], errs)
        _check_number(row, "amount", r["amount"], 0.0, None, errs)
        pid = r["project_id"]
        if not _is_blank(pid) and _as_text(pid) not in known_project_ids:
            errs.append(ValidationError(
                row, "project_id",
                f"unknown project_id '{_as_text(pid)}' (not present in the WBS data)",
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
        )
        for r in df.to_dict("records")
    ]


def _cbs_records(df: pd.DataFrame) -> list[CostItemRecord]:
    return [
        CostItemRecord(
            project_id=_as_text(r["project_id"]),
            description=_as_text(r["description"]),
            amount=float(_to_number(r["amount"])),
        )
        for r in df.to_dict("records")
    ]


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
) -> list[CostItemRecord]:
    """Parse a CBS CSV/.xlsx file against the known (stored or uploaded) project ids."""
    df = read_table(file, filename)
    errs = validate_cbs(df, set(known_project_ids or ()))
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
    return _print_csv(WBS_COLUMNS, [
        [r.project_id, r.wbs_code, r.wbs_name, repr(float(r.budget)),
         r.planned_start.isoformat(), r.planned_finish.isoformat(),
         repr(float(r.percent_complete))]
        for r in records
    ])


def print_cbs(records: list[CostItemRecord]) -> str:
    """Write CBS records as CSV text that follows the fixed schema."""
    return _print_csv(CBS_COLUMNS, [
        [r.project_id, r.description, repr(float(r.amount))] for r in records
    ])
