"""Weekly Site_Report: data, text, Markdown and HTML export.
MODULE: report
PURPOSE: One report per project and 7-day period (Req 23, 24). Every number comes from computed data
         (EVM engine, store). The LLM writes only the summary paragraph of section 1 and the actions of
         section 5; its text passes the Diagnosis_Validator, or a template built from the same values
         replaces it. The Traceability_Block and the demo footer are added after validation.
AUTHOR: Frankenstein Fiscal team
VERSION: 1.0
"""
from __future__ import annotations
import html
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any, Literal, Mapping, Optional
from src import config, db, detail, diagnosis, evm, export, llm, match_view
from src import profile as profile_rules
from src.i18n import t
from src.models import ProjectRecord
SECTIONS: tuple[str, ...] = ("general_status", "package_progress", "inspection_findings",
                             "unassigned_items", "recommended_actions")
HEADINGS: dict[str, dict[str, str]] = {
    "es": {"general_status": "Estado general", "package_progress": "Avance por paquete",
           "inspection_findings": "Hallazgos de inspección", "unassigned_items": "Partidas sin asignar",
           "recommended_actions": "Acciones recomendadas"},
    "en": {"general_status": "General status", "package_progress": "Progress by package",
           "inspection_findings": "Inspection findings", "unassigned_items": "Unassigned items",
           "recommended_actions": "Recommended actions"},
}
PERIOD_DAYS = 7
TOP_PACKAGES = 5
MAX_ACTIONS = 3
MAX_LISTED_UNMATCHED = 15
DEMO_FOOTER = "Generado con datos sintéticos"
Source = Literal["cache", "llm", "template"]
MSG_CACHE_MISSING = ("The precomputed site report for this project is missing. Run "
                     "`python scripts/generate_output_cache.py --section site_reports` or press Regenerate.")
MSG_PERIOD_NOT_CACHED = ("Saved site reports exist only for the week ending on the status date. Showing the "
                         "template report built from the computed values; press Regenerate to ask the model.")
MSG_STALE_CACHE = ("The saved report text no longer matches the current numbers. Showing the template "
                   "report; press Regenerate to write a new one.")
MSG_RETRY_LATER = "The report service did not answer. Showing the template report; press Regenerate later."
MSG_INVALID_NUMBERS = ("The generated text quoted numbers that were not in the computed data, so it was "
                       "discarded. Showing the template report; press Regenerate to try again.")
# --- Data -----------------------------------------------------------------------------------------
@dataclass(frozen=True)
class PackageLine:
    code: str
    name: str
    percent: float
    cv: float
@dataclass(frozen=True)
class Finding:
    code: str
    name: str
    reported: float
    visible: float
    gap: float
@dataclass(frozen=True)
class UnmatchedLine:
    code: str
    description: str
    amount: float
@dataclass
class ReportData:
    project_key: str
    project_name: str
    status_date: date
    period_start: date
    period_end: date
    state: str
    cpi: Optional[float]
    spi: Optional[float]
    eac: Optional[float]
    bac_current: float
    bac_original: float
    approved_total: float
    pending_total: float
    top_packages: list[PackageLine] = field(default_factory=list)
    findings: list[Finding] = field(default_factory=list)
    unmatched: list[UnmatchedLine] = field(default_factory=list)
    is_demo: bool = False
def period_for(status_date: date, period_end: Optional[date] = None) -> tuple[date, date]:
    """The 7-day period (both ends inclusive) ending on `period_end`, by default the Status_Date."""
    end = period_end or status_date
    return end - timedelta(days=PERIOD_DAYS - 1), end
def collect_report_data(store: db.SessionStore, project: ProjectRecord,
                        period_end: Optional[date] = None) -> ReportData:
    """Computed values of one project and period. Read only."""
    view = detail.build_project_detail(store, project)
    m = view.metrics
    start, end = period_for(project.status_date, period_end)
    wps = {w.wbs_code: w for w in db.get_work_packages(store, project.id)}
    top = [PackageLine(p.code, wps[p.code].wbs_name if p.code in wps else "",
                       wps[p.code].percent_complete if p.code in wps else 0.0, p.cv)
           for p in evm.top_k_by_variance(m.packages, TOP_PACKAGES)]
    report_dates = {r.id: r.report_date for r in db.list_progress_reports(store, project.id)}
    by_id = {w.id: w for w in wps.values()}
    seen: set[int] = set()
    findings: list[Finding] = []
    for c in db.get_photo_checks(store, project.id):                  # newest first
        if c.work_package_id in seen or c.pending or c.visible_progress is None or c.reported_percent is None:
            continue
        seen.add(c.work_package_id)                                    # only the newest check per package
        when = report_dates.get(c.progress_report_id) if c.progress_report_id else None
        if when is not None and not (start <= when <= end):
            continue
        w = by_id.get(c.work_package_id)
        if c.discrepancy_flagged and w is not None:
            findings.append(Finding(w.wbs_code, w.wbs_name, float(c.reported_percent),
                                    float(c.visible_progress), float(c.reported_percent - c.visible_progress)))
    amounts = {r.id: float(r.total or 0.0) for r in db.get_cbs_rows(store, project.id)}
    unmatched = sorted((UnmatchedLine(r.code, r.description, amounts.get(r.cost_item_id, 0.0))
                        for r in match_view.unmatched_rows(match_view.match_rows(store, project.project_id))),
                       key=lambda u: (-u.amount, u.code))      # largest amounts first
    return ReportData(
        project_key=project.project_id, project_name=project.name, status_date=project.status_date,
        period_start=start, period_end=end, state=view.state, cpi=m.cpi, spi=m.spi, eac=m.eac,
        bac_current=m.bac, bac_original=m.bac_original, approved_total=m.approved_total,
        pending_total=m.pending_total, top_packages=top, findings=findings, unmatched=unmatched,
        is_demo=project.is_demo)
def report_context(store: db.SessionStore, project: ProjectRecord, data: ReportData) -> dict[str, Any]:
    """Numbers the report text may quote: the diagnosis context plus the report lists (Req 23.9, 23.13)."""
    ctx = diagnosis.context_for_project(store, project)
    money, percent = dict(ctx["money"]), dict(ctx["percent"])
    for p in data.top_packages:
        money[f"cv_{p.code}"] = p.cv
        percent[f"pct_{p.code}"] = p.percent
    for f in data.findings:
        percent[f"found_reported_{f.code}"] = f.reported
        percent[f"found_visible_{f.code}"] = f.visible
        percent[f"found_gap_{f.code}"] = abs(f.gap)
    if data.unmatched:
        money["unmatched_total"] = sum(u.amount for u in data.unmatched)
    ctx["money"], ctx["percent"] = money, percent
    ctx["identifiers"] = list(ctx["identifiers"]) + [data.project_key, data.project_name]
    return ctx
# --- Text (LLM or template) ----------------------------------------------------------------------
@dataclass
class ReportText:
    summary: str
    actions: list[str]
def template_text(data: ReportData, context: Mapping[str, Any], language: str) -> ReportText:
    """Summary and actions built only from the computed values (fallback, Req 23.11)."""
    es = language == "es"
    lang = "es" if es else "en"
    summary = diagnosis.template_diagnosis(context, lang)
    first = diagnosis._action(context, lang).split(": ", 1)[-1]
    actions = [first]
    if data.unmatched:
        actions.append(f"Asignar a mano las {len(data.unmatched)} partidas sin asignar a un paquete de trabajo." if es
                       else f"Assign the {len(data.unmatched)} unmatched items to a work package by hand.")
    if data.findings:
        code = data.findings[0].code
        actions.append(f"Verificar en obra el avance real del paquete {code} frente a lo reportado." if es
                       else f"Verify on site the real progress of package {code} against what was reported.")
    elif data.pending_total:
        actions.append("Resolver las órdenes de cambio pendientes para fijar el presupuesto vigente." if es
                       else "Resolve the pending change orders to fix the current budget.")
    summary = re.sub(r"\s*(Acción recomendada|Recommended action):.*$", "", summary).strip()
    return ReportText(summary, [a[:1].upper() + a[1:] for a in actions[:MAX_ACTIONS]])
def build_prompt(data: ReportData, context: Mapping[str, Any], language: str) -> str:
    lang = "es" if language == "es" else "en"
    lang_name = "Spanish" if language == "es" else "English"
    facts = [diagnosis._facts(context, language)]
    if data.top_packages:
        facts.append(f"- {t('fact.top_packages', lang)}: " + "; ".join(
            f"{p.code} {p.name} ({diagnosis.fmt_percent(p.percent)} {t('fact.complete', lang)}, "
            f"{t('fact.cost_variance', lang)} {diagnosis.fmt_money(p.cv, language)})" for p in data.top_packages))
    if data.findings:
        facts.append(f"- {t('fact.discrepancies', lang)}: " + "; ".join(
            f"{f.code} {f.name} ({t('fact.reported', lang)} {diagnosis.fmt_percent(f.reported)}, "
            f"{t('fact.visible', lang)} {diagnosis.fmt_percent(f.visible)})" for f in data.findings))
    if data.unmatched:
        facts.append(f"- {t('fact.unmatched_count', lang)}: {len(data.unmatched)}")
    return (
        "You are a project controls analyst for oil and gas capital projects. Write the narrative of a weekly "
        f"site report in {lang_name}, in management language.\n"
        "Reply in exactly this format and nothing else:\n"
        "SUMMARY: <one paragraph, at most 90 words>\n"
        "ACTIONS:\n- <action 1>\n- <action 2>\n- <action 3>\n"
        f"Use at most {MAX_ACTIONS} actions, each one concrete and one sentence.\n"
        "Rules:\n"
        "- Quote only the numbers listed below, exactly as written. Do not compute, round, convert or invent "
        "any other monetary amount, percentage or index.\n"
        "- BAC is the current budget (original plus approved change orders). Pending change orders are not "
        "counted in BAC yet.\n\n"
        f"Facts for project {data.project_key} (amounts in USD):\n" + "\n".join(facts))
def parse_llm_text(raw: str) -> Optional[ReportText]:
    """Split a model answer into summary and 1 to 3 actions; None when the format is not respected."""
    m = re.search(r"SUMMARY:\s*(.*?)\s*ACTIONS:\s*(.*)$", raw, re.DOTALL | re.IGNORECASE)
    if not m:
        return None
    summary = " ".join(m.group(1).split())
    actions = []
    for line in m.group(2).splitlines():
        line = re.sub(r"^\s*(?:[-*•]|\d+[.)])\s*", "", line).strip()
        if line:
            actions.append(" ".join(line.split()))
    if not summary or not actions or len(actions) > MAX_ACTIONS:
        return None
    return ReportText(summary, actions)
def validate_text(text: ReportText, context: Mapping[str, Any]) -> bool:
    """The Diagnosis_Validator on every text the LLM wrote (Req 23.9)."""
    return all(diagnosis.validate_numbers(s, context) for s in [text.summary, *text.actions])
# --- Markdown -------------------------------------------------------------------------------------
def _money(v: float, lang: str) -> str:
    return diagnosis.fmt_money(v, lang)
def compose_markdown(data: ReportData, text: ReportText, language: str) -> str:
    """The report without the Traceability_Block and the demo footer (those come after validation)."""
    lang = "es" if language == "es" else "en"
    es = lang == "es"
    h = HEADINGS[lang]
    n_a = "n/d"
    def idx(v: Optional[float]) -> str:
        return n_a if v is None else diagnosis.fmt_index(v, lang)
    state = t(f"state.{data.state}", lang)
    lines = [
        f"# {'Reporte de obra' if es else 'Site report'}: {data.project_name} ({data.project_key})", "",
        (f"Periodo: {data.period_start.isoformat()} a {data.period_end.isoformat()} · "
         f"Fecha de corte de las métricas: {data.status_date.isoformat()}") if es else
        (f"Period: {data.period_start.isoformat()} to {data.period_end.isoformat()} · "
         f"Metrics at status date: {data.status_date.isoformat()}"),
        "",
        f"## 1. {h['general_status']}", "",
        f"- {'Estado' if es else 'State'}: **{state}**",
        f"- CPI: {idx(data.cpi)} · SPI: {idx(data.spi)}",
        f"- EAC: {n_a if data.eac is None else _money(data.eac, lang)} · "
        f"BAC {'vigente' if es else 'current'}: {_money(data.bac_current, lang)}",
        f"- BAC {'original' if es else 'original'}: {_money(data.bac_original, lang)}",
        f"- {'Órdenes de cambio aprobadas' if es else 'Approved change orders'}: {_money(data.approved_total, lang)}",
        f"- {'Órdenes de cambio pendientes' if es else 'Pending change orders'}: {_money(data.pending_total, lang)}",
        "", text.summary, "",
        f"## 2. {h['package_progress']}", "",
    ]
    if data.top_packages:
        lines += [f"| {'Código' if es else 'Code'} | {'Paquete' if es else 'Package'} | "
                  f"{'% avance' if es else '% complete'} | {'Variación de costo (CV)' if es else 'Cost variance (CV)'} |",
                  "| --- | --- | ---: | ---: |"]
        lines += [f"| {p.code} | {p.name} | {diagnosis.fmt_percent(p.percent)} | {_money(p.cv, lang)} |"
                  for p in data.top_packages]
    else:
        lines.append("Sin paquetes de trabajo." if es else "No work packages.")
    lines += ["", f"## 3. {h['inspection_findings']}", ""]
    if data.findings:
        for f in data.findings:
            lines.append(
                (f"- Paquete {f.code} {f.name}: reportado {diagnosis.fmt_percent(f.reported)}, visible en la foto "
                 f"{diagnosis.fmt_percent(f.visible)}.") if es else
                (f"- Package {f.code} {f.name}: reported {diagnosis.fmt_percent(f.reported)}, visible in the "
                 f"photo {diagnosis.fmt_percent(f.visible)}."))
    else:
        lines.append("Sin hallazgos en el periodo." if es else "No findings in this period.")
    lines += ["", f"## 4. {h['unassigned_items']}", ""]
    if data.unmatched:
        for u in data.unmatched[:MAX_LISTED_UNMATCHED]:
            lines.append(f"- {u.code} {u.description}: {_money(u.amount, lang)}")
        if len(data.unmatched) > MAX_LISTED_UNMATCHED:
            extra = len(data.unmatched) - MAX_LISTED_UNMATCHED
            lines.append(f"- … {extra} {'más' if es else 'more'}")
    else:
        lines.append("Ninguna partida sin asignar." if es else "No unassigned items.")
    lines += ["", f"## 5. {h['recommended_actions']}", ""]
    lines += [f"{i}. {a}" for i, a in enumerate(text.actions[:MAX_ACTIONS], start=1)]
    return "\n".join(lines) + "\n"
def finalize_markdown(markdown: str, language: str, *, trace: Optional[export.Traceability] = None,
                      demo: bool = False) -> str:
    """Insert the Traceability_Block (with the single "Generated by" field) under the title and, in Demo_Mode,
    the footer. Both are added after validation (Req 23.14, 43.1)."""
    head, sep, rest = markdown.partition("\n")
    out = f"{head}\n\n{export.markdown_block(trace)}\n{rest}" if sep and trace is not None else markdown
    if demo:
        out = out.rstrip("\n") + f"\n\n---\n\n*{DEMO_FOOTER}*\n"
    return out
# --- Generator -------------------------------------------------------------------------------------
@dataclass
class SiteReport:
    markdown: str
    source: Source
    project_key: str
    period_start: date
    period_end: date
    language: str
    provider: Optional[str] = None
    model_id: Optional[str] = None
    notice: Optional[str] = None
    message: str = ""
    generated_by: str = export.APP_DISPLAY_NAME     # the single "Generated by" field (Req 23.14, 43.2)
    text: Optional[ReportText] = None       # the model-written (or template) summary and actions
    body: str = ""                          # Markdown before the Traceability_Block and the footer
    data: Optional[ReportData] = None       # the computed numbers, for the Excel and Word files
    trace: Optional[export.Traceability] = None
    @property
    def file_stem(self) -> str:
        return file_stem(self.project_key, self.period_start, self.period_end)
def file_stem(project_key: str, start: date, end: date) -> str:
    """File name base with the project id and the period (Req 24.5)."""
    safe = re.sub(r"[^A-Za-z0-9_-]+", "-", project_key).strip("-") or "project"
    return f"site_report_{safe}_{start.isoformat()}_{end.isoformat()}"
def _cached_entry(cache: Any, project_key: str, language: str) -> Optional[Mapping[str, Any]]:
    try:
        entry = cache[project_key][language]
    except (KeyError, TypeError):
        return None
    return entry if hasattr(entry, "get") and entry.get("summary") and entry.get("actions") else None
def generate_site_report(
    store: db.SessionStore, project: ProjectRecord, language: str, *,
    period_end: Optional[date] = None, demo_mode: bool = False, regenerate: bool = False,
    profile: Optional[profile_rules.Profile] = None, cache: Any = None, attempts: int = 2,
    now: Optional[datetime] = None, commit: Any = "auto",
) -> SiteReport:
    """One Site_Report. Demo_Mode reads the Output_Cache (no LLM call) unless the user regenerates;
    a failed or invalid live call gives the template report and a message with the next step."""
    language = "es" if language == "es" else "en"
    data = collect_report_data(store, project, period_end)
    context = report_context(store, project, data)
    stamp = now or export.now_local()
    sha = export.current_commit() if commit == "auto" else commit
    def build(text: ReportText, source: Source, **kw: Any) -> SiteReport:
        body = compose_markdown(data, text, language)
        trace = export.build_traceability(
            project_key=data.project_key, project_name=data.project_name, cutoff_date=data.status_date,
            is_demo=data.is_demo, profile=profile, now=stamp, commit=sha, provider=kw.get("provider"),
            model_id=kw.get("model_id"), language=language)
        md = finalize_markdown(body, language, trace=trace, demo=demo_mode)
        return SiteReport(md, source, data.project_key, data.period_start, data.period_end, language,
                          generated_by=trace.generated_by, text=text, body=body, data=data, trace=trace, **kw)
    template = template_text(data, context, language)
    if demo_mode and not regenerate:
        if data.period_end != data.status_date:
            return build(template, "template", notice="period_not_cached", message=MSG_PERIOD_NOT_CACHED)
        if cache is None:
            try:
                cache = db.load_demo_bundle().caches.get("site_reports")
            except (db.DemoDataMissingError, OSError, ValueError, KeyError):
                cache = None
        entry = _cached_entry(cache, data.project_key, language)
        if entry is None:
            return build(template, "template", notice="cache_missing", message=MSG_CACHE_MISSING)
        cached = ReportText(str(entry["summary"]), [str(a) for a in entry["actions"]][:MAX_ACTIONS])
        if not validate_text(cached, context):
            return build(template, "template", notice="stale_cache", message=MSG_STALE_CACHE)
        prov = db.output_provenance(entry)
        return build(cached, "cache", provider=prov[0] if prov else None, model_id=prov[1] if prov else None)
    prompt = build_prompt(data, context, language)
    for _ in range(max(1, attempts)):
        try:
            raw = llm.generate_text(prompt, language, max_tokens=config.DIAGNOSIS_MAX_TOKENS)
        except llm.LLMCredentialsMissingError as exc:
            return build(template, "template", notice="no_credentials", message=str(exc))
        except llm.LLMAuthError as exc:
            return build(template, "template", notice="auth", message=str(exc))
        except llm.LLMRateLimitError as exc:
            return build(template, "template", notice="rate_limit", message=str(exc))
        except llm.LLMQuotaError as exc:
            return build(template, "template", notice="quota", message=str(exc))
        except llm.LLMConfigError as exc:
            return build(template, "template", notice="config", message=str(exc))
        except llm.LLMError:
            return build(template, "template", notice="llm_failed", message=MSG_RETRY_LATER)
        text = parse_llm_text(raw)
        if text is not None and validate_text(text, context):
            info = llm.last_call_info()
            return build(text, "llm", provider=info.provider if info else None,
                         model_id=info.model_id if info else None)
    return build(template, "template", notice="invalid_numbers", message=MSG_INVALID_NUMBERS)
# --- Export (Req 24) -------------------------------------------------------------------------------
def render_markdown(report: SiteReport) -> str:
    """The Markdown file content: exactly the displayed report text (Req 24.3)."""
    return report.markdown
def _inline(text: str) -> str:
    escaped = html.escape(text, quote=False)
    escaped = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", escaped)
    return re.sub(r"(?<!\*)\*(?!\s)(.+?)(?<!\s)\*(?!\*)", r"<em>\1</em>", escaped)
def markdown_to_html_body(md: str) -> str:
    """Small converter for the Markdown this module writes: headings, paragraphs, lists, tables, rules."""
    out: list[str] = []
    lines = md.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        if not line.strip():
            i += 1
        elif m := re.match(r"^(#{1,6})\s+(.*)$", line):
            n = len(m.group(1))
            out.append(f"<h{n}>{_inline(m.group(2))}</h{n}>")
            i += 1
        elif re.fullmatch(r"-{3,}", line.strip()):
            out.append("<hr>")
            i += 1
        elif line.lstrip().startswith("|"):
            rows = []
            while i < len(lines) and lines[i].lstrip().startswith("|"):
                rows.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
                i += 1
            head, body = rows[0], [r for r in rows[2:]] if len(rows) > 1 else []
            out.append("<table><thead><tr>" + "".join(f"<th>{_inline(c)}</th>" for c in head) + "</tr></thead><tbody>"
                       + "".join("<tr>" + "".join(f"<td>{_inline(c)}</td>" for c in r) + "</tr>" for r in body)
                       + "</tbody></table>")
        elif re.match(r"^\s*[-*]\s+", line):
            items = []
            while i < len(lines) and re.match(r"^\s*[-*]\s+", lines[i]):
                items.append(re.sub(r"^\s*[-*]\s+", "", lines[i]))
                i += 1
            out.append("<ul>" + "".join(f"<li>{_inline(x)}</li>" for x in items) + "</ul>")
        elif re.match(r"^\s*\d+[.)]\s+", line):
            items = []
            while i < len(lines) and re.match(r"^\s*\d+[.)]\s+", lines[i]):
                items.append(re.sub(r"^\s*\d+[.)]\s+", "", lines[i]))
                i += 1
            out.append("<ol>" + "".join(f"<li>{_inline(x)}</li>" for x in items) + "</ol>")
        else:
            para = [line.strip()]
            i += 1
            while i < len(lines) and lines[i].strip() and not re.match(r"^(#{1,6}\s|\s*[-*]\s|\s*\d+[.)]\s|\||-{3,}$)", lines[i]):
                para.append(lines[i].strip())
                i += 1
            out.append(f"<p>{_inline(' '.join(para))}</p>")
    return "\n".join(out)
def render_html(report: SiteReport) -> str:
    """A standalone HTML document with every section and value of the Markdown (Req 24.4)."""
    title = html.escape(report.file_stem)
    style = ("body{font-family:system-ui,sans-serif;max-width:860px;margin:2rem auto;padding:0 1rem;line-height:1.5}"
             "table{border-collapse:collapse;width:100%}th,td{border:1px solid #bbb;padding:.3rem .5rem;text-align:left}")
    return (f"<!DOCTYPE html>\n<html lang=\"{report.language}\">\n<head>\n<meta charset=\"utf-8\">\n"
            f"<title>{title}</title>\n<style>{style}</style>\n</head>\n<body>\n"
            f"{markdown_to_html_body(report.markdown)}\n</body>\n</html>\n")
