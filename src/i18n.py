"""i18n_Dictionary: UI strings in English (default) and Spanish.
MODULE: i18n
PURPOSE: One dictionary of UI strings per key, English and Spanish, and a
         lookup function. English is the default language; Spanish is used
         only when the user selects it with the EN/ES toggle (Req 15.4-15.7, 28).
         No Streamlit import, so it is unit-testable.
AUTHOR: Frankenstein Fiscal team
VERSION: 1.0
"""
from __future__ import annotations
from typing import Any
DEFAULT_LANG = "en"
LANGS: tuple[str, ...] = ("en", "es")
# Page keys, in menu order (Req 28.3). Pages 4 to 6 are built in Tier 2.
PAGE_KEYS: tuple[str, ...] = (
    "dashboard", "project_upload", "semantic_match", "evm_control",
    "visual_inspection", "progress_report", "site_report",
)
# Each entry: key -> {"en": ..., "es": ...}. Page-specific groups are added by the
# `_add` calls below, one block per area, so every key has both languages.
STRINGS: dict[str, dict[str, str]] = {}
def _add(entries: dict[str, tuple[str, str]]) -> None:
    for key, (en, es) in entries.items():
        if key in STRINGS:
            raise ValueError(f"duplicate i18n key: {key}")
        STRINGS[key] = {"en": en, "es": es}
def normalize_lang(lang: Any) -> str:
    """"es" only when explicitly selected; anything else is English."""
    return "es" if lang == "es" else DEFAULT_LANG
def t(key: str, lang: Any = DEFAULT_LANG, **values: Any) -> str:
    """UI string for `key` in `lang`. Unknown key: the key itself. Unknown language: English.
    `values` fill `{name}` placeholders; a missing placeholder never raises."""
    entry = STRINGS.get(key)
    if entry is None:
        return key
    text = entry[normalize_lang(lang)]
    if values:
        try:
            return text.format(**values)
        except (KeyError, IndexError, ValueError):
            return text
    return text
# --- Navigation (sidebar menu), Req 28.3 and 28.5 ---------------------------------------------
_add({
    "nav.dashboard": ("Dashboard", "Panel"),
    "nav.project_upload": ("Project Upload", "Carga de proyecto"),
    "nav.semantic_match": ("Semantic Match", "Match semántico"),
    "nav.evm_control": ("EVM Control", "Control EVM"),
    "nav.visual_inspection": ("Visual Inspection", "Inspección visual"),
    "nav.progress_report": ("Progress Report", "Parte de avance"),
    "nav.site_report": ("Site Report", "Reporte de obra"),
    "app.name": ("Frankenstein Fiscal", "Frankenstein Fiscal"),
    "lang.label": ("Language", "Idioma"),
})
# --- Ghost tips (Req 31): one short line per page, light Halloween wording, no digits ----------
_add({
    "tip.dashboard": (
        "The crypt at a glance: who is alive, who shuffles like a zombie and who has flatlined.",
        "La cripta de un vistazo: quién está vivo, quién arrastra los pies como zombi y quién se fue."),
    "tip.project_upload": (
        "Bring me your schedule and your budget, or load the demo and I will haunt the place for you.",
        "Tráeme tu cronograma y tu presupuesto, o carga la demo y yo embrujo el lugar por ti."),
    "tip.semantic_match": (
        "Each budget line looks for its work package. Weak matches wait here for a human.",
        "Cada partida busca su paquete de trabajo. Los matches débiles esperan aquí a un humano."),
    "tip.evm_control": (
        "The autopsy table: money in, progress out, and a verdict on what drives the variance.",
        "La mesa de autopsias: entra el dinero, sale el avance y hay veredicto sobre la variación."),
    "tip.visual_inspection": (
        "I compare what the photo shows with what the contractor reported. Ghosts spot tall tales.",
        "Comparo lo que muestra la foto con lo que reportó el contratista. Los fantasmas huelen los cuentos."),
    "tip.progress_report": (
        "Report what you see on site and I will recompute the project before the candle burns down.",
        "Reporta lo que ves en obra y recalculo el proyecto antes de que se consuma la vela."),
    "tip.site_report": (
        "The weekly report writes itself from the computed numbers. Download it and send it off.",
        "El reporte semanal se escribe solo con los números calculados. Descárgalo y envíalo."),
})
# --- Shared messages: demo label, errors, empty states ------------------------------------------
_add({
    "demo.label": ("Synthetic demo scenario", "Escenario de demostración sintético"),
    "error.title": ("A ghost tripped over a cable.", "Un fantasma tropezó con un cable."),
    "error.next_step": (
        "Nothing was lost. Reload the page, or load the demo portfolio and try again. "
        "If it keeps happening, check the format of the file you uploaded.",
        "No se perdió nada. Recarga la página, o carga el portafolio demo y vuelve a intentarlo. "
        "Si sigue pasando, revisa el formato del archivo que subiste."),
    "session.expired": (
        "Your session expired and the ghosts swept the data away. "
        "Load the demo portfolio or upload your files again.",
        "Tu sesión expiró y los fantasmas barrieron los datos. "
        "Carga el portafolio demo o sube tus archivos otra vez."),
    "common.go_upload": ("Go to Project Upload", "Ir a Carga de proyecto"),
    "common.all": ("All", "Todos"),
    "common.project": ("Project", "Proyecto"),
    "common.none": ("(none)", "(ninguno)"),
})
# --- Shared vocabulary: states, project types, confidence bands ---------------------------------
_add({
    "state.alive": ("Alive", "Vivo"),
    "state.zombie": ("Zombie", "Zombi"),
    "state.flatline": ("Flatline", "Flatline"),
    "state.undetermined": ("Undetermined", "Indeterminado"),
    "type.pipeline": ("Pipeline", "Ducto"),
    "type.flowline": ("Flowline", "Línea de flujo"),
    "type.compressor_plant": ("Compressor plant", "Planta compresora"),
    "type.separation_battery": ("Separation battery", "Batería de separación"),
    "type.well_pad": ("Well pad", "Planchada de pozo"),
    "band.high": ("High confidence", "Confianza alta"),
    "band.review": ("Review", "Revisar"),
    "band.unmatched": ("Unmatched", "Sin asignar"),
    "band.high_short": ("High", "Alta"),
    "common.load_demo": ("Load demo portfolio", "Cargar portafolio demo"),
    "common.usd_note": ("All amounts in USD.", "Todos los montos en USD."),
})
# --- Project Upload page ---------------------------------------------------------------------------
_add({
    "up.demo_header": ("Demo portfolio", "Portafolio demo"),
    "up.demo_loaded": (
        "{n} synthetic projects loaded. Open the Dashboard to see who is alive.",
        "{n} proyectos sintéticos cargados. Abre el Panel para ver quién sigue vivo."),
    "up.own_header": ("Your own files", "Tus propios archivos"),
    "up.schema_title": ("File schema", "Esquema de archivos"),
    "up.schema_body": (
        "**WBS** (CSV or .xlsx): `project_id`, `wbs_code`, `wbs_name`, `budget`, "
        "`planned_start`, `planned_finish`, `percent_complete`. Optional: `scope_description`. "
        "Dates as `YYYY-MM-DD`.\n\n"
        "**CBS** (unit-price bill of quantities): `project_id`, `code` (`1.`, `1.1`, `1.1.1`), "
        "`description`, `unit`, `quantity`, `unit_price`, `total`. Chapters leave `unit`, "
        "`quantity` and `unit_price` empty.",
        "**WBS** (CSV o .xlsx): `project_id`, `wbs_code`, `wbs_name`, `budget`, "
        "`planned_start`, `planned_finish`, `percent_complete`. Opcional: `scope_description`. "
        "Fechas como `YYYY-MM-DD`.\n\n"
        "**CBS** (presupuesto por precios unitarios): `project_id`, `code` (`1.`, `1.1`, `1.1.1`), "
        "`description`, `unit`, `quantity`, `unit_price`, `total`. Los capítulos dejan vacíos "
        "`unit`, `quantity` y `unit_price`."),
    "up.co_title": ("Change orders and weekly snapshots (optional)",
                    "Órdenes de cambio y snapshots semanales (opcional)"),
    "up.co_body": (
        "**Change orders**: `project_id`, `wbs_code`, `co_id`, `description`, `amount_usd`, "
        "`status` (`approved` or `pending`), `date`. A negative `amount_usd` is a deductive order.\n\n"
        "**Weekly snapshots**: `project_id`, `wbs_code`, `snapshot_date`, `actual_percent` (0 to 100), "
        "`actual_cost_usd` (cumulative). The latest percent must equal the package `percent_complete`. "
        "Stored snapshots are never overwritten.",
        "**Órdenes de cambio**: `project_id`, `wbs_code`, `co_id`, `description`, `amount_usd`, "
        "`status` (`approved` o `pending`), `date`. Un `amount_usd` negativo es una orden deductiva.\n\n"
        "**Snapshots semanales**: `project_id`, `wbs_code`, `snapshot_date`, `actual_percent` (0 a 100), "
        "`actual_cost_usd` (acumulado). El último porcentaje debe ser igual al `percent_complete` del "
        "paquete. Los snapshots guardados nunca se sobrescriben."),
    "up.try_first": (
        "**Want to try an upload first?** Download the synthetic sample files, "
        "then upload them below (WBS first, then CBS).",
        "**¿Quieres probar una carga primero?** Descarga los archivos de ejemplo sintéticos "
        "y súbelos abajo (primero el WBS, luego el CBS)."),
    "up.dl_wbs": ("Download sample WBS file", "Descargar WBS de ejemplo"),
    "up.dl_cbs": ("Download sample CBS file", "Descargar CBS de ejemplo"),
    "up.file_wbs": ("WBS file", "Archivo WBS"),
    "up.file_cbs": ("CBS file", "Archivo CBS"),
    "up.file_co": ("Change orders file (optional)", "Archivo de órdenes de cambio (opcional)"),
    "up.file_snap": ("Weekly snapshots file (optional)", "Archivo de snapshots semanales (opcional)"),
    "up.label_wbs": ("WBS", "WBS"),
    "up.label_cbs": ("CBS", "CBS"),
    "up.label_co": ("change orders", "órdenes de cambio"),
    "up.label_snap": ("weekly snapshots", "snapshots semanales"),
    "up.not_stored": (
        "The {label} file was not stored. Fix these problems and upload it again:",
        "El archivo de {label} no se guardó. Corrige estos problemas y súbelo otra vez:"),
    "up.store_btn": ("Validate and store", "Validar y guardar"),
    "up.nothing": ("Nothing to store yet. Pick a WBS file, a CBS file, or both.",
                   "Aún no hay nada que guardar. Elige un archivo WBS, un CBS, o ambos."),
    "up.wbs_ok": ("WBS stored: {rows} packages in {n} project(s).",
                  "WBS guardado: {rows} paquetes en {n} proyecto(s)."),
    "up.cbs_ok": ("CBS stored: {rows} rows in {n} project(s).",
                  "CBS guardado: {rows} filas en {n} proyecto(s)."),
    "up.co_ok": ("Change orders stored: {rows} in {n} project(s).",
                 "Órdenes de cambio guardadas: {rows} en {n} proyecto(s)."),
    "up.snap_ok": ("Weekly snapshots stored: {rows} in {n} project(s).",
                   "Snapshots semanales guardados: {rows} en {n} proyecto(s)."),
    "up.matching": ("Matching cost items to work packages...",
                    "Asignando partidas a paquetes de trabajo..."),
    "up.matching_key": ("Matching project {key}...", "Asignando el proyecto {key}..."),
    "up.matching_done": ("Done.", "Listo."),
    "up.pending": (
        "The language model could not load, so matching is pending. "
        "Your data is safe. Retry matching from the Semantic Match page.",
        "El modelo de lenguaje no pudo cargar, así que el match queda pendiente. "
        "Tus datos están a salvo. Reintenta el match desde la página Match semántico."),
    "up.no_packages": (
        "Project {pid} has no work packages, so every cost item is unmatched. Upload its WBS file.",
        "El proyecto {pid} no tiene paquetes de trabajo, así que todas sus partidas quedan sin asignar. "
        "Sube su archivo WBS."),
})
# --- Semantic Match page ---------------------------------------------------------------------------
_add({
    "mt.no_matches": (
        "No matches yet. Load the demo portfolio or upload your WBS and CBS on the "
        "Project Upload page, and the ghosts will get to work.",
        "Aún no hay matches. Carga el portafolio demo o sube tu WBS y CBS en la página "
        "Carga de proyecto, y los fantasmas se ponen a trabajar."),
    "mt.acc_title": ("Matcher accuracy on the synthetic demo", "Precisión del matcher en la demo sintética"),
    "mt.acc_items": ("({n} cost items with known ground truth)",
                     "({n} partidas con verdad conocida)"),
    "mt.acc_target": (
        "Top-3 target: {target} for both text compositions. These are the measured figures, not adjusted.",
        "Meta Top-3: {target} para ambas composiciones de texto. Son las cifras medidas, sin ajustar."),
    "mt.acc_scope_title": ("Name plus scope description", "Nombre más descripción de alcance"),
    "mt.acc_scope_help": ("The package text is its name followed by its scope description.",
                          "El texto del paquete es su nombre seguido de su descripción de alcance."),
    "mt.acc_name_title": ("Name only", "Solo nombre"),
    "mt.acc_name_help": ("The package text is its name alone, with no scope description.",
                         "El texto del paquete es solo su nombre, sin descripción de alcance."),
    "mt.top1": ("Top-1 accuracy", "Precisión Top-1"),
    "mt.top3": ("Top-3 accuracy", "Precisión Top-3"),
    "mt.top1_name": ("Top-1 accuracy (name only)", "Precisión Top-1 (solo nombre)"),
    "mt.top3_name": ("Top-3 accuracy (name only)", "Precisión Top-3 (solo nombre)"),
    "mt.meets": ("Top-3 meets the {target} target.", "El Top-3 cumple la meta de {target}."),
    "mt.below": ("Top-3 is below the {target} target.", "El Top-3 está por debajo de la meta de {target}."),
    "mt.band_filter": ("Confidence band", "Banda de confianza"),
    "mt.cost_items": ("Cost items", "Partidas de costo"),
    "mt.no_rows": ("No cost items in these filters. Widen the band filter.",
                   "No hay partidas con estos filtros. Amplía el filtro de banda."),
    "mt.col_project": ("Project", "Proyecto"),
    "mt.col_code": ("Code", "Código"),
    "mt.col_description": ("Description", "Descripción"),
    "mt.col_assigned": ("Assigned package", "Paquete asignado"),
    "mt.col_score": ("Score", "Puntaje"),
    "mt.col_band": ("Band", "Banda"),
    "mt.col_manual": ("Manual", "Manual"),
    "mt.col_top3": ("Top-3 candidates", "Candidatos Top-3"),
    "mt.manual": ("manual", "manual"),
    "mt.unmatched_header": ("Unmatched items", "Partidas sin asignar"),
    "mt.unmatched_help": ("These items stay in the project's actual cost. Assign them by hand below.",
                          "Estas partidas siguen en el costo real del proyecto. Asígnalas a mano abajo."),
    "mt.unmatched_none": ("Nothing unmatched here. The ghosts are satisfied.",
                          "Nada sin asignar aquí. Los fantasmas están satisfechos."),
    "mt.reassign_header": ("Reassign an item", "Reasignar una partida"),
    "mt.reassign_help": (
        "Items in the Review or Unmatched band that nobody has assigned yet come first. "
        "The three best candidates are listed before the other packages of the same project.",
        "Primero van las partidas en banda Revisar o Sin asignar que nadie ha asignado. "
        "Los tres mejores candidatos aparecen antes que los demás paquetes del mismo proyecto."),
    "mt.reassign_item": ("Cost item (Review or Unmatched)", "Partida (Revisar o Sin asignar)"),
    "mt.reassign_pkg": ("Work package of the same project", "Paquete de trabajo del mismo proyecto"),
    "mt.reassign_btn": ("Confirm reassignment", "Confirmar reasignación"),
    "mt.reassign_ok": ("Reassigned. Metrics are recomputed from the stored matches on the next view.",
                       "Reasignada. Las métricas se recalculan con los matches guardados en la próxima vista."),
    "mt.reassign_none": ("Everything in view has high confidence. Nothing to reassign.",
                         "Todo lo visible tiene confianza alta. Nada que reasignar."),
    "mt.retry_header": ("Retry matching", "Reintentar el match"),
    "mt.retry_btn": ("Retry matching for this project", "Reintentar el match de este proyecto"),
    "mt.retry_pending_cache": ("Matching is still pending: the demo cache is missing this project.",
                               "El match sigue pendiente: al caché demo le falta este proyecto."),
    "mt.retry_pending_model": (
        "Matching is still pending: the language model could not load. Try again in a moment.",
        "El match sigue pendiente: el modelo de lenguaje no pudo cargar. Intenta de nuevo en un momento."),
    "mt.retry_ok": ("Matching refreshed. Manual assignments were kept.",
                    "Match actualizado. Se conservaron las asignaciones manuales."),
    "mt.retry_pick": ("Pick a project to retry its matching.",
                      "Elige un proyecto para reintentar su match."),
    "mt.manual_suffix": (" (manual)", " (manual)"),
})
# --- EVM Control page --------------------------------------------------------------------------------
_add({
    "ev.no_projects": (
        "No projects to inspect yet. Load the demo portfolio or upload your WBS and CBS.",
        "Aún no hay proyectos que inspeccionar. Carga el portafolio demo o sube tu WBS y CBS."),
    "ev.status_line": ("Status date {date}", "Fecha de corte {date}"),
    "ev.bac_current": ("BAC (current)", "BAC (vigente)"),
    "ev.split_header": ("Budget: matched and Unmatched", "Presupuesto: asignado y sin asignar"),
    "ev.matched": ("Matched to a package", "Asignado a un paquete"),
    "ev.unmatched": ("Unmatched", "Sin asignar"),
    "ev.bac_original": ("BAC original (WBS total)", "BAC original (total WBS)"),
    "ev.unmatched_note": (
        "Unmatched cost items still count in the project budget. Assign them on the Semantic Match page.",
        "Las partidas sin asignar siguen contando en el presupuesto del proyecto. "
        "Asígnalas en la página Match semántico."),
    "ev.cbs_differs": (
        "The CBS total ({cbs}) differs from the WBS total ({wbs}).",
        "El total del CBS ({cbs}) difiere del total del WBS ({wbs})."),
    "ev.packages_header": ("Work packages", "Paquetes de trabajo"),
    "ev.no_packages": ("This project has no work packages. Upload its WBS file.",
                       "Este proyecto no tiene paquetes de trabajo. Sube su archivo WBS."),
    "ev.col_code": ("Code", "Código"),
    "ev.col_package": ("Package", "Paquete"),
    "ev.col_budget": ("Budget", "Presupuesto"),
    "ev.col_percent": ("% complete", "% avance"),
    "ev.driver": ("**Main variance driver:** {code} {name} (CV {cv}).",
                  "**Principal causa de variación:** {code} {name} (CV {cv})."),
    "ev.diag_header": ("Diagnosis", "Diagnóstico"),
    "ev.regenerate": ("Regenerate", "Regenerar"),
    "ev.regenerate_help": ("Ask the language model for a new diagnosis (uses one live call).",
                           "Pide al modelo de lenguaje un nuevo diagnóstico (usa una llamada en vivo)."),
    "ev.spinner": ("The Fiscal Fantasma is reading the numbers...",
                   "El Fiscal Fantasma está leyendo los números..."),
    "ev.diag_cached": ("Precomputed demo output{who}", "Resultado demo precalculado{who}"),
    "ev.diag_live": (
        "Generated live ({provider} / {model}). Every number was checked against the computed data.",
        "Generado en vivo ({provider} / {model}). Cada número se verificó contra los datos calculados."),
    "ev.diag_template": ("Template diagnosis, built only from the computed values.",
                         "Diagnóstico de plantilla, construido solo con los valores calculados."),
    "ev.calls_left": ("Live calls left in this session: {n}",
                      "Llamadas en vivo restantes en esta sesión: {n}"),
    "ev.scurve_header": ("S-curve", "Curva S"),
    "ev.need_snapshots": (
        "Not enough history for an S-curve yet. Upload a weekly snapshots file "
        "or save progress reports to give the ghost something to plot.",
        "Aún no hay historia suficiente para una curva S. Sube un archivo de snapshots semanales "
        "o guarda partes de avance para darle algo que graficar al fantasma."),
    "ev.co_header": ("Change orders", "Órdenes de cambio"),
    "ev.co_bac_original": ("BAC original", "BAC original"),
    "ev.co_bac_current": ("BAC current", "BAC vigente"),
    "ev.co_approved": ("Approved total", "Total aprobado"),
    "ev.co_pending": ("Pending total", "Total pendiente"),
    "ev.co_note": (
        "Amounts in USD. Approved orders dated after the status date are not yet in effect; "
        "pending orders are not counted.",
        "Montos en USD. Las órdenes aprobadas con fecha posterior a la fecha de corte aún no rigen; "
        "las pendientes no se cuentan."),
    "ev.co_none": ("This project has no change orders, so BAC current equals BAC original.",
                   "Este proyecto no tiene órdenes de cambio, así que el BAC vigente es igual al BAC original."),
    "flag.in_effect": ("in effect", "vigente"),
    "flag.not_yet": ("not yet in effect", "aún no rige"),
    "flag.not_counted": ("not counted", "no se cuenta"),
    "chart.pv": ("PV (planned value)", "PV (valor planificado)"),
    "chart.ev": ("EV (earned value)", "EV (valor ganado)"),
    "chart.ac": ("AC (actual cost)", "AC (costo real)"),
    "chart.bac": ("BAC (current)", "BAC (vigente)"),
    "chart.date": ("Date", "Fecha"),
    "chart.status_date": ("Status date", "Fecha de corte"),
})
# --- Dashboard ---------------------------------------------------------------------------------------
_add({
    "hm.empty": (
        "The crypt is empty. Load the demo portfolio or upload your own WBS and CBS "
        "to wake up some projects.",
        "La cripta está vacía. Carga el portafolio demo o sube tu propio WBS y CBS "
        "para despertar algunos proyectos."),
    "hm.status_date": ("**Status date:** {date}", "**Fecha de corte:** {date}"),
    "hm.status_mixed": (" (projects have different status dates)",
                        " (los proyectos tienen fechas de corte distintas)"),
    "hm.undetermined_note": (
        "{n} project(s) are undetermined: not enough data for CPI or SPI.",
        "{n} proyecto(s) están indeterminados: no hay datos suficientes para CPI o SPI."),
    "hm.table_header": ("Table view", "Vista de tabla"),
    "hm.select_hint": ("Select a row to open the project detail view.",
                       "Selecciona una fila para abrir el detalle del proyecto."),
    "hm.col_project": ("Project", "Proyecto"),
    "hm.col_name": ("Name", "Nombre"),
    "hm.col_type": ("Type", "Tipo"),
    "hm.col_state": ("State", "Estado"),
})
# --- Session profile ------------------------------------------------------------------------------------
_add({
    "profile.title": ("Who is haunting today?", "¿Quién ronda hoy?"),
    "profile.help": (
        "Pick a display name and a role, or skip with one click. No password, no account: "
        "your name and role live only in this browser session.",
        "Elige un nombre y un rol, o sáltalo con un clic. Sin contraseña ni cuenta: "
        "tu nombre y rol viven solo en esta sesión del navegador."),
    "profile.name": ("Display name", "Nombre para mostrar"),
    "profile.role": ("Role", "Rol"),
    "profile.role_placeholder": ("Choose a role", "Elige un rol"),
    "profile.continue": ("Continue", "Continuar"),
    "profile.skip": ("Skip as Guest", "Entrar como invitado"),
    "profile.err_name": (
        "Enter a display name of 1 to 30 characters, or press \"Skip as Guest\".",
        "Escribe un nombre de 1 a 30 caracteres, o pulsa \"Entrar como invitado\"."),
    "profile.err_role": (
        "Choose a role, or press \"Skip as Guest\".",
        "Elige un rol, o pulsa \"Entrar como invitado\"."),
    "profile.welcome": ("Welcome back, {name}", "Bienvenido de nuevo, {name}"),
    "profile.change": ("Change profile", "Cambiar perfil"),
    "role.project_manager": ("Project Manager", "Gerente de proyecto"),
    "role.field_inspector": ("Field Inspector", "Fiscal de campo"),
    "role.cost_controller": ("Cost Controller", "Controlador de costos"),
})
# --- Portfolio board ---------------------------------------------------------------------------------------
_add({
    "board.progress": ("Progress (EV / BAC)", "Avance (EV / BAC)"),
    "board.view": ("View details", "Ver detalle"),
    "board.empty_col": ("Nobody here. The crypt is quiet.", "Nadie por aquí. La cripta está en silencio."),
    "board.undetermined": ("Undetermined", "Indeterminado"),
    "board.undetermined_help": (
        "Not enough data for CPI or SPI yet, so the ghost cannot pick a column.",
        "Aún no hay datos para el CPI o el SPI, así que el fantasma no puede elegir columna."),
})
# --- Footer ---------------------------------------------------------------------------------------------------
_add({
    "footer.built_with": ("Built with Kiro", "Hecho con Kiro"),
    "footer.license": ("License: {name}", "Licencia: {name}"),
})
