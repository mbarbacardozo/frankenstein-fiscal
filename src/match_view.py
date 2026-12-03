"""Read models for the Semantic match page.

MODULE: match_view
PURPOSE: Turn stored matches into display rows, filters and reassignment
         options so the page holds no logic (Req 4.8, 5.5-5.8, 6.1).
AUTHOR: Frankenstein Fiscal team
VERSION: 1.0
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from src import db, demo, matching
from src.models import Band


@dataclass(frozen=True)
class MatchRow:
    project_id: str                       # string project id, e.g. "P01"
    cost_item_id: int
    code: str                             # BOQ code of the Cost_Item
    description: str
    wbs_code: Optional[str]               # assigned package, None when unassigned
    wbs_name: str
    score: float
    band: Band
    manual: bool
    candidates: tuple[tuple[str, str, float], ...] = ()   # (wbs_code, wbs_name, score)
    chapter: str = ""                     # top-level BOQ chapter, e.g. "3. Obras civiles"
    amount: float = 0.0                   # Cost_Item total in USD

    @property
    def assigned(self) -> str:
        if not self.wbs_code:
            return ""
        return f"{self.wbs_code} {self.wbs_name}".strip()

    @property
    def candidates_text(self) -> str:
        return "; ".join(f"{c} {n} ({s:.2f})" for c, n, s in self.candidates)


def match_rows(store: db.SessionStore, project_key: Optional[str] = None) -> list[MatchRow]:
    """One row per Cost_Item with a stored match, optionally for one project."""
    out: list[MatchRow] = []
    for p in db.list_projects(store):
        if project_key is not None and p.project_id != project_key:
            continue
        names = {w.wbs_code: w.wbs_name for w in db.get_work_packages(store, p.id)}
        cbs = db.get_cbs_rows(store, p.id)
        items = {r.id: r for r in cbs if r.row_type == "item"}
        chapters = {r.code.rstrip("."): f"{r.code.rstrip('.')}. {r.description}"
                    for r in cbs if r.row_type == "chapter" and "." not in r.code.rstrip(".")}
        for m in db.get_matches(store, p.id):
            item = items.get(m.cost_item_id)
            if item is None:
                continue
            out.append(MatchRow(
                project_id=p.project_id, cost_item_id=m.cost_item_id, code=item.code,
                description=item.description, wbs_code=m.work_package_code,
                wbs_name=names.get(m.work_package_code or "", ""),
                score=m.score, band=m.band, manual=m.manual,
                chapter=chapters.get(item.code.split(".")[0], item.code.split(".")[0]),
                amount=float(item.total),
                candidates=tuple((c.work_package_code, names.get(c.work_package_code, ""), c.score)
                                 for c in m.candidates)))
    return out


def filter_rows(rows: list[MatchRow], bands: Optional[list[str]] = None,
                project_key: Optional[str] = None) -> list[MatchRow]:
    """Keep rows in the chosen bands (None or empty = all) and project."""
    return [r for r in rows
            if (not bands or r.band in bands)
            and (project_key is None or r.project_id == project_key)]


@dataclass(frozen=True)
class MatchFilters:
    """Every filter of the Cost items tables. Empty values mean "no filter"."""
    project: Optional[str] = None             # None = all projects
    bands: tuple[str, ...] = ()
    chapter: Optional[str] = None             # None = all chapters
    score_min: float = 0.0
    score_max: float = 1.0
    min_amount: float = 0.0                   # USD
    manual: Optional[bool] = None             # None = either, True = only reassigned by hand, False = only automatic
    query: str = ""                           # code or description, case-insensitive
def apply_filters(rows: list[MatchRow], f: MatchFilters) -> list[MatchRow]:
    """Rows that pass every filter. The input order is kept."""
    from src import table_view
    out = []
    for r in rows:
        if f.project is not None and r.project_id != f.project:
            continue
        if f.bands and r.band not in f.bands:
            continue
        if f.chapter is not None and r.chapter != f.chapter:
            continue
        if not (f.score_min <= round(r.score, 4) <= f.score_max):
            continue
        if r.amount < f.min_amount:
            continue
        if f.manual is not None and r.manual != f.manual:
            continue
        if not table_view.matches_query((r.code, r.description), f.query):
            continue
        out.append(r)
    return out
def chapter_options(rows: list[MatchRow], project_key: Optional[str] = None) -> list[str]:
    """Distinct chapter labels of the rows in scope, in code order."""
    seen = {r.chapter for r in rows if project_key is None or r.project_id == project_key}
    return sorted(seen, key=lambda c: (int(c.split(".")[0]) if c.split(".")[0].isdigit() else 10**6, c))
def unmatched_rows(rows: list[MatchRow]) -> list[MatchRow]:
    """Unmatched list: band Unmatched and not manually assigned (Req 6.5)."""
    return [r for r in rows if r.band == "unmatched" and not r.manual]


def review_rows(rows: list[MatchRow]) -> list[MatchRow]:
    """Cost_Items in the Review or Unmatched band that no one has assigned yet."""
    return [r for r in rows if r.band in ("review", "unmatched") and not r.manual]


def reassign_options(store: db.SessionStore, cost_item_id: int) -> list[tuple[str, str]]:
    """(wbs_code, wbs_name) choices for a Cost_Item: its Top3_Candidates first,
    then the other packages of the same project. Never a package of another
    project (Req 6.1, 6.6, 6.8)."""
    project_id = db.get_cost_item_project(store, cost_item_id)
    if project_id is None:
        return []
    packages = {w.wbs_code: w.wbs_name for w in db.get_work_packages(store, project_id)}
    match = next((m for m in db.get_matches(store, project_id)
                  if m.cost_item_id == cost_item_id), None)
    ordered: list[str] = []
    for cand in (match.candidates if match else ()):
        if cand.work_package_code in packages and cand.work_package_code not in ordered:
            ordered.append(cand.work_package_code)
    ordered += [c for c in packages if c not in ordered]
    return [(c, packages[c]) for c in ordered]


@dataclass(frozen=True)
class AccuracyPanel:
    """Measured matcher accuracy of the demo cache (Req 4.12, 4.17)."""
    n: int
    target: float
    top1: float
    top3: float
    meets_target: bool
    name_only_top1: float = 0.0       # package text = name only (no scope description)
    name_only_top3: float = 0.0
    name_only_meets_target: bool = False


def accuracy_panel(store: db.SessionStore) -> Optional[AccuracyPanel]:
    """Accuracy figures for the Match page, or None outside Demo_Mode.

    Shown while a demo project is loaded, whether or not the target is met.
    """
    if not any(p.is_demo for p in db.list_projects(store)):
        return None
    acc = demo.demo_accuracy()
    if not acc:
        return None
    return AccuracyPanel(
        n=int(acc.get("n", 0)), target=float(acc["target"]),
        top1=float(acc["top1"]), top3=float(acc["top3"]),
        meets_target=bool(acc.get("meets_target", acc["top3"] >= acc["target"])),
        name_only_top1=float(acc.get("name_only_top1", 0.0)),
        name_only_top3=float(acc.get("name_only_top3", 0.0)),
        name_only_meets_target=bool(acc.get(
            "name_only_meets_target", acc.get("name_only_top3", 0.0) >= acc["target"])))


def retry_matching(store: db.SessionStore, project_key: str) -> matching.MatchOutcome:
    """Re-run matching for one project: cache for demo projects, live otherwise.
    Manual matches are kept (Req 6.4)."""
    project = next(p for p in db.list_projects(store) if p.project_id == project_key)
    return matching.run_matching(store, project.id, use_cache=project.is_demo)
def candidate_rows(row: MatchRow) -> list[dict]:
    """Top-3 candidates of one item for the candidates dialog: rank, package code, name, score and band.
    The score is the stored model score; the band follows the same limits as the main table."""
    return [{"rank": n, "code": c, "name": name, "score": s, "band": matching.band_for_score(s)}
            for n, (c, name, s) in enumerate(row.candidates, start=1)]
