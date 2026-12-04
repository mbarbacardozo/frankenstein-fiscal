"""Shared page shell: language toggle, icon sidebar, ghost tip, friendly errors.
MODULE: chrome
PURPOSE: Everything every page repeats, in one place (Req 15, 28, 31): page
         config and theme, the sidebar menu drawn from the i18n_Dictionary
         (English by default, Spanish through the EN/ES toggle), the
         Fiscal_Fantasma tip, empty states, the demo label and the page-level
         friendly error wrapper. Business logic stays in `src/`.
AUTHOR: Frankenstein Fiscal team
VERSION: 1.0
"""
from __future__ import annotations
import logging
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, NamedTuple, Optional
import streamlit as st
from streamlit.errors import StreamlitAPIException
from app import chat_ui, theme
from app.mascot import mascot_svg, render_floating
from src import config, db, glossary, profile as profile_rules, table_view, ux
from src.i18n import DEFAULT_LANG, LANGS, PAGE_KEYS, normalize_lang, t
log = logging.getLogger(__name__)
APP_DIR = Path(__file__).resolve().parent
LANG_KEY = "lang"
PAGE_KEY_STATE = "_page_key"
PROFILE_KEY = "profile"
class NavItem(NamedTuple):
    page_key: str
    path: str          # relative to the entry point `app/Home.py` (the Welcome page)
    icon: str          # Streamlit Material icon
NAV_ITEMS: tuple[NavItem, ...] = (
    NavItem("welcome", "Home.py", ":material/home:"),
    NavItem("judges", "pages/11_For_Judges.py", ":material/gavel:"),
    NavItem("dashboard", "pages/0_Dashboard.py", ":material/dashboard:"),
    NavItem("project_upload", "pages/1_Project_Upload.py", ":material/upload_file:"),
    NavItem("semantic_match", "pages/2_Semantic_Match.py", ":material/hub:"),
    NavItem("evm_control", "pages/3_EVM_Control.py", ":material/monitoring:"),
    NavItem("visual_inspection", "pages/4_Visual_Inspection.py", ":material/photo_camera:"),
    NavItem("progress_report", "pages/5_Progress_Report.py", ":material/edit_note:"),
    NavItem("site_report", "pages/6_Site_Report.py", ":material/description:"),
    NavItem("evm_guide", "pages/7_EVM_Guide.py", ":material/menu_book:"),
    NavItem("stitches", "pages/8_The_Stitches.py", ":material/account_tree:"),
    NavItem("deviation_board", "pages/9_Deviation_Board.py", ":material/view_kanban:"),
    NavItem("user_guide", "pages/10_User_Guide.py", ":material/help:"),
)
assert tuple(i.page_key for i in NAV_ITEMS) == PAGE_KEYS
PAGE_PATHS: dict[str, str] = {i.page_key: i.path for i in NAV_ITEMS}
def page_exists(item: NavItem) -> bool:
    return (APP_DIR / item.path).is_file()
def visible_nav_items() -> list[NavItem]:
    """Menu items whose page file exists, so no item leads to an unbuilt page (Req 28.4)."""
    return [i for i in NAV_ITEMS if page_exists(i)]
def get_lang() -> str:
    """The language of this session: English unless the user picked Spanish (Req 28.1)."""
    lang = normalize_lang(st.session_state.get(LANG_KEY, DEFAULT_LANG))
    st.session_state[LANG_KEY] = lang
    return lang
def _sync_lang() -> None:
    st.session_state[LANG_KEY] = normalize_lang(st.session_state.get("lang_choice"))
def sidebar(lang: str) -> None:
    """Brand, icon menu and the EN/ES toggle."""
    with st.sidebar:
        st.markdown(f"### 🧟 {t('app.name', lang)}")
        for item in visible_nav_items():
            label = t(f"nav.{item.page_key}", lang)
            try:
                st.page_link(item.path, label=label, icon=item.icon)
            except Exception:  # page not resolvable from this entry point (e.g. a page run alone)
                st.markdown(f"{item.icon} {label}")
        st.radio(t("lang.label", lang), LANGS, index=LANGS.index(lang), key="lang_choice",
                 horizontal=True, format_func=str.upper, on_change=_sync_lang)
        help_panel(lang)
def help_panel(lang: str) -> None:
    """"Ask Fiscal Fantasma": sidebar expander with the EVM glossary (Req 33.3, 33.4)."""
    with st.expander(f"❓ {t('help.panel_title', lang)}"):
        st.markdown(f"<div class='ff-ghostrow'>{mascot_svg(48, t('app.name', lang))}"
                    f"<span>{_escape(t('help.panel_intro', lang))}</span></div>",
                    unsafe_allow_html=True)
        entries = dict(glossary.glossary_entries(lang))     # expanders cannot nest: pick a term instead
        term = st.selectbox(t("help.panel_term", lang), list(entries), key="help_term")
        st.write(entries[term])
        chat_ui.chat_button("chat_open_sidebar", lang)
        from src import guide
        target = guide.guide_term_for(glossary.GLOSSARY_TERMS[list(entries).index(term)])
        if target and st.button(t("guide.read_more", lang), key="help_read_more", width="stretch"):
            st.session_state[guide.FOCUS_KEY] = target
            st.switch_page(PAGE_PATHS["evm_guide"])
# --- Session profile (Req 29): only in the Session state, never stored ------------------------------
def current_profile() -> profile_rules.Profile:
    """The session profile, or Guest when none was chosen. Never blocks a page (Req 29.8)."""
    return profile_rules.from_state(st.session_state.get(PROFILE_KEY)) or profile_rules.GUEST
def has_profile() -> bool:
    return profile_rules.from_state(st.session_state.get(PROFILE_KEY)) is not None
def _set_profile(profile: profile_rules.Profile) -> None:
    st.session_state[PROFILE_KEY] = profile_rules.to_state(profile)
def _clear_profile() -> None:
    st.session_state.pop(PROFILE_KEY, None)
def role_label(role: Optional[str], lang: str) -> str:
    return t(f"role.{role}", lang) if role in profile_rules.ROLES else ""
def header(lang: str, page_key: str) -> None:
    """Avatar with initials, "Welcome back, <name>" and the role. Shown when a profile exists (Req 29.5)."""
    if not has_profile():
        return
    who = current_profile()
    role = role_label(who.role, lang)
    left, right = st.columns([6, 1.4], vertical_alignment="center")
    left.markdown(
        "<div class='ff-header'>"
        f"<span class='ff-avatar'>{_escape(profile_rules.initials(who.name))}</span>"
        f"<div><div class='ff-welcome'>{_escape(t('profile.welcome', lang, name=who.name))}</div>"
        + (f"<div class='ff-role'>{_escape(role)}</div>" if role else "")
        + "</div></div>", unsafe_allow_html=True)
    if right.button(t("profile.change", lang), key="change_profile", width="stretch"):
        _clear_profile()
        if page_key != "dashboard":
            try:
                st.switch_page(PAGE_PATHS["dashboard"])
            except StreamlitAPIException:     # not resolvable from this entry point
                pass
        st.rerun()
def profile_gate(lang: str) -> None:
    """Dashboard only: an optional card to set a display name and role, or skip as Guest (Req 29.1-29.3).
    It never blocks the page: the portfolio below is always drawn, so nothing sits between a visitor and the data."""
    if has_profile():
        return
    with st.expander(f"👻 {t('profile.title', lang)}", expanded=False):
        st.caption(t("profile.help", lang))
        with st.form("profile_form", border=False):
            name = st.text_input(t("profile.name", lang), key="profile_name")
            role = st.selectbox(t("profile.role", lang), profile_rules.ROLES, index=None,
                                placeholder=t("profile.role_placeholder", lang),
                                format_func=lambda r: t(f"role.{r}", lang), key="profile_role")
            c1, c2 = st.columns(2)
            go = c1.form_submit_button(t("profile.continue", lang), type="primary",
                                       width="stretch")
            skip = c2.form_submit_button(t("profile.skip", lang), width="stretch")
        if skip:
            _set_profile(profile_rules.GUEST)
            st.rerun()
        if go:
            chosen, fields = profile_rules.validate_profile(name, role)
            if chosen is not None:
                _set_profile(chosen)
                st.rerun()
            if profile_rules.FIELD_NAME in fields:
                st.error(t("profile.err_name", lang))
            if profile_rules.FIELD_ROLE in fields:
                st.error(t("profile.err_role", lang))
# --- Portfolio board (Req 10) ---------------------------------------------------------------------------
def project_card(row, lang: str, detail_page: str) -> None:
    """One Project_Card: name, type, EV / BAC bar, CPI, SPI, EAC and a "View details" button."""
    from app import ui_helpers as ui           # local import: ui_helpers has no Streamlit dependency
    color = ui.state_color(row.state)
    fraction = ui.progress_fraction(row.ev, row.bac)
    percent = 0.0 if fraction is None else round(fraction * 100, 1)
    label = "n/d" if fraction is None else f"{percent:.1f}%"
    stats = "".join(
        f"<div title='{_escape(ui.metric_help(key, lang))}'><div class='ff-stat-label'>{name}</div>"
        f"<div class='ff-stat-value'>{_escape(value)}</div></div>"
        for name, key, value in (("CPI", "cpi", ui.format_metric(row.cpi, "index")),
                                 ("SPI", "spi", ui.format_metric(row.spi, "index")),
                                 ("EAC", "eac", ui.format_metric(row.eac, "money_compact"))))
    with st.container(key=f"ffcard-{row.state}-{row.project_id}"):
        st.markdown(
            f"<div class='ff-card-title'>{_escape(row.name)}</div>"
            f"<div class='ff-card-type'>{_escape(row.project_id)} · "
            f"{_escape(ui.project_type_label(row.type, lang))}</div>"
            f"<div class='ff-bar' role='progressbar' aria-valuemin='0' aria-valuemax='100' "
            f"aria-valuenow='{percent}'><span style='width:{percent}%;background:{color}'></span></div>"
            f"<div class='ff-bar-label'>{_escape(t('board.progress', lang))}: {label}</div>"
            f"<div class='ff-stats'>{stats}</div>", unsafe_allow_html=True)
        if st.button(t("board.view", lang), key=f"view::{row.project_id}", width="stretch"):
            st.session_state["selected_project"] = row.project_id
            st.switch_page(detail_page)
def fiscal_fantasma(page_key: str, lang: str) -> None:
    """The one-line ghost tip at the top of the page (Req 15.2, 31.1)."""
    st.markdown(f"<div class='ff-tip'>{mascot_svg(44, t('app.name', lang))}"
                f"<span>{_escape(t(f'tip.{page_key}', lang))}</span></div>",
                unsafe_allow_html=True)
def _escape(text: str) -> str:
    import html
    return html.escape(text, quote=True)
def start_tour(store) -> bool:
    """Load the demo portfolio and open step 1 of the guided demo. False when the demo cannot be loaded."""
    from src import demo, portfolio, tour
    if not demo.load_demo_portfolio(store).ok:
        return False
    steps = tour.tour_steps(portfolio.portfolio_rows(store))
    st.session_state[tour.STATE_KEY] = tour.advance(None, "start", steps)
    return True
def _go_to_step(step) -> None:
    if step.project_id:
        st.session_state["selected_project"] = step.project_id
    st.switch_page(PAGE_PATHS[step.page_key])
def tour_banner(page_key: str, lang: str) -> None:
    """Banner of the guided demo (Req 38): only while a tour is active and only on the page of its step.
    The tour is manual: it moves on Back, Next and Exit and never on a timer."""
    from app.session import current_store
    from src import portfolio, tour
    state = st.session_state.get(tour.STATE_KEY)
    if state is None:
        return
    rows = portfolio.portfolio_rows(current_store())
    steps = tour.tour_steps(rows)
    step = tour.current_step(state, steps)
    if step is None or not rows:
        st.session_state.pop(tour.STATE_KEY, None)
        return
    if step.page_key != page_key:
        return
    with st.container(key="ffcard-tour"):
        st.markdown(f"**{t('tour.label', lang)} · {t('tour.step_of', lang, n=step.index, total=len(steps))}**")
        st.markdown(tour.banner_text(step, rows, lang))
        back, nxt, leave = st.columns(3)
        last = step.index == len(steps)
        if back.button(t("tour.back", lang), key="tour_back", disabled=step.index == 1, width="stretch"):
            st.session_state[tour.STATE_KEY] = tour.advance(state, "back", steps)
            _go_to_step(steps[step.index - 2])
        if nxt.button(t("tour.finish" if last else "tour.next", lang), key="tour_next", type="primary",
                      width="stretch"):
            new = tour.advance(state, "next", steps)
            if new is None:
                st.session_state.pop(tour.STATE_KEY, None)
                st.rerun()
            st.session_state[tour.STATE_KEY] = new
            _go_to_step(steps[step.index])
        if leave.button(t("tour.exit", lang), key="tour_exit", width="stretch"):
            st.session_state.pop(tour.STATE_KEY, None)
            st.rerun()
def open_judge_step(step, store, lang: str) -> None:
    """What a For Judges step button does, also used by the bar's Next: prepare the data, open the page of the step in
    guided mode (session step + URL parameter) and mark the step visited. Shows a message and stays when it cannot."""
    from app.session import clear_session_expired
    from src import judges
    problem = judges.prepare(store, step, st.session_state)
    if problem == "demo_failed":
        st.error(t("judges.demo_failed", lang))
        return
    if problem == "no_target":
        st.warning(t("judges.no_target", lang, project=judges.TARGET_PROJECT))
        return
    clear_session_expired()
    judges.mark_visited(st.session_state, step.index)
    st.session_state[judges.GUIDE_KEY] = step.index
    st.switch_page(PAGE_PATHS[step.page_key], query_params={judges.QUERY_PARAM: str(step.index)})
def judge_bar(page_key: str, lang: str) -> None:
    """Bar under the top bar, only on a page opened from a For Judges step: the step, Back and Next (or Finish).
    Opening a page from the sidebar drops the URL parameter, which ends guided mode (src/judges.guided_step)."""
    from app.session import current_store
    from src import judges
    step = judges.guided_step(st.session_state, st.query_params, page_key)
    if step is None:
        return
    store = current_store()
    values = {"project": judges.TARGET_PROJECT, "code": judges.display_package(store), "ticket": ""}
    if step.key == "ticket":
        values["ticket"] = judges.verify_ticket(store) or ""
    title = t(f"judges.bar_title_{step.key}", lang, **values)
    following = judges.next_step(step)
    with st.container(key="ffjudgebar"):
        label, back, nxt = st.columns([5, 2, 2], vertical_alignment="center")
        text = t("judges.bar_label", lang, n=step.index, total=len(judges.STEPS), title=title)
        label.markdown(f"<p class='ff-judgebar-title'>{_escape(text)}</p>", unsafe_allow_html=True)
        if back.button(t("judges.bar_back", lang), key="judge_bar_back", width="stretch"):
            st.session_state.pop(judges.GUIDE_KEY, None)
            st.switch_page(PAGE_PATHS["judges"])
        if following is not None:
            if nxt.button(t("judges.bar_next", lang), key="judge_bar_next", type="primary", width="stretch"):
                open_judge_step(following, store, lang)
        elif nxt.button(t("judges.bar_finish", lang), key="judge_bar_finish", type="primary", width="stretch"):
            judges.finish(st.session_state)
            st.switch_page(PAGE_PATHS["judges"])
def tech_badge(page_key: str, lang: str) -> None:
    """Small pills under the title that name the technologies behind this page (Req 37.5)."""
    from src import stitches
    pills = "".join(f"<span class='ff-badge'>{_escape(label)}</span>" for label in stitches.page_badges(page_key, lang))
    if pills:
        st.markdown(f"<div class='ff-badges'>{pills}</div>", unsafe_allow_html=True)
def page_setup(page_key: str, show_title: bool = True) -> str:
    """First call of every page: config, theme, sidebar, title and ghost tip. Returns the language."""
    lang = get_lang()
    st.set_page_config(page_title=f"{t(f'nav.{page_key}', lang)} · {t('app.name', lang)}",
                       page_icon="🧟", layout="wide")
    theme.apply(welcome=page_key == "welcome")
    sidebar(lang)
    top_bar(page_key, lang)
    judge_bar(page_key, lang)
    header(lang, page_key)
    if show_title:
        st.title(t(f"nav.{page_key}", lang))
        tech_badge(page_key, lang)
        fiscal_fantasma(page_key, lang)
    else:
        tech_badge(page_key, lang)
    tour_banner(page_key, lang)
    st.session_state[WT_SEQ_KEY] = 0                  # numbers the large tables of this run
    st.session_state[PAGE_KEY_STATE] = page_key      # the floating mascot is drawn last, in `footer`
    return lang
def top_bar(page_key: str, lang: str) -> None:
    """Bar fixed at the top of every page (Req 62.2): page name, portfolio status and data date.
    It is sticky inside the page flow, so it never covers content; the CSS wraps it on a narrow screen."""
    from app.session import current_store
    status = ux.portfolio_status(db.list_projects(current_store()))
    pill = "ff-pill ff-pill-on" if status.loaded else "ff-pill ff-pill-off"
    st.markdown(
        "<div class='ff-topbar' role='banner'>"
        f"<span class='ff-topbar-page'>{_escape(t(f'nav.{page_key}', lang))}</span>"
        "<span class='ff-topbar-meta'>"
        f"<span class='{pill}'>{_escape(ux.status_text(status, lang))}</span>"
        f"<span class='ff-pill'>{_escape(ux.date_text(status, lang))}</span>"
        "</span></div>", unsafe_allow_html=True)
def footer(lang: str) -> None:
    """"Built with Kiro by <author>", the license name and the links to the User Guide and the GitHub repository
    at the bottom of every page (Req 31.3, 62.7).
    The floating mascot is drawn here, after the page content, so its widgets never come before the page's own."""
    page_key = st.session_state.get(PAGE_KEY_STATE)
    if page_key:
        render_floating(page_key, lang)
    chat_ui.maybe_open(lang)
    st.markdown(
        f"<div class='ff-footer'>{_escape(t('footer.built_with', lang))} · "
        f"{_escape(t('footer.license', lang, name=config.LICENSE_NAME))}<br>"
        f"<a href='{_escape(ux.GITHUB_URL)}' target='_blank' rel='noopener noreferrer'>"
        f"{_escape(t('footer.github', lang))}</a></div>",
        unsafe_allow_html=True)
    with st.container(key="fffooter"):
        try:
            st.page_link(PAGE_PATHS["user_guide"], label=t("footer.guide", lang), icon=":material/help:")
        except Exception:  # page not resolvable from this entry point
            st.caption(t("footer.guide", lang))
        try:
            st.page_link(PAGE_PATHS["judges"], label=t("footer.judges", lang), icon=":material/gavel:")
        except Exception:  # page not resolvable from this entry point
            st.caption(t("footer.judges", lang))
def friendly_error(exc: BaseException, lang: str) -> None:
    """Log the exception internally and show a light-humor message with a next step (Req 15.9, 15.10).
    The user never sees a stack trace."""
    log.error("Unhandled page error: %s", type(exc).__name__, exc_info=exc)
    st.error(f"**{t('error.title', lang)}** {t('error.next_step', lang)}")
@contextmanager
def page_guard(lang: str) -> Iterator[None]:
    """Page-level wrapper: unexpected exceptions become a friendly message.
    Streamlit control flow (st.stop, st.rerun, st.switch_page) is not an Exception and passes through."""
    try:
        yield
    except Exception as exc:  # noqa: BLE001 - this is the page-level safety net
        friendly_error(exc, lang)
    footer(lang)              # normal end of the page, or after a handled error (Req 31.3)
def stop_page(lang: str) -> None:
    """Draw the footer, then stop the script. Streamlit refuses any output after `st.stop()`,
    so pages call this instead of `st.stop()` to keep the footer on empty states."""
    footer(lang)
    st.stop()
def empty_state(message: str, lang: str, *, link_path: Optional[str] = None,
                link_label: Optional[str] = None, icon: str = ":material/upload_file:") -> None:
    """Empty-state message with the mascot and the next action (Req 15.11, 33.2)."""
    st.markdown(f"<div class='ff-ghostrow'>{mascot_svg(64, t('app.name', lang))}</div>",
                unsafe_allow_html=True)
    st.info(message)
    if link_path:
        try:
            st.page_link(link_path, label=link_label or t("common.go_upload", lang), icon=icon)
        except Exception:  # page not resolvable from this entry point
            st.caption(link_label or t("common.go_upload", lang))
def demo_label(lang: str) -> None:
    """The "Synthetic demo scenario" label (Req 15.12)."""
    st.caption(f"🎃 {t('demo.label', lang)}")
def demo_label_if(projects, lang: str) -> None:
    """Show the label when any listed project belongs to the Demo_Portfolio."""
    if any(getattr(p, "is_demo", False) for p in projects):
        demo_label(lang)

VIEW_PHYSICAL = "physical"
VIEW_COST = "cost"
def progress_chart(data, status_date, lang: str, key: str) -> None:
    """Progress chart with a view selector (Req 32): physical progress (%) first, then cost (USD).
    `data` is a `detail.SeriesData`; `key` keeps the widgets of two pages apart."""
    from app import charts                       # local import: charts pulls in Plotly
    from app import ui_helpers as ui
    from src.progress_series import percent_series
    both_help = (f"**{t('chart.view_physical', lang)}**: {t('chart.view_physical_help', lang)}\n\n"
                 f"**{t('chart.view_cost', lang)}**: {t('chart.view_cost_help', lang)}")
    view = st.radio(t("chart.view_label", lang), (VIEW_PHYSICAL, VIEW_COST), horizontal=True,
                    key=f"{key}_view", help=both_help,
                    format_func=lambda v: t("chart.view_physical" if v == VIEW_PHYSICAL else "chart.view_cost", lang))
    if view == VIEW_PHYSICAL:
        curve = charts.build_percent_figure(percent_series(data.weekly, data.planned_daily, status_date),
                                            status_date, lang, orders=data.orders, reports=data.reports)
    else:
        steps = (charts.bac_step_points(data.bac_original, data.change_order_inputs, data.weekly[0].date,
                                        max(data.weekly[-1].date, status_date)) if data.weekly else [])
        curve = charts.build_s_curve_figure(data.weekly, status_date, steps, data.pv_daily, lang=lang,
                                            orders=data.orders, reports=data.reports)
    if curve.figure is None:
        empty_state(t("ev.need_snapshots", lang), lang)
        return
    st.markdown(f"**{t('chart.view_physical' if view == VIEW_PHYSICAL else 'chart.view_cost', lang)}**",
                help=t("chart.view_physical_help" if view == VIEW_PHYSICAL else "chart.view_cost_help", lang))
    st.plotly_chart(curve.figure, width="stretch", key=f"{key}_fig_{view}")
    if view == VIEW_PHYSICAL:
        st.caption(t("chart.physical_caption", lang))
    if charts.orders_in_effect(data.orders, status_date):
        st.caption(t("chart.co_caption", lang))
# Page script of the large tables: a scrollbar above each table (mirrors the one below) and the click bridge
# from the in-table "View candidates" buttons to the hidden Streamlit buttons. Installed once per browser page.
TABLE_SCRIPT = """<script>
(function () {
  if (window.__ffTables) { window.__ffTables.scan(); return; }
  function setup(box) {
    if (box.__ffTop) { box.__ffTop.firstChild.style.width = box.scrollWidth + 'px'; return; }
    var top = document.createElement('div'), pad = document.createElement('div');
    top.className = 'ff-top-scroll'; top.appendChild(pad);
    box.parentNode.insertBefore(top, box);
    top.addEventListener('scroll', function () { if (box.scrollLeft !== top.scrollLeft) { box.scrollLeft = top.scrollLeft; } });
    box.addEventListener('scroll', function () { if (top.scrollLeft !== box.scrollLeft) { top.scrollLeft = box.scrollLeft; } });
    box.__ffTop = top; pad.style.width = box.scrollWidth + 'px';
  }
  function scan() { document.querySelectorAll('.ff-table-large[data-ff-top]').forEach(setup); }
  document.addEventListener('click', function (e) {
    var b = e.target.closest ? e.target.closest('button.ff-cand') : null;
    if (!b) { return; }
    var host = document.querySelector('.st-key-' + b.getAttribute('data-ff-target'));
    var real = host ? host.querySelector('button') : null;
    if (real) { real.click(); }
  });
  new MutationObserver(scan).observe(document.body, {childList: true, subtree: true});
  window.addEventListener('resize', scan);
  window.__ffTables = {scan: scan}; scan();
})();
</script>"""
WT_SEQ_KEY = "_wt_seq"
def _set_page(key: str, page: int) -> None:
    st.session_state[f"{key}__page"] = max(1, int(page))
def pager(key: str, total: int, lang: str, signature) -> "table_view.PageInfo":
    """Previous / next buttons and "Rows X-Y of N". A new `signature` (filters, search) goes back to page 1."""
    page = table_view.page_after_change(st.session_state, key, signature)
    info = table_view.paginate(total, page)
    left, mid, right = st.columns([1, 2, 1], vertical_alignment="center")
    left.button(t("tbl.prev", lang), key=f"{key}_prev", disabled=not info.has_prev, width="stretch",
                on_click=_set_page, args=(key, info.page - 1))
    mid.markdown(f"<div class='ff-pager-label'>{_escape(t('tbl.rows_of', lang, **table_view.range_label_values(info)))}"
                 f" · {_escape(t('tbl.page_of', lang, page=info.page, pages=info.pages))}</div>",
                 unsafe_allow_html=True)
    right.button(t("tbl.next", lang), key=f"{key}_next", disabled=not info.has_next, width="stretch",
                 on_click=_set_page, args=(key, info.page + 1))
    return info
def large_table(rows, lang: str, wrap=None, help=None, action_targets=None, action_header: str = "",
                action_label: str = "") -> None:
    """One page of a large table: fixed-height scroll container, sticky header and first column."""
    from app import ui_helpers as ui
    markup = ui.wide_table_html(rows, wrap, help, large=True, action_targets=action_targets,
                                action_header=action_header, action_label=action_label)
    if markup:
        st.markdown(markup, unsafe_allow_html=True)
        st.html(TABLE_SCRIPT, unsafe_allow_javascript=True)
def paged_table(rows, key: str, lang: str, wrap=None, help=None) -> None:
    """Any table with more than 25 rows: search box over every cell, 25 rows per page, scroll container."""
    query = st.text_input(t("tbl.search", lang), key=f"{key}_q", placeholder=t("tbl.search_ph", lang))
    found = table_view.search_dict_rows(rows, query)
    if not found:
        st.info(t("tbl.no_match", lang))
        return
    info = pager(key, len(found), lang, table_view.normalize_query(query))
    large_table(found[info.start:info.end], lang, wrap, help)
def wide_table(rows, wrap=None, help=None) -> None:
    """Draw a read-only table whose long text wraps and that scrolls sideways when it is wider than the page
    (Req 35). Use it for every table except the sortable Portfolio Table_View. A table with more than 25 rows is
    drawn as a large table: search, 25 rows per page and a fixed-height scroll container (sticky header and column)."""
    from app import ui_helpers as ui
    if table_view.is_large(len(rows)):
        seq = int(st.session_state.get(WT_SEQ_KEY, 0))
        st.session_state[WT_SEQ_KEY] = seq + 1
        paged_table(rows, f"wt{seq}_{abs(hash(tuple(rows[0].keys()))) % 10_000}", get_lang(), wrap, help)
        return
    markup = ui.wide_table_html(rows, wrap, help)
    if markup:
        st.markdown(markup, unsafe_allow_html=True)
# --- Portfolio KPI bar and variance alerts ---------------------------------------------------------------
VISUAL_INSPECTION_PAGE = "pages/4_Visual_Inspection.py"
def kpi_bar(rows, lang: str) -> None:
    """Compact portfolio figures from the same rows as the rest of the page: projects, count per state,
    Critical alerts and the portfolio BAC (BAC_current, USD)."""
    from app import ui_helpers as ui
    from src import portfolio
    k = portfolio.portfolio_kpis(rows)
    cols = st.columns(6)
    cols[0].metric(t("kpi.projects", lang), f"{k.projects}", help=t("kpi.projects_help", lang))
    for col, state in zip(cols[1:4], ui.BOARD_STATES):
        col.metric(f"{ui.state_icon(state)} {ui.state_label(state, lang)}", f"{k.states.get(state, 0)}",
                   help=ui.state_help(state, lang))
    cols[4].metric(f"🚨 {t('kpi.critical', lang)}", f"{k.critical_alerts}", help=t("kpi.critical_help", lang))
    cols[5].metric(t("kpi.bac", lang), ui.format_metric(k.bac_total, "money_compact"),
                   help=t("kpi.bac_help", lang, value=ui.format_metric(k.bac_total, "money")))
def alert_panel(alert, m, lang: str) -> None:
    """Variance alert of one project: level, planned vs actual %, why, and the recommended action."""
    from app import ui_helpers as ui
    from src import alerts
    planned = ui.progress_fraction(m.pv, m.bac)
    actual = ui.progress_fraction(m.ev, m.bac)
    gap_line = ("" if planned is None or actual is None or alert.gap_points is None else t(
        "alert.gap_line", lang, planned=f"{planned * 100:.1f}", actual=f"{actual * 100:.1f}",
        gap=f"{alert.gap_points:+.1f}"))
    color = ui.alert_color(alert.level)
    with st.container(key=f"ffcard-alert-{alert.level}"):
        st.markdown(
            f"<div style='border-left:4px solid {color};padding-left:12px' "
            f"title='{_escape(t('alert.help_level', lang))}'>"
            f"<b>{ui.alert_icon(alert.level)} {_escape(t('alert.title', lang))}: "
            f"{_escape(alerts.level_label(alert.level, lang))}</b><br>"
            f"<span style='color:{theme.PALETTE['muted']}'>{_escape(gap_line)}</span></div>",
            unsafe_allow_html=True)
        for reason in alerts.reason_texts(alert, m.cpi, m.spi, m.eac, m.bac, lang):
            st.markdown(f"- {reason}")
        action = alerts.action_text(alert, lang)
        if action:
            st.markdown(f"**{action}**")
        if alert.verify_progress:
            try:
                st.page_link(VISUAL_INSPECTION_PAGE, label=t("alert.open_inspection", lang),
                             icon=":material/photo_camera:")
            except Exception:  # page not resolvable from this entry point
                st.caption(t("alert.open_inspection", lang))
        st.caption(t("alert.thresholds_note", lang, **alerts.threshold_values()))
def alert_summary(rows, lang: str) -> None:
    """Dashboard summary: projects that are not On track, most urgent first, with the reason in one line."""
    from app import ui_helpers as ui
    from src import alerts
    st.subheader(t("alert.summary_title", lang))
    pending = [r for r in rows if r.alert is not None and r.alert.level != alerts.ON_TRACK]
    if not pending:
        st.success(t("alert.none_attention", lang))
    else:
        order = {level: i for i, level in enumerate(alerts.LEVELS)}
        pending.sort(key=lambda r: (order[r.alert.level], r.alert.gap_points if r.alert.gap_points is not None else 0.0))
        wide_table([{
            t("hm.col_project", lang): r.project_id,
            t("alert.col_alert", lang): f"{ui.alert_icon(r.alert.level)} {alerts.level_label(r.alert.level, lang)}",
            t("alert.col_gap", lang): "n/d" if r.alert.gap_points is None else f"{r.alert.gap_points:+.1f}",
            t("alert.col_why", lang): " ".join(alerts.reason_texts(r.alert, r.cpi, r.spi, r.eac, r.bac, lang)),
        } for r in pending], wrap=[t("alert.col_why", lang)])
    st.caption(t("alert.thresholds_note", lang, **alerts.threshold_values()))
