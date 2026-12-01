"""Shared test helpers for the Streamlit pages (AppTest)."""
from pathlib import Path
from streamlit.testing.v1 import AppTest
APP = Path(__file__).resolve().parents[1] / "app"
HOME = str(APP / "pages" / "0_Dashboard.py")      # the Dashboard (Home.py is the Welcome page)
WELCOME = str(APP / "Home.py")
PROFILE = {"name": "Tester", "role": "project_manager"}
def home_app(timeout: int = 60, *, lang: str = "en", profile: bool = True) -> AppTest:
    """The Dashboard with a session profile already chosen (the profile card is tested separately)."""
    at = AppTest.from_file(HOME, default_timeout=timeout)
    at.session_state["lang"] = lang
    if profile:
        at.session_state["profile"] = dict(PROFILE)
    return at


# --- wide tables (chrome.wide_table draws an HTML table in a markdown element) --------------------------------
from html.parser import HTMLParser


class _TableParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.rows: list[list[str]] = []
        self._cell: list[str] | None = None

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.rows.append([])
        elif tag in ("td", "th"):
            self._cell = []

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self._cell is not None:
            self.rows[-1].append("".join(self._cell))
            self._cell = None

    def handle_data(self, data):
        if self._cell is not None:
            self._cell.append(data)


def wide_tables(at) -> list[list[dict]]:
    """Every wide table of the page as a list of row dicts (column name -> text), in page order."""
    tables = []
    for m in at.markdown:
        if not m.value.startswith("<div class='ff-table-scroll'>"):
            continue
        parser = _TableParser()
        parser.feed(m.value)
        header, *body = parser.rows
        tables.append([dict(zip(header, row)) for row in body])
    return tables
