"""Smoke tests for the upload page with Streamlit's AppTest (no browser)."""
import sys
from pathlib import Path

from streamlit.testing.v1 import AppTest

PAGE = str(Path(__file__).resolve().parents[2] / "app" / "pages" / "1_Carga_de_proyecto.py")


def test_upload_page_renders_with_usd_note_and_demo_button():
    at = AppTest.from_file(PAGE, default_timeout=30).run()
    assert not at.exception
    assert any("All amounts in USD" in i.value for i in at.info)
    assert [b.label for b in at.button if b.key == "load_demo"] == ["Load demo portfolio"]


def test_load_demo_button_loads_ten_projects_without_the_model():
    sys.modules.pop("sentence_transformers", None)
    at = AppTest.from_file(PAGE, default_timeout=60).run()
    next(b for b in at.button if b.key == "load_demo").click().run()
    assert not at.exception
    assert any("10 synthetic projects" in s.value for s in at.success)
    assert "sentence_transformers" not in sys.modules


def test_page_offers_all_four_uploaders_and_schemas():
    at = AppTest.from_file(PAGE, default_timeout=30).run()
    assert not at.exception
    keys = {e.proto.id.split("-")[-1] for e in at.get("file_uploader")}
    assert len(at.get("file_uploader")) == 4
    text = " ".join(m.value for m in at.markdown)
    for needle in ("unit_price", "scope_description", "amount_usd", "snapshot_date", "negative"):
        assert needle in text
    assert keys  # ids resolved


def test_store_with_no_files_shows_friendly_info():
    at = AppTest.from_file(PAGE, default_timeout=30).run()
    next(b for b in at.button if b.key == "store_files").click().run()
    assert not at.exception
    assert any("Nothing to store" in i.value for i in at.info)
