"""Dataset_Generator output (task 2.4). Reads data/synthetic/ and data/photos/metadata.json only.

States are computed with the real src.evm engine, BAC_current and Threshold_Config.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
from collections import Counter
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from src import config
from src.evm import (
    CostItemInput, SnapshotInput, WorkPackageInput, classify_state, compute_project_metrics,
)
from src.io import parse_cbs_file, parse_wbs_file
from src.pv import ChangeOrderInput

ROOT = Path(__file__).resolve().parents[2]
SYN = ROOT / "data" / "synthetic"
METADATA = ROOT / "data" / "photos" / "metadata.json"
STATUS_DATE = date(2026, 11, 30)
ABBREVIATIONS = ("Sold.", "Mov.", "Inst.", "Tub.", "END", "Ing.")
STAGES = {"Engineering", "Procurement", "Civil", "Installation", "Welding_NDT", "Hydro_Test"}


def _csv(name: str) -> pd.DataFrame:
    return pd.read_csv(SYN / name, dtype=str, keep_default_na=False, encoding="utf-8")


@pytest.fixture(scope="module")
def wbs() -> pd.DataFrame:
    return _csv("wbs.csv")


@pytest.fixture(scope="module")
def cbs_rows():
    return parse_cbs_file(SYN / "cbs.csv")


@pytest.fixture(scope="module")
def truth() -> pd.DataFrame:
    return _csv("ground_truth.csv")


@pytest.fixture(scope="module")
def states() -> dict[str, str]:
    """Project_State per project at the Status_Date, from the real EVM engine."""
    wbs_records = parse_wbs_file(SYN / "wbs.csv")
    cbs = parse_cbs_file(SYN / "cbs.csv")
    truth = _csv("ground_truth.csv")
    owner = {(r.project_id, r.code): r.wbs_code for r in truth.itertuples()}
    cos = _csv("change_orders.csv")
    snaps = _csv("snapshots.csv")
    out: dict[str, str] = {}
    for pid in sorted({r.project_id for r in wbs_records}):
        packages = [
            WorkPackageInput(r.wbs_code, r.budget, r.planned_start, r.planned_finish, r.percent_complete)
            for r in wbs_records if r.project_id == pid
        ]
        items = [
            CostItemInput(r.total, owner[(pid, r.code)])
            for r in cbs if r.project_id == pid and r.row_type == "item"
        ]
        orders = [
            ChangeOrderInput(float(c.amount_usd), date.fromisoformat(c.date), c.status, c.wbs_code)
            for c in cos[cos.project_id == pid].itertuples()
        ]
        snapshots = [
            SnapshotInput(s.wbs_code, date.fromisoformat(s.snapshot_date),
                          float(s.actual_percent), float(s.actual_cost_usd))
            for s in snaps[snaps.project_id == pid].itertuples()
        ]
        m = compute_project_metrics(packages, items, None, orders, snapshots, STATUS_DATE)
        out[pid] = classify_state(m.cpi, m.spi, m.eac, m.bac)
    return out


def test_ten_projects_with_expected_ids_and_types():
    projects = _csv("projects.csv")
    assert list(projects.project_id) == [f"P{i:02d}" for i in range(1, 11)]
    assert {"pipeline", "flowline", "compressor_plant", "separation_battery"} <= set(projects.type)


def test_state_counts_with_bac_current_and_threshold_config(states):
    counts = Counter(states.values())
    assert len(states) == 10
    assert counts["alive"] >= 1, states
    assert counts["zombie"] >= 3, states
    assert counts["flatline"] >= 2, states
    assert states["P03"] == "flatline", states


def test_approved_change_orders_alter_bac_current():
    cos = _csv("change_orders.csv")
    approved = cos[cos.status == "approved"]
    assert (approved.amount_usd.astype(float) < 0).any()
    assert (approved.date.map(date.fromisoformat) > STATUS_DATE).any()
    assert (cos.status == "pending").any()


def test_currency_and_status_date_stored_with_dataset():
    data = json.loads((SYN / "dataset.json").read_text(encoding="utf-8"))
    assert data["currency"] == "USD"
    assert data["status_date"] == "2026-11-30"
    assert data["seed"] == 42
    assert config.DEFAULT_STATUS_DATE == STATUS_DATE


def test_spanish_abbreviations_present_in_cost_items(cbs_rows):
    text = " ".join(r.description for r in cbs_rows if r.row_type == "item")
    for abbr in ABBREVIATIONS:
        assert abbr in text, f"abbreviation {abbr!r} missing from Cost_Item descriptions"


def test_ground_truth_covers_every_cost_item(cbs_rows, truth, wbs):
    items = {(r.project_id, r.code) for r in cbs_rows if r.row_type == "item"}
    mapped = [(r.project_id, r.code) for r in truth.itertuples()]
    assert len(mapped) == len(set(mapped))
    assert set(mapped) == items
    packages = {(r.project_id, r.wbs_code) for r in wbs.itertuples()}
    assert {(r.project_id, r.wbs_code) for r in truth.itertuples()} <= packages


def test_every_work_package_maps_to_a_construction_stage(wbs):
    stages = _csv("stages.csv")
    assert {(r.project_id, r.wbs_code) for r in stages.itertuples()} == \
        {(r.project_id, r.wbs_code) for r in wbs.itertuples()}
    assert set(stages.stage) <= STAGES
    assert not stages.duplicated(["project_id", "wbs_code"]).any()


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_fixed_seed_gives_fixed_output(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("generate_synthetic", ROOT / "scripts" / "generate_synthetic.py")
    gen = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gen)
    files = ["projects.csv", "wbs.csv", "cbs.csv", "change_orders.csv", "snapshots.csv",
             "ground_truth.csv", "stages.csv", "dataset.json"]
    digests = []
    for run in ("a", "b"):
        out = tmp_path / run
        monkeypatch.setattr(gen, "OUT_DIR", out)
        gen.generate(42)
        digests.append({f: _sha(out / f) for f in files})
    assert digests[0] == digests[1]
    # The committed dataset is the seed-42 output.
    assert digests[0] == {f: _sha(SYN / f) for f in files}


def test_photo_linked_percent_equals_reported_progress(wbs):
    entries = json.loads(METADATA.read_text(encoding="utf-8"))
    assert {e["project_id"] for e in entries} >= {"P01", "P03", "P05", "P07"}
    for e in entries:
        row = wbs[(wbs.project_id == e["project_id"]) & (wbs.wbs_code == str(e["wbs_code"]))]
        assert len(row) == 1, e
        assert float(row.percent_complete.iloc[0]) == float(e["reported_progress"]), e


def test_generator_leaves_photo_metadata_unchanged(tmp_path, monkeypatch):
    before = _sha(METADATA)
    spec = importlib.util.spec_from_file_location("generate_synthetic", ROOT / "scripts" / "generate_synthetic.py")
    gen = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gen)
    monkeypatch.setattr(gen, "OUT_DIR", tmp_path)
    gen.generate(42)
    assert _sha(METADATA) == before
