"""Task 23.11: the board_explanations section of the Output_Cache (Requirements 58.1, 58.6, 58.7, 58.8).
The generator is tested with a fake provider: no network, no credentials."""
import importlib.util
import json
from pathlib import Path

import pytest

from src import board_data, db, demo, deviation_board as dvb, llm

ROOT = Path(__file__).resolve().parents[2]
SHIPPED = ROOT / "data" / "synthetic" / "cache" / "board_explanations.json"


def _script():
    spec = importlib.util.spec_from_file_location(
        "generate_output_cache_board_under_test", ROOT / "scripts" / "generate_output_cache.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


gen = _script()
TEXT = {"en": "A short neutral explanation.", "es": "Una breve explicación neutral."}


class Fake:
    """Provider stand-in: counts the calls and can fail after N."""
    def __init__(self, quota_after=None, error=None):
        self.calls = 0
        self.quota_after = quota_after
        self.error = error

    def __call__(self, prompt, language):
        self.calls += 1
        if self.quota_after is not None and self.calls > self.quota_after:
            raise llm.LLMQuotaError("quota")
        if self.error is not None:
            raise self.error
        return dvb.LlmText(TEXT[language], "fakeprov", "fake-model")


@pytest.fixture(scope="module")
def rows():
    store = db.get_store("board-cache-rows")[0]
    assert demo.load_demo_portfolio(store).ok
    _, ctx = gen._board_context(store)
    yield ctx
    db.close_store("board-cache-rows")


def run(tmp_path, fake, **kw):
    return gen.generate_board_explanations(cache_dir=tmp_path, generate=fake, pause=0, out=lambda s: None, **kw)


def test_the_section_is_registered():
    assert gen.SECTION_FILES["board_explanations"] == "board_explanations.json"
    assert "board_explanations" in gen.SECTIONS and "board_explanations" in gen.PENDING
    assert "board_explanations" in db._CACHE_FILES


def test_it_writes_one_valid_entry_per_ticket_and_language(tmp_path, rows):
    fake = Fake()
    path = run(tmp_path, fake, languages=("en",))
    data = json.loads(path.read_text(encoding="utf-8"))
    assert fake.calls == len(rows) == 56
    assert db.entries_missing_provenance(data) == []
    for ticket, ev, action in rows:
        entry = data[dvb.cache_key(ticket)]["en"]
        assert entry["action"] == action and entry["fingerprint"] == dvb.fingerprint(ticket, ev, action)
        assert (entry["provider"], entry["model_id"], entry["text"]) == ("fakeprov", "fake-model", TEXT["en"])
        assert dvb.cached_text(data, ticket, ev, action, "en") is not None


def test_it_is_resumable_and_skips_valid_entries(tmp_path):
    run(tmp_path, Fake(), languages=("en",))
    again = Fake()
    run(tmp_path, again, languages=("en",))
    assert again.calls == 0
    assert gen.pending_board_explanations(("en",), cache_dir=tmp_path) == []


def test_a_stale_entry_is_regenerated_and_only_that_one(tmp_path):
    path = run(tmp_path, Fake(), languages=("en",))
    data = json.loads(path.read_text(encoding="utf-8"))
    data["P03/3.2"]["en"]["fingerprint"] = "stale"
    path.write_text(json.dumps(data), encoding="utf-8")
    assert gen.pending_board_explanations(("en",), cache_dir=tmp_path) == ["P03/3.2/en"]
    fake = Fake()
    run(tmp_path, fake, languages=("en",))
    assert fake.calls == 1
    assert json.loads(path.read_text(encoding="utf-8"))["P03/3.2"]["en"]["fingerprint"] != "stale"


def test_force_regenerates_everything(tmp_path):
    run(tmp_path, Fake(), languages=("en",))
    fake = Fake()
    run(tmp_path, fake, languages=("en",), force=True)
    assert fake.calls == 56


def test_a_quota_error_stops_cleanly_and_keeps_the_progress(tmp_path):
    with pytest.raises(gen.QuotaReached) as err:
        run(tmp_path, Fake(quota_after=3), languages=("en",))
    assert "remain" in str(err.value)
    data = json.loads((tmp_path / "board_explanations.json").read_text(encoding="utf-8"))
    assert sum(len(v) for v in data.values()) == 3
    fake = Fake()
    run(tmp_path, fake, languages=("en",))                                  # the next run only does the rest
    assert fake.calls == 53


def test_a_text_with_a_number_that_is_not_in_the_evidence_is_never_cached(tmp_path):
    class Wrong(Fake):
        def __call__(self, prompt, language):
            super().__call__(prompt, language)
            return dvb.LlmText("The forecast is USD 987,654,321.", "fakeprov", "fake-model")
    with pytest.raises(gen.CacheError):
        run(tmp_path, Wrong(), languages=("en",), attempts=1)
    data = json.loads((tmp_path / "board_explanations.json").read_text(encoding="utf-8"))
    assert data == {}


def test_a_provider_error_is_not_cached_and_credentials_errors_stop(tmp_path):
    with pytest.raises(gen.CacheError):
        run(tmp_path, Fake(error=llm.LLMCallError("down")), languages=("en",), attempts=1)
    with pytest.raises(gen.CacheError):
        run(tmp_path, Fake(error=llm.LLMAuthError("auth")), languages=("en",))


def test_status_makes_no_call(capsys):
    assert gen.main(["--section", "board_explanations", "--status"]) == 0
    assert "board explanations missing" in capsys.readouterr().out


# --- the shipped cache (Req 58.7) ---------------------------------------------------------------------------------------
def test_the_shipped_cache_has_a_valid_entry_for_every_demo_ticket_in_both_languages(rows):
    data = json.loads(SHIPPED.read_text(encoding="utf-8"))
    assert db.entries_missing_provenance(data) == []
    missing = [f"{dvb.cache_key(t)}/{lang}" for t, ev, action in rows for lang in ("en", "es")
               if dvb.cached_text(data, t, ev, action, lang) is None]
    assert missing == []


def test_the_shipped_cache_is_what_the_app_reads(rows):
    cache = board_data.explanation_cache()
    assert cache is not None and "P03/3.2" in cache
    ticket, ev, action = next(r for r in rows if (r[0].project_id, r[0].code) == ("P03", "3.2"))
    hit = dvb.cached_text(cache, ticket, ev, action, "en")
    assert hit.text and hit.provider and hit.model_id
    assert action == "verify_progress"
