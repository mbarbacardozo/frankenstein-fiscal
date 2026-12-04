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
    "welcome", "judges", "dashboard", "project_upload", "semantic_match", "evm_control",
    "visual_inspection", "progress_report", "site_report", "evm_guide", "stitches",
    "deviation_board", "user_guide",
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
    "up.matching_key": ("Matching project {item}...", "Asignando el proyecto {item}..."),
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
    "mt.meets": ("Top-3 meets the {target} target.", "El Top-3 cumple la meta de {target}."),
    "mt.below": ("Top-3 is below the {target} target.", "El Top-3 está por debajo de la meta de {target}."),
    "mt.band_filter": ("Confidence band", "Banda de confianza"),
    "mt.cost_items": ("Cost items", "Partidas de costo"),
    "mt.no_rows": ("No cost items match these filters. Press Clear filters or widen them.",
                   "Ninguna partida coincide con estos filtros. Pulsa Limpiar filtros o amplíalos."),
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
    "footer.built_with": ("Built with Kiro by Montserrat Barba Cardozo", "Hecho con Kiro por Montserrat Barba Cardozo"),
    "footer.license": ("License: {name}", "Licencia: {name}"),
})
# --- Metric tooltips: plain-words explanations (thresholds are filled from the Threshold_Config) -----------
_add({
    "help.bac": (
        "BAC = Budget at Completion: the total budget approved for the project, including approved change "
        "orders up to the status date. It is the money you planned to spend in the end.",
        "BAC = Presupuesto al término: el presupuesto total aprobado del proyecto, con las órdenes de cambio "
        "aprobadas hasta la fecha de corte. Es el dinero que se planeó gastar al final."),
    "help.pv": (
        "PV = Planned Value: how much of the budget should be done by the status date, following the schedule. "
        "If EV is below PV, the work is behind plan.",
        "PV = Valor planificado: cuánto del presupuesto debería estar hecho a la fecha de corte según el "
        "cronograma. Si el EV es menor que el PV, la obra va atrasada."),
    "help.ev": (
        "EV = Earned Value = budget of each package x its physical % complete. It is the value of the work "
        "really done, priced at the budget.",
        "EV = Valor ganado = presupuesto de cada paquete x su % de avance físico. Es el valor del trabajo "
        "realmente hecho, a precio de presupuesto."),
    "help.ac": (
        "AC = Actual Cost: the money already spent, taken from the latest weekly snapshot of each package. "
        "Compare it with EV to see whether the work cost more or less than planned.",
        "AC = Costo real: el dinero ya gastado, tomado del último corte semanal de cada paquete. Compáralo con "
        "el EV para ver si el trabajo costó más o menos de lo planeado."),
    "help.cv": (
        "CV = EV - AC. Negative means the work done cost more than it was worth (over budget); positive means "
        "it cost less.",
        "CV = EV - AC. Negativo significa que el trabajo hecho costó más de lo que valía (sobrecosto); "
        "positivo, que costó menos."),
    "help.sv": (
        "SV = EV - PV. Negative means less work is done than planned (behind schedule); positive means ahead.",
        "SV = EV - PV. Negativo significa que se hizo menos trabajo del planeado (atraso); positivo, que se "
        "va adelantado."),
    "help.cpi": (
        "CPI = EV / AC. Below 1.00 means you are spending more than you are earning; 1.00 is on budget; above "
        "1.00 means you are spending less.",
        "CPI = EV / AC. Menor que 1.00 significa que gastas más de lo que ganas; 1.00 está en presupuesto; "
        "mayor que 1.00, que gastas menos."),
    "help.spi": (
        "SPI = EV / PV. Below 1.00 means the work is behind schedule; 1.00 is on schedule; above 1.00 means "
        "ahead.",
        "SPI = EV / PV. Menor que 1.00 significa que la obra va atrasada; 1.00 va según cronograma; mayor que "
        "1.00, adelantada."),
    "help.eac": (
        "EAC = BAC / CPI: the final cost if the current cost efficiency continues. Above BAC means the project "
        "is heading for an overrun.",
        "EAC = BAC / CPI: el costo final si la eficiencia de costo actual continúa. Si supera al BAC, el "
        "proyecto va hacia un sobrecosto."),
    "help.etc": (
        "ETC = EAC - AC: the money still needed to finish the project at the current efficiency.",
        "ETC = EAC - AC: el dinero que aún falta para terminar el proyecto con la eficiencia actual."),
    "help.vac": (
        "VAC = BAC - EAC. Negative means the project is expected to end over budget by that amount; positive "
        "means under budget.",
        "VAC = BAC - EAC. Negativo significa que se espera terminar sobre el presupuesto por ese monto; "
        "positivo, por debajo."),
    "help.tcpi": (
        "TCPI = (BAC - EV) / (BAC - AC): the CPI you must achieve from now on to finish within BAC. Above 1.00 "
        "means you must be more efficient than so far; well above 1.10 is rarely realistic.",
        "TCPI = (BAC - EV) / (BAC - AC): el CPI que debes lograr de ahora en adelante para terminar dentro del "
        "BAC. Mayor que 1.00 exige ser más eficiente que hasta ahora; muy por encima de 1.10 rara vez es "
        "realista."),
    "help.tcpi_not_achievable": (
        "AC has reached BAC, so no efficiency can bring the project in within the current budget: the BAC-based "
        "TCPI (BAC - EV) / (BAC - AC) would be negative or meaningless. The EAC-based TCPI next to it is shown instead.",
        "El AC ya alcanzó al BAC, así que ninguna eficiencia permite terminar dentro del presupuesto actual: el "
        "TCPI basado en BAC (BAC - EV) / (BAC - AC) sería negativo o sin sentido. Se muestra al lado el TCPI "
        "basado en EAC."),
    "help.tcpi_eac": (
        "TCPI (EAC) = (BAC - EV) / (EAC - AC): the CPI the remaining work must reach to finish at the "
        "estimate at completion (EAC) instead of the BAC. Compare it with the current CPI.",
        "TCPI (EAC) = (BAC - EV) / (EAC - AC): el CPI que debe lograr el trabajo restante para terminar en el "
        "estimado al cierre (EAC) en lugar del BAC. Compáralo con el CPI actual."),
    "ev.tcpi_not_achievable": ("Not achievable within BAC", "No alcanzable dentro del BAC"),
    "ev.tcpi_eac_label": ("TCPI (EAC)", "TCPI (EAC)"),
    "help.bac_original": (
        "BAC original = the WBS budget total before any change order.",
        "BAC original = el total del presupuesto WBS antes de cualquier orden de cambio."),
    "help.matched": (
        "Budget of the cost items assigned to a work package. Their cost counts in that package.",
        "Presupuesto de las partidas asignadas a un paquete de trabajo. Su costo cuenta en ese paquete."),
    "help.unmatched": (
        "Budget of the cost items with no package (match score below the review limit). They still count in "
        "the project total.",
        "Presupuesto de las partidas sin paquete (puntaje bajo el límite de revisión). Igual cuentan en el "
        "total del proyecto."),
    "help.approved": (
        "Sum of approved change orders (a deductive order is negative). It is added to BAC original from its "
        "date.",
        "Suma de las órdenes de cambio aprobadas (una deductiva es negativa). Se suma al BAC original desde "
        "su fecha."),
    "help.pending": (
        "Sum of change orders not approved yet. They do not change BAC until they are approved.",
        "Suma de órdenes de cambio aún no aprobadas. No cambian el BAC hasta que se aprueban."),
    "help.state_alive": (
        "Alive: CPI and SPI are both at least {alive}. Cost and schedule are on track.",
        "Vivo: el CPI y el SPI son ambos de al menos {alive}. Costo y cronograma van según lo planeado."),
    "help.state_zombie": (
        "Zombie: the lower of CPI and SPI is between {zombie} and {alive}. It still moves, but it is slipping; "
        "act before it gets worse.",
        "Zombi: el menor entre CPI y SPI está entre {zombie} y {alive}. Aún se mueve, pero se deteriora; "
        "actúa antes de que empeore."),
    "help.state_flatline": (
        "Flatline: the lower of CPI and SPI is below {zombie}, or EAC is more than {eac} x BAC. The project "
        "needs intervention now.",
        "Flatline: el menor entre CPI y SPI es menor que {zombie}, o el EAC supera {eac} x BAC. El proyecto "
        "necesita intervención ya."),
    "help.state_undetermined": (
        "Undetermined: there is not enough data to compute CPI or SPI (no cost or no plan yet).",
        "Indeterminado: no hay datos suficientes para calcular el CPI o el SPI (aún sin costo o sin plan)."),
    "help.state_column": (
        "State from the lower of CPI and SPI. Alive: both at least {alive}. Zombie: between {zombie} and "
        "{alive}. Flatline: below {zombie}, or EAC above {eac} x BAC.",
        "Estado según el menor entre CPI y SPI. Vivo: ambos de al menos {alive}. Zombi: entre {zombie} y "
        "{alive}. Flatline: menor que {zombie}, o EAC mayor que {eac} x BAC."),
    "help.band_high": (
        "High confidence: score {high} or more. The match is accepted automatically.",
        "Confianza alta: puntaje de {high} o más. La asignación se acepta automáticamente."),
    "help.band_review": (
        "Review: score from {review} to {high}. The match is probably right, but a person should check it.",
        "Revisar: puntaje de {review} a {high}. Probablemente es correcta, pero una persona debe revisarla."),
    "help.band_unmatched": (
        "Unmatched: score below {review}. The ghost does not trust the match, so assign a package by hand. "
        "The cost still counts in the project total.",
        "Sin asignar: puntaje menor que {review}. El fantasma no confía en la asignación; asigna un paquete a "
        "mano. El costo igual cuenta en el total del proyecto."),
    "help.band_column": (
        "Confidence band of the match score. High: {high} or more. Review: {review} to {high}. Unmatched: "
        "below {review}.",
        "Banda de confianza del puntaje. Alta: {high} o más. Revisar: {review} a {high}. Sin asignar: menor "
        "que {review}."),
    "help.top1": (
        "Top-1 accuracy: share of cost items whose first suggested package is the correct one.",
        "Precisión Top-1: porcentaje de partidas cuyo primer paquete sugerido es el correcto."),
    "help.top3": (
        "Top-3 accuracy: share of cost items whose correct package is among the 3 best suggestions. The "
        "target is {target}.",
        "Precisión Top-3: porcentaje de partidas cuyo paquete correcto está entre las 3 mejores sugerencias. "
        "La meta es {target}."),
    "help.top3_column": (
        "Top-3: the 3 best package candidates for this item, with their scores. If the first one is wrong, "
        "pick another from this list.",
        "Top-3: los 3 mejores paquetes candidatos para esta partida, con sus puntajes. Si el primero es "
        "incorrecto, elige otro de esta lista."),
    "help.score_column": (
        "Cosine similarity between the item text and the package text, from 0 to 1. Higher means a closer "
        "meaning.",
        "Similitud coseno entre el texto de la partida y el del paquete, de 0 a 1. Más alto significa un "
        "significado más cercano."),
    "help.full_value": ("Full value: {value}", "Valor completo: {value}"),
})
# --- Page 4: visual inspection --------------------------------------------------------------------------
_add({
    "vi.no_projects": ("No projects yet. Load the demo portfolio or upload your files first.",
                       "Aún no hay proyectos. Carga el portafolio demo o sube tus archivos primero."),
    "vi.no_packages": ("This project has no work packages. Upload its WBS file.",
                       "Este proyecto no tiene paquetes de trabajo. Sube su archivo WBS."),
    "vi.package": ("Work package", "Paquete de trabajo"),
    "vi.source": ("Photo source", "Origen de la foto"),
    "vi.source_demo": ("Demo photo", "Foto demo"),
    "vi.source_upload": ("Upload a photo", "Subir una foto"),
    "vi.no_demo_photo": ("This package has no demo photo. Upload one or pick another package.",
                         "Este paquete no tiene foto demo. Sube una o elige otro paquete."),
    "vi.upload": ("Field photo (JPG or PNG)", "Foto de campo (JPG o PNG)"),
    "vi.analyze": ("Analyze photo", "Analizar foto"),
    "vi.live": ("Run a live check instead of the saved result (uses one live call)",
                "Hacer una revisión en vivo en vez del resultado guardado (usa una llamada en vivo)"),
    "vi.spinner": ("The Fiscal Fantasma is squinting at the photo...",
                   "El Fiscal Fantasma entrecierra los ojos frente a la foto..."),
    "vi.reported": ("Reported progress", "Avance reportado"),
    "vi.visible_ai": ("Visible progress (AI)", "Avance visible (IA)"),
    "vi.visible_truth": ("Visible progress (human expert)", "Avance visible (experto humano)"),
    "vi.difference": ("Reported minus visible", "Reportado menos visible"),
    "vi.points": ("{n} pts", "{n} pts"),
    "vi.discrepancy": ("Discrepancy: the photo shows more than {margin} points less progress than reported.",
                       "Discrepancia: la foto muestra más de {margin} puntos menos de avance que el reportado."),
    "vi.consistent": ("No discrepancy: the photo is within {margin} points of the reported progress.",
                      "Sin discrepancia: la foto está dentro de {margin} puntos del avance reportado."),
    "vi.evidence": ("A photo check is evidence, not a replacement for the reported progress. It never "
                    "changes the percent complete or any cost.",
                    "La revisión de una foto es evidencia, no reemplaza el avance reportado. Nunca cambia "
                    "el porcentaje de avance ni ningún costo."),
    "vi.model": ("Checked by {provider} / {model} ({source})", "Revisado por {provider} / {model} ({source})"),
    "vi.src_cache": ("saved demo result", "resultado demo guardado"),
    "vi.src_llm": ("live call", "llamada en vivo"),
    "vi.description": ("What the model sees: {text}", "Lo que ve el modelo: {text}"),
    "vi.en_label": ("(EN)", "(EN)"),
    "vi.truth_note": ("The human expert value is shown for comparison only; the discrepancy uses the AI value.",
                      "El valor del experto humano se muestra solo para comparar; la discrepancia usa el "
                      "valor de la IA."),
    "vi.history": ("Checks of this package", "Revisiones de este paquete"),
    "vi.history_none": ("No checks yet for this package. Press Analyze photo.",
                        "Aún no hay revisiones de este paquete. Pulsa Analizar foto."),
    "vi.col_reported": ("Reported %", "% reportado"),
    "vi.col_visible": ("Visible % (AI)", "% visible (IA)"),
    "vi.col_flag": ("Discrepancy", "Discrepancia"),
    "vi.col_status": ("Status", "Estado"),
    "vi.col_source": ("Source", "Origen"),
    "vi.col_description": ("Description", "Descripción"),
    "vi.pending": ("Pending retry", "Pendiente de reintento"),
    "vi.done": ("Done", "Listo"),
    "vi.yes": ("Yes", "Sí"),
    "vi.no": ("No", "No"),
    "vi.msg_unsupported": ("This photo format is not supported. Upload a JPG or PNG file and try again.",
                           "Este formato de foto no es compatible. Sube un archivo JPG o PNG e inténtalo de nuevo."),
    "vi.msg_retry": ("The photo check did not give a usable result. The photo is kept; try again in a moment.",
                     "La revisión no dio un resultado utilizable. La foto se conserva; inténtalo de nuevo en un momento."),
    "vi.msg_failed": ("The photo check service did not answer. The photo is kept; retry the check later.",
                      "El servicio de revisión no respondió. La foto se conserva; reintenta la revisión más tarde."),
    "vi.msg_rate_limit": ("The live call limit for this session was reached. The photo is kept; retry in a new session.",
                          "Se alcanzó el límite de llamadas en vivo de esta sesión. La foto se conserva; reintenta en una sesión nueva."),
    "vi.msg_no_credentials": ("Live photo checks need LLM credentials. The photo is kept; demo photos use the saved result.",
                              "Las revisiones en vivo necesitan credenciales del LLM. La foto se conserva; las fotos demo usan el resultado guardado."),
    "vi.msg_missing": ("The saved check for this demo photo is missing. Run "
                       "`python scripts/generate_output_cache.py --section photo_checks` or tick the live check.",
                       "Falta la revisión guardada de esta foto demo. Ejecuta "
                       "`python scripts/generate_output_cache.py --section photo_checks` o marca la revisión en vivo."),
    "vi.calls_left": ("Live calls left in this session: {n}", "Llamadas en vivo restantes en esta sesión: {n}"),
})
_add({
    "ev.photo_evidence": (
        "Photo evidence, package {code}: reported {reported}, visible in the photo {visible}. The diagnosis cites this gap.",
        "Evidencia fotográfica, paquete {code}: reportado {reported}, visible en la foto {visible}. El diagnóstico cita esta brecha."),
})
# --- Page 5: progress report ------------------------------------------------------------------------------
_add({
    "pr.no_projects": ("No projects yet. Load the demo portfolio or upload your files first.",
                       "Aún no hay proyectos. Carga el portafolio demo o sube tus archivos primero."),
    "pr.no_packages": ("This project has no work packages. Upload its WBS file.",
                       "Este proyecto no tiene paquetes de trabajo. Sube su archivo WBS."),
    "pr.form_header": ("New progress report", "Nuevo parte de avance"),
    "pr.package": ("Work package", "Paquete de trabajo"),
    "pr.current": ("Current progress of this package: {percent}. Latest snapshot of the project: {latest}.",
                   "Avance actual de este paquete: {percent}. Último corte del proyecto: {latest}."),
    "pr.no_snapshot": ("none", "ninguno"),
    "pr.date": ("Report date", "Fecha del parte"),
    "pr.percent": ("Percent complete (0 to 100)", "Porcentaje de avance (0 a 100)"),
    "pr.comment": ("Comment", "Comentario"),
    "pr.comment_help": ("Required when the percent goes down: explain why.",
                        "Obligatorio si el porcentaje baja: explica por qué."),
    "pr.photo": ("Photo (optional, JPG or PNG)", "Foto (opcional, JPG o PNG)"),
    "pr.save": ("Save report", "Guardar parte"),
    "pr.f_date": ("report date", "fecha del parte"),
    "pr.f_project": ("project", "proyecto"),
    "pr.f_work_package": ("work package", "paquete de trabajo"),
    "pr.f_percent": ("percent complete", "porcentaje de avance"),
    "pr.f_comment": ("comment", "comentario"),
    "pr.err_required": ("The field {field} is required. Fill it in and save again.",
                        "El campo {field} es obligatorio. Complétalo y guarda de nuevo."),
    "pr.err_range": ("The field {field} must be a number from 0 to 100. Correct it and save again.",
                     "El campo {field} debe ser un número de 0 a 100. Corrígelo y guarda de nuevo."),
    "pr.err_comment": ("The percent is lower than the current one. Add a comment that explains the decrease.",
                       "El porcentaje es menor que el actual. Agrega un comentario que explique la baja."),
    "pr.err_date": ("The report date {date} is on or before the latest snapshot date of this project "
                    "({latest}). Choose a date after {latest}.",
                    "La fecha del parte {date} es igual o anterior al último corte del proyecto "
                    "({latest}). Elige una fecha posterior a {latest}."),
    "pr.saved": ("Report saved. The package is now at {percent}.",
                 "Parte guardado. El paquete ahora está en {percent}."),
    "pr.new_state": ("New project state: {state}", "Nuevo estado del proyecto: {state}"),
    "pr.photo_ok": ("Photo check: visible progress {visible} against {reported} reported.",
                    "Revisión de la foto: avance visible {visible} frente a {reported} reportado."),
    "pr.photo_flag": ("The photo shows more than {margin} points less progress than reported (discrepancy).",
                      "La foto muestra más de {margin} puntos menos de avance que el reportado (discrepancia)."),
    "pr.photo_pending": ("The report is saved, but the photo check is pending. The photo is kept; "
                         "retry the check from Visual Inspection.",
                         "El parte está guardado, pero la revisión de la foto quedó pendiente. La foto se "
                         "conserva; reintenta la revisión desde Inspección visual."),
    "pr.history": ("Report history", "Historial de partes"),
    "pr.history_none": ("No reports for this selection yet. Save the first one above.",
                        "Aún no hay partes para esta selección. Guarda el primero arriba."),
    "pr.history_note": ("History is append-only: reports cannot be edited or deleted.",
                        "El historial solo se agrega: los partes no se pueden editar ni borrar."),
    "pr.col_date": ("Date", "Fecha"),
    "pr.col_project": ("Project", "Proyecto"),
    "pr.col_package": ("Work package", "Paquete"),
    "pr.col_percent": ("% complete", "% avance"),
    "pr.col_comment": ("Comment", "Comentario"),
    "pr.col_by": ("Reported by", "Reportado por"),
    "pr.col_photo": ("Photo check", "Revisión de foto"),
    "pr.photo_none": ("no photo", "sin foto"),
    "pr.photo_pending_short": ("pending", "pendiente"),
    "pr.photo_flag_short": ("{visible} visible, discrepancy", "{visible} visible, discrepancia"),
    "pr.photo_clear_short": ("{visible} visible", "{visible} visible"),
})
# --- Page 6: site report --------------------------------------------------------------------------------
_add({
    "sr.no_projects": ("No projects yet. Load the demo portfolio or upload your files first.",
                       "Aún no hay proyectos. Carga el portafolio demo o sube tus archivos primero."),
    "sr.period_end": ("Last day of the 7-day period", "Último día del periodo de 7 días"),
    "sr.period_help": ("The period is the 7 days ending on this date. The metrics are always taken at the "
                       "project's status date.",
                       "El periodo son los 7 días que terminan en esta fecha. Las métricas siempre se toman en "
                       "la fecha de corte del proyecto."),
    "sr.generate": ("Generate report", "Generar reporte"),
    "sr.regenerate": ("Regenerate with the model (uses one live call)",
                      "Regenerar con el modelo (usa una llamada en vivo)"),
    "sr.spinner": ("The Fiscal Fantasma is writing the report...", "El Fiscal Fantasma está escribiendo el reporte..."),
    "sr.hint": ("Press Generate report to see the weekly report of this project.",
                "Pulsa Generar reporte para ver el reporte semanal de este proyecto."),
    "sr.src_cache": ("Precomputed demo report{who}", "Reporte demo precalculado{who}"),
    "sr.src_llm": ("Written by {provider} / {model}", "Escrito por {provider} / {model}"),
    "sr.src_template": ("Template report, built only from the computed values.",
                        "Reporte de plantilla, construido solo con los valores calculados."),
    "sr.download_md": ("Download Markdown", "Descargar Markdown"),
    "sr.download_html": ("Download HTML", "Descargar HTML"),
    "sr.calls_left": ("Live calls left in this session: {n}", "Llamadas en vivo restantes en esta sesión: {n}"),
})
# --- Progress chart views and the "Ask Fiscal Fantasma" glossary (Req 32, 33) -----------------------------
_add({
    "chart.header": ("Project progress", "Avance del proyecto"),
    "chart.view_label": ("Chart view", "Vista del gráfico"),
    "chart.view_physical": ("Physical progress (%)", "Avance físico (%)"),
    "chart.view_cost": ("Cost performance (USD)", "Desempeño de costo (USD)"),
    "chart.view_physical_help": (
        "Compares planned progress with actual progress, both as a percent of the current budget (BAC). "
        "Planned % = PV / BAC. Actual % = EV / BAC. Money spent (AC) is not progress and is not shown here.",
        "Compara el avance planificado con el avance real, ambos como porcentaje del presupuesto vigente "
        "(BAC). Planificado % = PV / BAC. Real % = EV / BAC. El dinero gastado (AC) no es avance y no se "
        "muestra aquí."),
    "chart.view_cost_help": (
        "Compares, in USD, what was planned to be done (PV), what was earned by the work done (EV) and what "
        "it actually cost (AC). EV below AC means a cost overrun; EV below PV means a delay.",
        "Compara, en USD, lo planificado (PV), lo ganado por el trabajo hecho (EV) y lo que realmente "
        "costó (AC). EV menor que AC indica sobrecosto; EV menor que PV indica atraso."),
    "chart.planned_pct": ("Planned %", "Planificado %"),
    "chart.actual_pct": ("Actual %", "Real %"),
    "chart.pct_axis": ("Progress (% of BAC)", "Avance (% del BAC)"),
    "chart.physical_caption": (
        "Physical progress weighted by budget (EV/BAC), per PMI EVM practice",
        "Avance físico ponderado por presupuesto (EV/BAC), según la práctica EVM del PMI"),
    "chart.gap_ahead": ("ahead by {pts} pts", "adelantado por {pts} pts"),
    "chart.gap_behind": ("behind by {pts} pts", "atrasado por {pts} pts"),
    "chart.gap_on_plan": ("on plan", "según plan"),
    "chart.gap_prefix": ("Status date", "Fecha de corte"),
    "chart.reports": ("Field reports", "Partes de campo"),
    "chart.co_caption": (
        "Dashed vertical lines mark approved change orders in effect. Pending orders are not drawn.",
        "Las líneas verticales punteadas marcan las órdenes de cambio aprobadas y vigentes. Las pendientes no se dibujan."),
    "chart.report_title": ("Field report {date}", "Parte de campo {date}"),
    "chart.report_package": ("Package {code}: reported {percent}", "Paquete {code}: reportado {percent}"),
    "chart.report_comment": ("Comment: {comment}", "Comentario: {comment}"),
    "chart.report_photo_ok": ("Photo check: visible {visible}, consistent with the report",
                              "Revisión de foto: visible {visible}, coherente con el parte"),
    "chart.report_photo_flag": ("Photo check: DISCREPANCY, visible {visible} against {reported} reported",
                                "Revisión de foto: DISCREPANCIA, visible {visible} frente a {reported} reportado"),
    "chart.report_photo_pending": ("Photo check: pending", "Revisión de foto: pendiente"),
    "help.s_curve": (
        "S-curve: the cumulative plan, earned value and cost over time. It is S-shaped because work starts "
        "slow, speeds up in the middle and slows at the end. Where EV or AC drifts from PV, the project is "
        "off plan.",
        "Curva S: el plan, el valor ganado y el costo acumulados en el tiempo. Tiene forma de S porque el "
        "trabajo arranca lento, acelera en el medio y baja al final. Donde EV o AC se separan de PV, el "
        "proyecto se aleja del plan."),
    "help.physical_progress": (
        "Physical progress: how much of the work is done, weighted by budget. Planned % = PV / BAC and "
        "Actual % = EV / BAC. Actual below Planned means the project is behind schedule.",
        "Avance físico: cuánto del trabajo está hecho, ponderado por presupuesto. Planificado % = PV / BAC "
        "y Real % = EV / BAC. Real menor que Planificado significa atraso."),
    "help.panel_title": ("Ask Fiscal Fantasma", "Pregunta a Fiscal Fantasma"),
    "help.panel_intro": ("Pick a term and I will explain it in plain words.",
                         "Elige un término y te lo explico en palabras simples."),
    "help.panel_term": ("Term", "Término"),
    "gl.bac": ("BAC", "BAC"),
    "gl.pv": ("PV", "PV"),
    "gl.ev": ("EV", "EV"),
    "gl.ac": ("AC", "AC"),
    "gl.cv": ("CV", "CV"),
    "gl.sv": ("SV", "SV"),
    "gl.cpi": ("CPI", "CPI"),
    "gl.spi": ("SPI", "SPI"),
    "gl.eac": ("EAC", "EAC"),
    "gl.etc": ("ETC", "ETC"),
    "gl.vac": ("VAC", "VAC"),
    "gl.tcpi": ("TCPI", "TCPI"),
    "gl.s_curve": ("S-curve", "Curva S"),
    "gl.physical_progress": ("Physical progress", "Avance físico"),
    "gl.state_alive": ("Alive", "Vivo"),
    "gl.state_zombie": ("Zombie", "Zombi"),
    "gl.state_flatline": ("Flatline", "Flatline"),
    "gl.band_column": ("Confidence bands", "Bandas de confianza"),
    "gl.top3_column": ("Top-3 candidates", "Candidatos Top-3"),
    "gl.top3": ("Top-3 accuracy", "Precisión Top-3"),
})
_add({
    "alert.title": ("Variance alert", "Alerta de variación"),
    "alert.summary_title": ("Variance alerts", "Alertas de variación"),
    "alert.level_on_track": ("On track", "En curso"),
    "alert.level_watch": ("Watch", "Vigilar"),
    "alert.level_critical": ("Critical", "Crítico"),
    "alert.level_verify": ("Verify progress", "Verificar avance"),
    "alert.level_undetermined": ("Undetermined", "Indeterminado"),
    "alert.gap_line": (
        "Planned {planned}% · Actual {actual}% · gap {gap} pts",
        "Planificado {planned}% · Real {actual}% · brecha {gap} pts"),
    "alert.reason_gap_critical": (
        "Actual is {gap} pts behind plan (Critical from {limit} pts).",
        "El real va {gap} pts por debajo del plan (Crítico desde {limit} pts)."),
    "alert.reason_gap_watch": (
        "Actual is {gap} pts behind plan (Watch from {limit} pts).",
        "El real va {gap} pts por debajo del plan (Vigilar desde {limit} pts)."),
    "alert.reason_index_critical": (
        "{metric} {value} is below {limit} (Critical).",
        "{metric} {value} está por debajo de {limit} (Crítico)."),
    "alert.reason_index_watch": (
        "{metric} {value} is below {limit} (Watch).",
        "{metric} {value} está por debajo de {limit} (Vigilar)."),
    "alert.reason_eac_critical": (
        "EAC is {ratio}x BAC, above the {limit}x limit.",
        "El EAC es {ratio}x el BAC, por encima del límite de {limit}x."),
    "alert.reason_ahead": (
        "Actual is {gap} pts ahead of plan (verify from {limit} pts).",
        "El real va {gap} pts por encima del plan (verificar desde {limit} pts)."),
    "alert.action_watch": (
        "Investigate the cause and prepare a recovery plan (corrective action).",
        "Investiga la causa y prepara un plan de recuperación (acción correctiva)."),
    "alert.action_critical": (
        "Consider a change request (re-baseline or additional budget) through integrated change control.",
        "Considera una solicitud de cambio (nueva línea base o presupuesto adicional) mediante el control "
        "integrado de cambios."),
    "alert.action_verify": (
        "Verify that reported progress is not overstated.",
        "Verifica que el avance reportado no esté sobrestimado."),
    "alert.open_inspection": ("Open Visual Inspection", "Abrir Inspección visual"),
    "alert.thresholds_note": (
        "These are this app's control thresholds (configurable in src/config.py), not values mandated by PMI. "
        "Watch: behind plan by {watch} pts or more, or CPI/SPI below {widx}. "
        "Critical: behind plan by {crit} pts or more, CPI/SPI below {cidx}, or EAC above {eac_limit}x BAC. "
        "Verify: ahead of plan by {ahead} pts or more. They match the Alive / Zombie / Flatline rules.",
        "Son los umbrales de control de esta app (configurables en src/config.py), no valores impuestos por el "
        "PMI. Vigilar: atraso de {watch} pts o más, o CPI/SPI por debajo de {widx}. "
        "Crítico: atraso de {crit} pts o más, CPI/SPI por debajo de {cidx}, o EAC por encima de {eac_limit}x el BAC. "
        "Verificar: adelanto de {ahead} pts o más. Son coherentes con las reglas Vivo / Zombi / Flatline."),
    "alert.none_attention": (
        "No project needs attention. Every project is on track.",
        "Ningún proyecto requiere atención. Todos van en curso."),
    "alert.col_alert": ("Alert", "Alerta"),
    "alert.col_gap": ("Gap (pts)", "Brecha (pts)"),
    "alert.col_why": ("Why", "Motivo"),
    "alert.help_level": (
        "Variance alert: compares planned % and actual % at the status date, plus CPI, SPI and EAC vs BAC.",
        "Alerta de variación: compara el % planificado y el % real a la fecha de corte, más CPI, SPI y EAC vs BAC."),
})
_add({
    "kpi.projects": ("Projects", "Proyectos"),
    "kpi.projects_help": ("Number of projects in the portfolio.", "Número de proyectos en el portafolio."),
    "kpi.critical": ("Critical alerts", "Alertas críticas"),
    "kpi.critical_help": (
        "Projects whose variance alert is Critical: far behind plan, CPI/SPI below the critical limit, or EAC "
        "well above BAC.",
        "Proyectos con alerta de variación Crítica: muy atrasados, CPI/SPI bajo el límite crítico o EAC muy por "
        "encima del BAC."),
    "kpi.bac": ("Portfolio BAC", "BAC del portafolio"),
    "kpi.bac_help": (
        "Sum of the current budget (BAC with approved change orders) of all projects, in USD. Full value: {value}.",
        "Suma del presupuesto vigente (BAC con órdenes de cambio aprobadas) de todos los proyectos, en USD. "
        "Valor completo: {value}."),
})
_add({
    "nav.welcome": ("Welcome", "Bienvenida"),
    "nav.evm_guide": ("EVM Guide", "Guía EVM"),
    "tip.welcome": (
        "Welcome to the crypt. Every door in the menu is open, no password needed.",
        "Bienvenido a la cripta. Todas las puertas del menú están abiertas, sin contraseña."),
    "tip.evm_guide": (
        "Every term in plain words, with a worked example from one of our own projects.",
        "Cada término en palabras simples, con un ejemplo resuelto de uno de nuestros proyectos."),
    # --- Welcome page ---
    "welcome.tagline": (
        "AI project control for oil and gas capital projects",
        "Control de proyectos con IA para proyectos de capital de petróleo y gas"),
    "welcome.subtitle": (
        "Upload a schedule and a budget. Frankenstein Fiscal matches them, measures earned value, checks field "
        "photos and tells you which projects are dying and what to do about it.",
        "Carga un cronograma y un presupuesto. Frankenstein Fiscal los cruza, mide el valor ganado, revisa las "
        "fotos de campo y te dice qué proyectos se están muriendo y qué hacer."),
    "welcome.enter_title": ("Enter the haunted portfolio", "Entra al portafolio embrujado"),
    "welcome.enter_text": (
        "Explore ten synthetic projects, from healthy to flatlined. The menu on the left is open at any time.",
        "Explora diez proyectos sintéticos, de sanos a sin pulso. El menú de la izquierda está abierto siempre."),
    "welcome.start_demo": ("Start demo", "Iniciar demo"),
    "welcome.note": ("Synthetic data only. No account needed.", "Solo datos sintéticos. No se necesita cuenta."),
    "welcome.modules_title": ("Six modules, one data store", "Seis módulos, un solo almacén de datos"),
    "welcome.open": ("Open", "Abrir"),
    "welcome.mod_project_upload": (
        "Upload your WBS schedule and CBS budget, or load the synthetic portfolio.",
        "Carga tu cronograma WBS y tu presupuesto CBS, o el portafolio sintético."),
    "welcome.mod_semantic_match": (
        "Matches each cost item to a work package and shows how sure it is.",
        "Asigna cada partida a un paquete de trabajo y muestra qué tan segura está."),
    "welcome.mod_evm_control": (
        "Earned value metrics, variance alerts and S-curves for every project.",
        "Métricas de valor ganado, alertas de variación y curvas S de cada proyecto."),
    "welcome.mod_visual_inspection": (
        "Compares field photos with reported progress and flags the gaps.",
        "Compara las fotos de campo con el avance reportado y marca las brechas."),
    "welcome.mod_progress_report": (
        "Field form to report progress with a photo. The numbers update at once.",
        "Formulario de campo para reportar avance con foto. Los números se actualizan al instante."),
    "welcome.mod_site_report": (
        "Writes the weekly site report from the computed numbers.",
        "Escribe el reporte semanal de obra con los números calculados."),
    # --- Floating Fiscal Fantasma ---
    "mascot.open": ("Ask Fiscal Fantasma", "Pregunta a Fiscal Fantasma"),
    "mascot.read_more": ("Read more in the EVM Guide", "Leer más en la Guía EVM"),
    "mascot.tip.welcome": (
        "Psst. Press Start demo, or pick any door in the menu. Nothing here is locked.",
        "Psst. Pulsa Iniciar demo o elige cualquier puerta del menú. Aquí nada está bajo llave."),
    "mascot.tip.dashboard": (
        "A project marked Critical needs a decision. Open it and read the alert.",
        "Un proyecto en Crítico necesita una decisión. Ábrelo y lee la alerta."),
    "mascot.tip.project_upload": (
        "No files yet? Load the demo portfolio and I will do the rest.",
        "¿Sin archivos aún? Carga el portafolio demo y yo hago el resto."),
    "mascot.tip.semantic_match": (
        "Scores between 0.40 and 0.65 are normal. That is why a human can reassign any match.",
        "Puntajes entre 0.40 y 0.65 son normales. Por eso una persona puede reasignar cualquier match."),
    "mascot.tip.evm_control": (
        "CPI below 1.00 means the project spends more than it earns.",
        "Un CPI menor que 1.00 significa que el proyecto gasta más de lo que gana."),
    "mascot.tip.visual_inspection": (
        "P03 reports 80%... but the photo shows about 5%. Haunted?",
        "P03 reporta 80%... pero la foto muestra cerca de 5%. ¿Embrujado?"),
    "mascot.tip.visual_inspection_generic": (
        "A photo is evidence, not proof. If it shows far less than reported, ask why.",
        "Una foto es evidencia, no prueba. Si muestra mucho menos de lo reportado, pregunta por qué."),
    "mascot.tip.progress_report": (
        "Progress cannot go down without a comment. Ghosts like a paper trail.",
        "El avance no puede bajar sin un comentario. A los fantasmas les gusta el rastro en papel."),
    "mascot.tip.site_report": (
        "I only write the words. Every number comes from the computed data.",
        "Yo solo escribo las palabras. Cada número viene de los datos calculados."),
    "mascot.tip.evm_guide": (
        "Stuck on a term? Open it here, the example uses a real project of this demo.",
        "¿Un término te traba? Ábrelo aquí, el ejemplo usa un proyecto real de esta demo."),
})
_add({
    "guide.intro": (
        "Every term the app uses, in plain words. Each example uses {project}, one of the synthetic demo "
        "projects, with the figures the app itself calculates for {date}. Amounts are in USD, rounded to "
        "whole dollars.",
        "Cada término que usa la app, en palabras simples. Cada ejemplo usa {project}, uno de los proyectos "
        "sintéticos de la demo, con las cifras que calcula la propia app para {date}. Los montos están en USD, "
        "redondeados a dólares enteros."),
    "guide.label_formula": ("Formula", "Fórmula"),
    "guide.label_read": ("How to read it", "Cómo leerlo"),
    "guide.label_example": ("Worked example", "Ejemplo resuelto"),
    "guide.word_under_budget": ("under budget", "bajo el presupuesto"),
    "guide.word_over_budget": ("over budget", "sobre el presupuesto"),
    "guide.word_on_budget": ("exactly on budget", "justo en el presupuesto"),
    "guide.word_ahead": ("ahead of schedule", "adelantado"),
    "guide.word_behind": ("behind schedule", "atrasado"),
    "guide.word_on_plan": ("exactly on schedule", "justo en el plan"),
    "guide.refs_title": ("Official references", "Referencias oficiales"),
    "guide.refs_note": (
        "This guide is written in our own words. For the formal definitions, see:",
        "Esta guía está escrita con nuestras propias palabras. Para las definiciones formales, consulta:"),
    "guide.ref_pmi": (
        "PMI, The Standard for Earned Value Management",
        "PMI, The Standard for Earned Value Management"),
    "guide.ref_gao_cost": (
        "U.S. GAO, Cost Estimating and Assessment Guide (GAO-20-195G)",
        "U.S. GAO, Cost Estimating and Assessment Guide (GAO-20-195G)"),
    "guide.ref_gao_schedule": (
        "U.S. GAO, Schedule Assessment Guide (GAO-16-89G)",
        "U.S. GAO, Schedule Assessment Guide (GAO-16-89G)"),
    "guide.read_more": ("Read more in the EVM Guide", "Leer más en la Guía EVM"),
    # --- BAC ---
    "guide.bac.title": ("BAC: budget at completion", "BAC: presupuesto al término"),
    "guide.bac.def": (
        "The total money planned for the project once all the work is finished. When change orders are "
        "approved they are added, so BAC is always the budget that is in force today.",
        "El dinero total planificado para el proyecto cuando todo el trabajo esté terminado. Las órdenes de "
        "cambio aprobadas se suman, así que el BAC es siempre el presupuesto vigente hoy."),
    "guide.bac.formula": (
        "BAC = original budget + approved change orders",
        "BAC = presupuesto original + órdenes de cambio aprobadas"),
    "guide.bac.read": (
        "It is the yardstick for everything else. When it changes, the planned and actual percentages change "
        "with it.",
        "Es la vara con la que se mide todo lo demás. Cuando cambia, también cambian los porcentajes "
        "planificado y real."),
    "guide.bac.example": (
        "{project} has a BAC of USD {bac}. Its original budget was USD {bac_original}.",
        "{project} tiene un BAC de USD {bac}. Su presupuesto original fue de USD {bac_original}."),
    # --- PV ---
    "guide.pv.title": ("PV: planned value", "PV: valor planificado"),
    "guide.pv.def": (
        "The part of the budget that, according to the schedule, should be finished by the status date.",
        "La parte del presupuesto que, según el cronograma, debería estar terminada a la fecha de corte."),
    "guide.pv.formula": (
        "PV = sum over packages of (budget x planned % complete on the status date)",
        "PV = suma de los paquetes de (presupuesto x % planificado a la fecha de corte)"),
    "guide.pv.read": (
        "Compare it with EV. If EV is lower than PV, less work is done than the schedule asked for.",
        "Compáralo con el EV. Si el EV es menor que el PV, hay menos trabajo hecho del que pedía el "
        "cronograma."),
    "guide.pv.example": (
        "On {date} the schedule of {project} calls for USD {pv} of work. That is {planned_pct}% of its BAC.",
        "A la fecha {date} el cronograma de {project} pide USD {pv} de trabajo. Eso es {planned_pct}% de su "
        "BAC."),
    # --- EV ---
    "guide.ev.title": ("EV: earned value", "EV: valor ganado"),
    "guide.ev.def": (
        "The budget value of the work that is really finished, whatever it cost to do it.",
        "El valor presupuestado del trabajo realmente terminado, sin importar cuánto costó hacerlo."),
    "guide.ev.formula": (
        "EV = sum over packages of (budget x physical % complete)",
        "EV = suma de los paquetes de (presupuesto x % de avance físico)"),
    "guide.ev.read": (
        "It is progress expressed in money, so it can be added up across packages of different size.",
        "Es el avance expresado en dinero, así que se puede sumar entre paquetes de distinto tamaño."),
    "guide.ev.example": (
        "The packages of {project} are {actual_pct}% done on average, weighted by budget. So its EV is "
        "USD {ev}.",
        "Los paquetes de {project} están hechos en {actual_pct}% en promedio, ponderado por presupuesto. "
        "Su EV es USD {ev}."),
    # --- AC ---
    "guide.ac.title": ("AC: actual cost", "AC: costo real"),
    "guide.ac.def": (
        "What has really been spent so far on the work.",
        "Lo que realmente se ha gastado hasta ahora en el trabajo."),
    "guide.ac.formula": (
        "AC = sum of the actual costs reported up to the status date",
        "AC = suma de los costos reales reportados hasta la fecha de corte"),
    "guide.ac.read": (
        "Spending alone says nothing about progress. Always read AC next to EV.",
        "El gasto por sí solo no dice nada del avance. Lee siempre el AC junto al EV."),
    "guide.ac.example": (
        "{project} has spent USD {ac} so far.",
        "{project} ha gastado USD {ac} hasta ahora."),
    # --- CV ---
    "guide.cv.title": ("CV: cost variance", "CV: variación de costo"),
    "guide.cv.def": (
        "The gap between what the finished work is worth and what it cost.",
        "La brecha entre lo que vale el trabajo terminado y lo que costó."),
    "guide.cv.formula": ("CV = EV - AC", "CV = EV - AC"),
    "guide.cv.read": (
        "Positive: the work cost less than it is worth. Negative: money was spent beyond the value earned.",
        "Positivo: el trabajo costó menos de lo que vale. Negativo: se gastó más allá del valor ganado."),
    "guide.cv.example": (
        "CV = {ev} - {ac} = {cv}. {project} is {cv_state}.",
        "CV = {ev} - {ac} = {cv}. {project} está {cv_state}."),
    # --- SV ---
    "guide.sv.title": ("SV: schedule variance", "SV: variación de cronograma"),
    "guide.sv.def": (
        "The gap, in money, between the work done and the work the schedule planned.",
        "La brecha, en dinero, entre el trabajo hecho y el que planificaba el cronograma."),
    "guide.sv.formula": ("SV = EV - PV", "SV = EV - PV"),
    "guide.sv.read": (
        "Positive: more work done than planned. Negative: behind the plan.",
        "Positivo: más trabajo hecho que el planificado. Negativo: atraso respecto al plan."),
    "guide.sv.example": (
        "SV = {ev} - {pv} = {sv}. {project} is {sv_state}.",
        "SV = {ev} - {pv} = {sv}. {project} está {sv_state}."),
    # --- CPI ---
    "guide.cpi.title": ("CPI: cost performance index", "CPI: índice de desempeño de costo"),
    "guide.cpi.def": (
        "How much work each dollar spent has produced so far.",
        "Cuánto trabajo ha producido cada dólar gastado hasta ahora."),
    "guide.cpi.formula": ("CPI = EV / AC", "CPI = EV / AC"),
    "guide.cpi.read": (
        "1.00 means on budget. Below 1.00, each dollar produces less than a dollar of work. Above 1.00, "
        "the project is more efficient than planned.",
        "1.00 significa dentro del presupuesto. Bajo 1.00, cada dólar produce menos de un dólar de trabajo. "
        "Sobre 1.00, el proyecto es más eficiente de lo planificado."),
    "guide.cpi.example": (
        "CPI = {ev} / {ac} = {cpi}. Each USD 1 spent on {project} has produced USD {cpi} of work.",
        "CPI = {ev} / {ac} = {cpi}. Cada USD 1 gastado en {project} ha producido USD {cpi} de trabajo."),
    # --- SPI ---
    "guide.spi.title": ("SPI: schedule performance index", "SPI: índice de desempeño de cronograma"),
    "guide.spi.def": (
        "How fast the work is advancing compared with what the schedule expected.",
        "Qué tan rápido avanza el trabajo comparado con lo que esperaba el cronograma."),
    "guide.spi.formula": ("SPI = EV / PV", "SPI = EV / PV"),
    "guide.spi.read": (
        "1.00 means on schedule. Below 1.00 the project is behind. Above 1.00 it is ahead.",
        "1.00 significa en plazo. Bajo 1.00 el proyecto va atrasado. Sobre 1.00 va adelantado."),
    "guide.spi.example": (
        "SPI = {ev} / {pv} = {spi}. {project} has done {spi} units of work for each unit planned.",
        "SPI = {ev} / {pv} = {spi}. {project} ha hecho {spi} unidades de trabajo por cada unidad "
        "planificada."),
    # --- EAC ---
    "guide.eac.title": ("EAC: estimate at completion", "EAC: estimación al término"),
    "guide.eac.def": (
        "A forecast of the total cost of the project if it keeps the cost efficiency it has shown so far.",
        "Un pronóstico del costo total del proyecto si mantiene la eficiencia de costo mostrada hasta ahora."),
    "guide.eac.formula": ("EAC = BAC / CPI", "EAC = BAC / CPI"),
    "guide.eac.read": (
        "Compare it with BAC. An EAC above BAC forecasts an overrun. The app treats an EAC above {eac_limit}x "
        "BAC as flatline.",
        "Compáralo con el BAC. Un EAC mayor que el BAC pronostica un sobrecosto. La app considera flatline un "
        "EAC mayor que {eac_limit}x el BAC."),
    "guide.eac.example": (
        "EAC = {bac} / {cpi} = {eac}. That is {eac_ratio}x the BAC of {project}.",
        "EAC = {bac} / {cpi} = {eac}. Eso es {eac_ratio}x el BAC de {project}."),
    # --- ETC ---
    "guide.etc.title": ("ETC: estimate to complete", "ETC: estimación para terminar"),
    "guide.etc.def": (
        "A forecast of the money still to be spent to finish the project.",
        "Un pronóstico del dinero que aún falta gastar para terminar el proyecto."),
    "guide.etc.formula": ("ETC = EAC - AC", "ETC = EAC - AC"),
    "guide.etc.read": (
        "It is what is left to spend, not what is left in the budget. The two differ when EAC differs from BAC.",
        "Es lo que falta por gastar, no lo que queda del presupuesto. Difieren cuando el EAC es distinto del BAC."),
    "guide.etc.example": (
        "ETC = {eac} - {ac} = {etc}. {project} still needs about USD {etc}.",
        "ETC = {eac} - {ac} = {etc}. {project} todavía necesita cerca de USD {etc}."),
    # --- VAC ---
    "guide.vac.title": ("VAC: variance at completion", "VAC: variación al término"),
    "guide.vac.def": (
        "The forecast difference between the budget and the expected final cost.",
        "La diferencia pronosticada entre el presupuesto y el costo final esperado."),
    "guide.vac.formula": ("VAC = BAC - EAC", "VAC = BAC - EAC"),
    "guide.vac.read": (
        "Positive: the project is expected to finish under budget. Negative: an overrun is expected.",
        "Positivo: se espera terminar bajo el presupuesto. Negativo: se espera un sobrecosto."),
    "guide.vac.example": (
        "VAC = {bac} - {eac} = {vac}.",
        "VAC = {bac} - {eac} = {vac}."),
    # --- TCPI ---
    "guide.tcpi.title": ("TCPI: to-complete performance index", "TCPI: índice de desempeño para terminar"),
    "guide.tcpi.def": (
        "The cost efficiency the remaining work must reach for the project to finish within BAC.",
        "La eficiencia de costo que debe alcanzar el trabajo restante para terminar dentro del BAC."),
    "guide.tcpi.formula": ("TCPI = (BAC - EV) / (BAC - AC)", "TCPI = (BAC - EV) / (BAC - AC)"),
    "guide.tcpi.read": (
        "Above 1.00 the team must do better than it has so far. A value far above the current CPI is a sign "
        "that the budget is unlikely to hold. When AC is equal to or above BAC the BAC-based TCPI is negative "
        "or meaningless, so the app shows \"Not achievable within BAC\" and the EAC-based TCPI = (BAC - EV) / "
        "(EAC - AC): the efficiency needed to finish at the EAC.",
        "Sobre 1.00 el equipo debe rendir más que hasta ahora. Un valor muy superior al CPI actual indica "
        "que el presupuesto difícilmente se sostendrá. Cuando el AC es igual o mayor que el BAC, el TCPI "
        "basado en BAC es negativo o sin sentido, así que la app muestra \"No alcanzable dentro del BAC\" y "
        "el TCPI basado en EAC = (BAC - EV) / (EAC - AC): la eficiencia necesaria para terminar en el EAC."),
    "guide.tcpi.example": (
        "TCPI = ({bac} - {ev}) / ({bac} - {ac}) = {tcpi}, compared with a current CPI of {cpi}.",
        "TCPI = ({bac} - {ev}) / ({bac} - {ac}) = {tcpi}, frente a un CPI actual de {cpi}."),
    # --- S-curve ---
    "guide.s_curve.title": ("S-curve", "Curva S"),
    "guide.s_curve.def": (
        "A chart of cumulative work over time. Projects start slowly, speed up in the middle and slow down "
        "near the end, which draws an S.",
        "Un gráfico del trabajo acumulado en el tiempo. Los proyectos arrancan lento, aceleran en el medio y "
        "frenan al final, lo que dibuja una S."),
    "guide.s_curve.formula": (
        "Planned curve = cumulative PV by date. Each package budget is spread over its dates with the "
        "S-shaped distribution 3t^2 - 2t^3. Actual curve = EV at each weekly snapshot.",
        "Curva planificada = PV acumulado por fecha. El presupuesto de cada paquete se reparte en sus fechas "
        "con la distribución en S 3t^2 - 2t^3. Curva real = EV en cada corte semanal."),
    "guide.s_curve.read": (
        "An actual line below the planned line means behind schedule. If the two lines drift apart early, "
        "treat it as an early warning.",
        "Una línea real bajo la planificada significa atraso. Si las dos líneas se separan pronto, tómalo "
        "como una alerta temprana."),
    "guide.s_curve.example": (
        "On {date} the planned line of {project} is at {planned_pct}% and the actual line is at "
        "{actual_pct}%.",
        "A la fecha {date} la línea planificada de {project} está en {planned_pct}% y la real en "
        "{actual_pct}%."),
    # --- Physical progress vs budget consumption ---
    "guide.physical_progress.title": (
        "Physical progress vs budget consumption", "Avance físico vs consumo de presupuesto"),
    "guide.physical_progress.def": (
        "Physical progress is how much of the work is done. Budget consumption is how much of the money is "
        "spent. They are different things and they diverge whenever cost and progress do.",
        "El avance físico es cuánto del trabajo está hecho. El consumo de presupuesto es cuánto del dinero se "
        "gastó. Son cosas distintas y se separan cada vez que costo y avance se separan."),
    "guide.physical_progress.formula": (
        "Physical % = EV / BAC. Budget consumed % = AC / BAC.",
        "Avance físico % = EV / BAC. Presupuesto consumido % = AC / BAC."),
    "guide.physical_progress.read": (
        "Spending 80% of the budget while only 60% of the work is done is a warning. The progress charts "
        "show physical progress because money spent is not progress.",
        "Gastar 80% del presupuesto con solo 60% del trabajo hecho es una advertencia. Los gráficos de avance "
        "muestran el avance físico porque el dinero gastado no es avance."),
    "guide.physical_progress.example": (
        "{project}: physical progress {actual_pct}%, budget consumed {consumed_pct}%.",
        "{project}: avance físico {actual_pct}%, presupuesto consumido {consumed_pct}%."),
    # --- Change request vs corrective action ---
    "guide.change_corrective.title": (
        "Change request vs corrective action", "Solicitud de cambio vs acción correctiva"),
    "guide.change_corrective.def": (
        "A corrective action brings the work back to the plan you already have: more crews, overtime, a "
        "different sequence. A change request modifies the plan itself, for example a new budget or new dates, "
        "and needs approval.",
        "Una acción correctiva devuelve el trabajo al plan que ya existe: más cuadrillas, horas extra, otra "
        "secuencia. Una solicitud de cambio modifica el plan mismo, por ejemplo un nuevo presupuesto o nuevas "
        "fechas, y requiere aprobación."),
    "guide.change_corrective.formula": (
        "Corrective action: the plan stays, the performance changes. Change request: the plan changes, "
        "BAC (current) = original BAC + approved change orders.",
        "Acción correctiva: el plan se mantiene, cambia el desempeño. Solicitud de cambio: cambia el plan, "
        "BAC (vigente) = BAC original + órdenes de cambio aprobadas."),
    "guide.change_corrective.read": (
        "A Watch alert points to a corrective action first. A Critical alert suggests also considering a "
        "change request through integrated change control.",
        "Una alerta Vigilar apunta primero a una acción correctiva. Una alerta Crítico sugiere considerar "
        "además una solicitud de cambio mediante el control integrado de cambios."),
    "guide.change_corrective.example": (
        "{project} has a BAC of USD {bac} and an original budget of USD {bac_original}. An approved change "
        "request would be added to the BAC. A corrective action would leave it unchanged.",
        "{project} tiene un BAC de USD {bac} y un presupuesto original de USD {bac_original}. Una solicitud "
        "de cambio aprobada se sumaría al BAC. Una acción correctiva lo dejaría igual."),
    # --- Thresholds and states ---
    "guide.thresholds.title": ("The app's thresholds and states", "Los umbrales y estados de la app"),
    "guide.thresholds.def": (
        "The rules this app uses to label projects. They are this app's control thresholds, configurable in "
        "src/config.py. They are not values mandated by PMI or any standard.",
        "Las reglas que usa esta app para clasificar proyectos. Son los umbrales de control de esta app, "
        "configurables en src/config.py. No son valores impuestos por el PMI ni por ninguna norma."),
    "guide.thresholds.formula": (
        "Alive: CPI and SPI both at least {alive}. Zombie: the lower of CPI and SPI between {zombie} and "
        "{alive}. Flatline: the lower below {zombie}, or EAC above {eac_limit}x BAC. "
        "Alerts: Watch at {watch} pts behind plan or an index below {widx}. Critical at {crit} pts behind, "
        "an index below {cidx}, or EAC above {eac_limit}x BAC. Verify when {ahead} pts ahead of plan.",
        "Vivo: CPI y SPI ambos de al menos {alive}. Zombi: el menor entre CPI y SPI entre {zombie} y "
        "{alive}. Flatline: el menor bajo {zombie}, o EAC mayor que {eac_limit}x el BAC. "
        "Alertas: Vigilar con {watch} pts de atraso o un índice bajo {widx}. Crítico con {crit} pts de atraso, "
        "un índice bajo {cidx}, o EAC mayor que {eac_limit}x el BAC. Verificar con {ahead} pts de adelanto."),
    "guide.thresholds.read": (
        "The state describes the health of the project. The alert says what to do about it. A Flatline "
        "project is always Critical and a Zombie is at least Watch.",
        "El estado describe la salud del proyecto. La alerta dice qué hacer. Un proyecto Flatline siempre es "
        "Crítico y un Zombi es al menos Vigilar."),
    "guide.thresholds.example": (
        "{project}: the lower of CPI and SPI is {min_idx}, so its state is {state}. The gap between planned "
        "and actual is {gap} pts, so its alert is {alert}.",
        "{project}: el menor entre CPI y SPI es {min_idx}, así que su estado es {state}. La brecha entre "
        "planificado y real es {gap} pts, así que su alerta es {alert}."),
})
_add({
    "guide.no_example": (
        "The worked examples need the demo data, which could not be loaded here. The definitions below still apply.",
        "Los ejemplos resueltos necesitan los datos demo, que no se pudieron cargar aquí. Las definiciones "
        "de abajo siguen siendo válidas."),
})
_add({
    "fact.state": ("State", "Estado"),
    "fact.eac": ("EAC", "EAC"),
    "fact.bac_current": ("BAC", "BAC"),
    "fact.bac_original": ("BAC original", "BAC original"),
    "fact.approved_total": ("Approved change orders total", "Total de órdenes de cambio aprobadas"),
    "fact.pending_total": ("Pending change orders total", "Total de órdenes de cambio pendientes"),
    "fact.driver_cv": ("Main package cost variance", "Variación de costo del paquete principal"),
    "fact.unmatched_total": ("Total of the unmatched cost items", "Total de las partidas sin asignar"),
    "fact.driver_percent": ("Main package progress", "Avance del paquete principal"),
    "fact.photo_reported": ("Reported progress (photo check)", "Avance reportado (revisión de foto)"),
    "fact.photo_visible": ("Visible progress in the photo", "Avance visible en la foto"),
    "fact.photo_gap": ("Gap between reported and visible", "Brecha entre lo reportado y lo visible"),
    "fact.photo_evidence": (
        "- Photo evidence, package {code} only: reported {reported}, visible in the photo (AI estimate) {visible}, "
        "gap {gap} percentage points",
        "- Evidencia fotográfica, solo del paquete {code}: reportado {reported}, visible en la foto (estimación de IA) "
        "{visible}, brecha {gap} puntos porcentuales"),
    "fact.driver": ("Main variance driver: package", "Paquete que más explica la variación:"),
    "fact.top_packages": ("Packages with the largest cost variance", "Paquetes con mayor variación de costo"),
    "fact.complete": ("complete", "de avance"),
    "fact.cost_variance": ("cost variance", "variación de costo"),
    "fact.discrepancies": ("Photo discrepancies", "Discrepancias de foto"),
    "fact.reported": ("reported", "reportado"),
    "fact.visible": ("visible", "visible"),
    "fact.unmatched_count": ("Unmatched cost items", "Partidas sin asignar"),
})
_add({
    "mt.baseline": ("Baseline (comparison).", "Línea base (comparación)."),
})
_add({
    "nav.stitches": ("The Stitches", "Las Costuras"),
    "tip.stitches": (
        "Here is how the monster is sewn together: every part, and the data that crosses each stitch.",
        "Así está cosido el monstruo: cada pieza y los datos que cruzan cada costura."),
    "mascot.tip.stitches": (
        "Click a part to see it working. Each stitch carries one kind of data.",
        "Abre una pieza para verla trabajar. Cada costura lleva un tipo de datos."),
    "stitch.intro": (
        "Frankenstein Fiscal stitches together technologies that rarely live together: language models for text and "
        "photos, semantic search, earned value math and a web interface. The arrows show what data crosses each stitch.",
        "Frankenstein Fiscal cose tecnologías que rara vez conviven: modelos de lenguaje para texto y fotos, búsqueda "
        "semántica, matemática de valor ganado y una interfaz web. Las flechas muestran qué datos cruzan cada costura."),
    "stitch.rule": (
        "The LLM never computes a number. It receives metrics calculated by tested Python and only writes the words.",
        "El LLM nunca calcula un número. Recibe métricas calculadas por Python probado y solo escribe el texto."),
    "stitch.parts_title": ("The parts", "Las piezas"),
    "stitch.tech_label": ("Technology", "Tecnología"),
    "stitch.see_it": ("See it in", "Verlo en"),
    "stitch.diagram_title": ("How the data flows", "Cómo fluyen los datos"),
    # --- parts ---
    "stitch.part.inputs.name": ("Files and photos", "Archivos y fotos"),
    "stitch.part.inputs.desc": (
        "WBS schedule, CBS budget, change orders, weekly snapshots and field photos enter here.",
        "Aquí entran el cronograma WBS, el presupuesto CBS, las órdenes de cambio, los cortes semanales y las fotos."),
    "stitch.part.data_store.name": ("Session data store", "Almacén de datos de la sesión"),
    "stitch.part.data_store.desc": (
        "One private in-memory database per visitor holds projects, matches, reports and photo checks.",
        "Una base de datos privada en memoria por visitante guarda proyectos, matches, reportes y revisiones de fotos."),
    "stitch.part.nlp_match.name": ("Semantic match (NLP)", "Match semántico (NLP)"),
    "stitch.part.nlp_match.desc": (
        "Matches each cost item to a work package by meaning and shows the top three candidates with a score.",
        "Asigna cada partida a un paquete de trabajo por significado y muestra los tres mejores candidatos con su puntaje."),
    "stitch.part.evm_engine.name": ("EVM engine", "Motor EVM"),
    "stitch.part.evm_engine.desc": (
        "Calculates PV, EV, AC, CPI, SPI, EAC, the state and the variance alert of every project.",
        "Calcula PV, EV, AC, CPI, SPI, EAC, el estado y la alerta de variación de cada proyecto."),
    "stitch.part.vision.name": ("Visual inspection", "Inspección visual"),
    "stitch.part.vision.desc": (
        "Compares a field photo with the reported progress and flags the discrepancy for a human inspector.",
        "Compara una foto de campo con el avance reportado y marca la discrepancia para un inspector humano."),
    "stitch.part.llm_reports.name": ("LLM reports", "Reportes con LLM"),
    "stitch.part.llm_reports.desc": (
        "Writes the diagnosis and the site report from computed numbers; a validator rejects any other number.",
        "Escribe el diagnóstico y el reporte de obra con números calculados; un validador rechaza cualquier otro número."),
    "stitch.part.streamlit_ui.name": ("Streamlit interface", "Interfaz Streamlit"),
    "stitch.part.streamlit_ui.desc": (
        "Dashboard, charts, alerts and downloads in English and Spanish.",
        "Panel, gráficos, alertas y descargas en inglés y español."),
    # --- technology of each part (diagram and cards) ---
    "stitch.tech.files": ("CSV and Excel (openpyxl)", "CSV y Excel (openpyxl)"),
    "stitch.tech.sqlite": ("SQLite in memory", "SQLite en memoria"),
    "stitch.tech.nlp": ("sentence-transformers ({embedding_model}) + cosine similarity",
                        "sentence-transformers ({embedding_model}) + similitud coseno"),
    "stitch.tech.evm": ("Python, tested with Hypothesis", "Python, probado con Hypothesis"),
    "stitch.tech.vision": ("Vision LLM: {provider}, {vision_model}", "LLM de visión: {provider}, {vision_model}"),
    "stitch.tech.llm": ("Text LLM: {provider}, {text_model}", "LLM de texto: {provider}, {text_model}"),
    "stitch.tech.streamlit": ("Streamlit + Plotly", "Streamlit + Plotly"),
    "stitch.tech.graphviz": ("Graphviz", "Graphviz"),
    # --- page badges: short, no numbers ---
    "badge.files": ("CSV and Excel", "CSV y Excel"),
    "badge.sqlite": ("SQLite per session", "SQLite por sesión"),
    "badge.nlp": ("Sentence embeddings + cosine similarity", "Embeddings de oraciones + similitud coseno"),
    "badge.evm": ("Python EVM engine", "Motor EVM en Python"),
    "badge.vision": ("Vision LLM ({provider})", "LLM de visión ({provider})"),
    "badge.llm": ("LLM ({provider})", "LLM ({provider})"),
    "badge.streamlit": ("Streamlit + Plotly", "Streamlit + Plotly"),
    "badge.graphviz": ("Graphviz", "Graphviz"),
    # --- arrows: the data each stitch carries ---
    "stitch.flow.files_to_store": ("WBS, CBS, change orders, snapshots", "WBS, CBS, órdenes de cambio, cortes"),
    "stitch.flow.store_to_nlp": ("cost items and packages", "partidas y paquetes"),
    "stitch.flow.nlp_to_store": ("top-3 match and score", "match top-3 y puntaje"),
    "stitch.flow.store_to_evm": ("budget, matches, progress", "presupuesto, matches, avance"),
    "stitch.flow.photos_to_vision": ("photos and reported %", "fotos y % reportado"),
    "stitch.flow.vision_to_reports": ("photo discrepancy", "discrepancia de foto"),
    "stitch.flow.evm_to_reports": ("computed metrics", "métricas calculadas"),
    "stitch.flow.evm_to_ui": ("states, alerts, charts", "estados, alertas, gráficos"),
    "stitch.flow.reports_to_ui": ("diagnosis and site report", "diagnóstico y reporte de obra"),
})
_add({
    "tour.watch": ("Watch demo", "Ver demo"),
    "tour.label": ("≈ 60 s", "≈ 60 s"),
    "tour.step_of": ("Step {n} of {total}", "Paso {n} de {total}"),
    "tour.back": ("Back", "Atrás"),
    "tour.next": ("Next", "Siguiente"),
    "tour.finish": ("Finish", "Terminar"),
    "tour.exit": ("Exit tour", "Salir del recorrido"),
    "tour.step_1": (
        "Dashboard: {projects} projects, {critical} of them Critical. The KPI bar and the board show the portfolio.",
        "Panel: {projects} proyectos, {critical} en estado Crítico. La barra de KPI y el tablero muestran el portafolio."),
    "tour.step_2": (
        "Alerts: {project} is {level}. Read why, and the action the platform recommends.",
        "Alertas: {project} está en {level}. Lee el motivo y la acción que recomienda la plataforma."),
    "tour.step_3": (
        "Match: each cost item finds its work package by meaning, with a score. Weak matches wait for a person.",
        "Match: cada partida encuentra su paquete de trabajo por significado, con un puntaje. Las dudosas esperan a una persona."),
    "tour.step_4": (
        "Report: the site report of {project} is written from the computed numbers and downloads in one click.",
        "Reporte: el reporte de obra de {project} se escribe con los números calculados y se descarga con un clic."),
})
_add({
    "tour.no_demo": (
        "The demo data could not be loaded. Run `python scripts/generate_synthetic.py` and try again.",
        "No se pudieron cargar los datos demo. Ejecuta `python scripts/generate_synthetic.py` y vuelve a intentar."),
})
_add({
    "export.trace_title": ("Traceability", "Trazabilidad"),
    "export.app": ("Application", "Aplicación"),
    "export.version": ("Version", "Versión"),
    "export.scope_project": ("Project", "Proyecto"),
    "export.scope_portfolio": ("Portfolio", "Portafolio"),
    "export.cutoff": ("Data cut-off date", "Fecha de corte de los datos"),
    "export.generated_at": ("Generated on", "Generado el"),
    "export.generated_by": ("Generated by", "Generado por"),
    "export.ai": ("AI provider and model", "Proveedor y modelo de IA"),
    "export.data": ("Data", "Datos"),
    "export.data_synthetic": ("Synthetic data", "Datos sintéticos"),
    "export.data_user": ("User-provided data", "Datos aportados por el usuario"),
    "export.no_ai": ("No AI model used (template report)", "Sin modelo de IA (reporte de plantilla)"),
    "export.report_title": ("Site report", "Reporte de obra"),
    "export.period": ("Period", "Periodo"),
    "export.sheet_summary": ("Summary", "Resumen"),
    "export.narrative": ("Narrative summary", "Resumen narrativo"),
    "export.col_field": ("Field", "Campo"),
    "export.col_value": ("Value", "Valor"),
    "export.col_metric": ("Metric", "Métrica"),
    "export.col_code": ("Code", "Código"),
    "export.col_package": ("Package", "Paquete"),
    "export.col_percent": ("% complete", "% avance"),
    "export.col_cv": ("Cost variance (CV)", "Variación de costo (CV)"),
    "export.col_reported": ("Reported %", "% reportado"),
    "export.col_visible": ("Visible %", "% visible"),
    "export.col_gap": ("Gap (pts)", "Brecha (pts)"),
    "export.col_description": ("Description", "Descripción"),
    "export.col_amount": ("Amount (USD)", "Monto (USD)"),
    "export.col_n": ("#", "#"),
    "export.col_action": ("Action", "Acción"),
    "export.m_state": ("State", "Estado"),
    "export.m_cpi": ("CPI", "CPI"),
    "export.m_spi": ("SPI", "SPI"),
    "export.m_eac": ("EAC (USD)", "EAC (USD)"),
    "export.m_bac_current": ("BAC current (USD)", "BAC vigente (USD)"),
    "export.m_bac_original": ("BAC original (USD)", "BAC original (USD)"),
    "export.m_approved": ("Approved change orders (USD)", "Órdenes de cambio aprobadas (USD)"),
    "export.m_pending": ("Pending change orders (USD)", "Órdenes de cambio pendientes (USD)"),
    "export.none_packages": ("No work packages.", "Sin paquetes de trabajo."),
    "export.none_findings": ("No findings in this period.", "Sin hallazgos en el periodo."),
    "export.none_unassigned": ("No unassigned items.", "Ninguna partida sin asignar."),
    "export.page": ("Page", "Página"),
    "sr.download_xlsx": ("Download Excel", "Descargar Excel"),
    "sr.download_docx": ("Download Word", "Descargar Word"),
    "sr.export_failed": (
        "The Excel or Word file could not be built. Download the Markdown or HTML file instead, or press Generate again.",
        "No se pudo crear el archivo de Excel o Word. Descarga el Markdown o el HTML, o pulsa Generar de nuevo."),
})

# --- Deviation Board (Block 5, Req 55 to 60) ---------------------------------------------------------------------
_add({
    "nav.deviation_board": ("Deviation Board", "Tablero de Desviaciones"),
    "tip.deviation_board": (
        "Every deviation becomes a ticket. I look into it, and you approve or reject.",
        "Cada desviación se vuelve un ticket. Yo la investigo y tú apruebas o rechazas."),
    "mascot.tip.deviation_board": (
        "Pick a ticket to see the evidence. Nothing is final until you decide.",
        "Elige un ticket para ver la evidencia. Nada es definitivo hasta que decidas."),
    "welcome.mod_deviation_board": (
        "Every deviation becomes a ticket. The agent analyses it and proposes one action; you approve or reject.",
        "Cada desviación se vuelve un ticket. El agente la analiza y propone una acción; tú apruebas o rechazas."),
    "stitch.part.agent_board.name": ("Deviation board (agent + human)", "Tablero de desviaciones (agente + persona)"),
    "stitch.part.agent_board.desc": (
        "Turns each alert and weak match into a ticket. Fixed rules choose the action, the LLM only explains it, and a "
        "person approves or rejects.",
        "Convierte cada alerta y cada match dudoso en un ticket. Reglas fijas eligen la acción, el LLM solo la explica "
        "y una persona aprueba o rechaza."),
    "stitch.flow.evm_to_board": ("alerts and package metrics", "alertas y métricas por paquete"),
    "stitch.flow.vision_to_board": ("reported vs AI-estimated progress", "avance reportado vs estimado por IA"),
    "stitch.flow.board_to_ui": ("tickets and human decisions", "tickets y decisiones humanas"),
    "tour.step_5": (
        "Board: {project} has tickets. The agent proposes an action and you approve or reject it.",
        "Tablero: {project} tiene tickets. El agente propone una acción y tú apruebas o rechazas."),
})
_add({
    "board.intro": (
        "Each deviation is a ticket. Run the agent to gather the evidence and get one proposed action; then approve or "
        "reject it. Numbers come from computed metrics, never from the AI text.",
        "Cada desviación es un ticket. Ejecuta el agente para reunir la evidencia y obtener una acción propuesta; luego "
        "aprueba o rechaza. Los números vienen de métricas calculadas, nunca del texto de la IA."),
    "board.empty": (
        "The board is empty, like a haunted house before Halloween. Load the demo or upload a project to get tickets.",
        "El tablero está vacío, como una casa embrujada antes de Halloween. Carga la demo o sube un proyecto para tener tickets."),
    "board.no_tickets": (
        "No deviations found. Every package is on track and every cost item has a confident match.",
        "No hay desviaciones. Todos los paquetes van en curso y cada partida tiene un match confiable."),
    "board.pick_one": ("Press Details on a ticket to see its evidence and decide.",
                       "Pulsa Detalle en un ticket para ver su evidencia y decidir."),
    "board.col_detected": ("Detected", "Detectados"),
    "board.col_in_analysis": ("In analysis", "En análisis"),
    "board.col_ready": ("Ready for review", "Listos para revisión"),
    "board.col_empty": ("Nothing here. The crypt is quiet.", "Nada por aquí. La cripta está en silencio."),
    "board.resolved": ("Resolved", "Resueltos"),
    "board.approved": ("Approved", "Aprobado"),
    "board.rejected": ("Rejected", "Rechazado"),
    "board.sev_match": ("Match review", "Revisión de match"),
    "board.assignee_agent": ("Fiscal Fantasma (agent)", "Fiscal Fantasma (agente)"),
    "board.assignee_human": ("Human", "Persona"),
    "board.btn_details": ("Details", "Detalle"),
    "board.btn_run": ("Run agent", "Ejecutar agente"),
    "board.btn_all": ("Analyse all ({n})", "Analizar todos ({n})"),
    "board.btn_take": ("Take over", "Tomar"),
    "board.btn_hand": ("To agent", "Al agente"),
    "board.btn_forward": ("Forward", "Avanzar"),
    "board.btn_back": ("Back", "Atrás"),
    "board.btn_approve": ("Approve", "Aprobar"),
    "board.btn_reject": ("Reject", "Rechazar"),
    "board.btn_reopen": ("Send back to Detected", "Devolver a Detectados"),
    "board.btn_regenerate": ("Regenerate (live)", "Regenerar (en vivo)"),
    "board.btn_refresh": ("Refresh text", "Actualizar texto"),
    "board.btn_open_match": ("Open in Semantic Match", "Abrir en Match semántico"),
    "board.analysing": ("The ghost is investigating...", "El fantasma está investigando..."),
    "board.invalid_move": (
        "That move is not allowed for this ticket. Check who it is assigned to and its column.",
        "Ese movimiento no está permitido para este ticket. Revisa a quién está asignado y su columna."),
    "board.no_analysis": (
        "No analysis yet. Run the agent, or take the ticket over and move it yourself.",
        "Aún no hay análisis. Ejecuta el agente, o toma el ticket y muévelo tú."),
    "board.evidence": ("Evidence", "Evidencia"),
    "board.proposed": ("Proposed action", "Acción propuesta"),
    "board.explanation": ("Explanation", "Explicación"),
    "board.source": ("Source", "Fuente"),
    "board.src_cache": ("AI (cached)", "IA (en caché)"),
    "board.src_live": ("AI (live)", "IA (en vivo)"),
    "board.src_template": ("Template", "Plantilla"),
    "board.lang_hint": (
        "The text was written in the other language. Refresh it to read it in this one.",
        "El texto se escribió en el otro idioma. Actualízalo para leerlo en este."),
    "board.final_note": ("Approved. This decision is final and is in the log.",
                         "Aprobado. Esta decisión es definitiva y está en el registro."),
    "board.comment": ("Comment", "Comentario"),
    "board.comment_hint": ("Optional: why you decide this", "Opcional: por qué decides esto"),
    "board.ev_total": ("Total amount (USD)", "Monto total (USD)"),
    "board.ev_amount": ("Amount", "Monto"),
    "board.ev_top_items": ("Largest items waiting for a match", "Partidas más grandes sin match confiable"),
    "board.ev_gap": ("Gap (points)", "Brecha (puntos)"),
    "board.ev_ahead_note": (
        "This package is also ahead of plan: check that its reported progress is real.",
        "Este paquete además va adelantado al plan: verifica que su avance reportado sea real."),
    "board.ev_change_orders": (
        "Change orders: {na} approved ({approved}), {np} pending ({pending}).",
        "Órdenes de cambio: {na} aprobadas ({approved}), {np} pendientes ({pending})."),
    "board.ev_match_conf": (
        "Match confidence: {n} cost items assigned, {weak} weak, lowest score {low}.",
        "Confianza del match: {n} partidas asignadas, {weak} dudosas, puntaje mínimo {low}."),
    "board.ev_photo": ("Photo check", "Revisión fotográfica"),
    "board.ev_flagged": ("discrepancy flagged", "discrepancia detectada"),
    "board.ev_not_flagged": ("no discrepancy", "sin discrepancia"),
    "board.ev_reported": ("Reported progress", "Avance reportado"),
    "board.ev_ai_estimate": ("AI-estimated progress", "Avance estimado por IA"),
    "board.ev_photo_gap": ("Difference", "Diferencia"),
    "board.log_title": ("Decision log", "Registro de decisiones"),
    "board.log_empty": ("No decisions yet. Approve or reject a ticket and it appears here.",
                        "Aún no hay decisiones. Aprueba o rechaza un ticket y aparecerá aquí."),
    "board.log_ticket": ("Ticket id and title", "Ticket (id y título)"),
    "board.log_decision": ("Decision", "Decisión"),
    "board.log_decider": ("Decided by", "Decidido por"),
    "board.log_time": ("Date and time (Bolivia time)", "Fecha y hora (hora de Bolivia)"),
})
_add({
    "board.dev.cost_overrun": ("cost overrun {value}%", "sobrecosto {value}%"),
    "board.dev.schedule_slip": ("schedule slip {value} pts", "atraso de {value} pts"),
    "board.dev.schedule_index": ("schedule index SPI {value}", "índice de cronograma SPI {value}"),
    "board.dev.ahead": ("ahead of plan by {value} pts", "adelanto de {value} pts sobre el plan"),
    "board.dev.match_review": ("{n} cost items need match review ({amount})",
                               "{n} partidas requieren revisión de match ({amount})"),
    "board.action.recovery_plan": ("Recovery plan (corrective action)", "Plan de recuperación (acción correctiva)"),
    "board.action.cr_rebaseline": ("Change request (re-baseline)", "Solicitud de cambio (nueva línea base)"),
    "board.action.cr_additional_budget": ("Change request (additional budget)",
                                          "Solicitud de cambio (presupuesto adicional)"),
    "board.action.verify_progress": ("Verify reported progress (field inspection)",
                                     "Verificar el avance reportado (inspección en campo)"),
    "board.action.fix_match": ("Confirm or fix the CBS-WBS match", "Confirmar o corregir el match CBS-WBS"),
    "board.action.monitor": ("Monitor (no action)", "Monitorear (sin acción)"),
    "board.rationale.recovery_plan": (
        "Performance is below the watch limit. Investigate the cause and prepare a corrective action plan.",
        "El desempeño está por debajo del límite de vigilancia. Investiga la causa y prepara un plan de acción correctiva."),
    "board.rationale.cr_rebaseline": (
        "Schedule performance is critical while cost holds. Consider a change request to re-baseline the schedule "
        "through integrated change control.",
        "El cronograma está en estado crítico mientras el costo se sostiene. Considera una solicitud de cambio para fijar "
        "una nueva línea base mediante el control integrado de cambios."),
    "board.rationale.cr_additional_budget": (
        "The cost forecast passes the critical limit. Consider a change request for additional budget through "
        "integrated change control.",
        "El pronóstico de costo supera el límite crítico. Considera una solicitud de cambio por presupuesto adicional "
        "mediante el control integrado de cambios."),
    "board.rationale.verify_progress": (
        "Reported progress may be overstated: it is far ahead of plan, or the photo shows less than reported. Send a "
        "field inspection before acting on these numbers.",
        "El avance reportado puede estar inflado: va muy adelantado al plan, o la foto muestra menos de lo reportado. "
        "Envía una inspección en campo antes de actuar sobre estos números."),
    "board.rationale.fix_match": (
        "Some cost items have no confident package. Confirm or reassign them in Semantic Match so cost and plan line up.",
        "Algunas partidas no tienen un paquete confiable. Confírmalas o reasígnalas en Match semántico para que costo y "
        "plan coincidan."),
    "board.rationale.monitor": (
        "This deviation no longer raises an alert. Keep watching it; no action is needed now.",
        "Esta desviación ya no genera alerta. Sigue observándola; ahora no se necesita una acción."),
    "board.tpl.pkg": (
        "{project}, package {code} {name}: CPI {cpi}, SPI {spi}, EAC {eac} against a current budget (BAC) of {bac}.",
        "{project}, paquete {code} {name}: CPI {cpi}, SPI {spi}, EAC {eac} frente a un presupuesto vigente (BAC) de {bac}."),
    "board.tpl.photo_flagged": (
        "The latest photo check estimates {visible} visible progress against {reported} reported.",
        "La última revisión fotográfica estima un avance visible de {visible} frente a {reported} reportado."),
    "board.tpl.photo_ok": (
        "The latest photo check agrees with the reported progress ({reported} reported, {visible} visible).",
        "La última revisión fotográfica coincide con el avance reportado ({reported} reportado, {visible} visible)."),
    "board.tpl.co": (
        "Approved change orders total {approved}; pending ones total {pending}.",
        "Las órdenes de cambio aprobadas suman {approved}; las pendientes suman {pending}."),
    "board.tpl.match": (
        "{project} has {n} cost items without a confident match ({unmatched} unmatched and {review} in review), "
        "worth {total} in total.",
        "{project} tiene {n} partidas sin un match confiable ({unmatched} sin asignar y {review} en revisión), "
        "por un total de {total}."),
    "board.tpl.no_data": ("{project}, package {code}: there is no data to explain.",
                          "{project}, paquete {code}: no hay datos que explicar."),
    "board.tpl.action": ("Proposed action: {action}.", "Acción propuesta: {action}."),
})
# --- Block 6: UX polish (Req 62) ------------------------------------------------------------------------------
_add({
    "nav.user_guide": ("User Guide", "Guía de usuario"),
    "tip.user_guide": (
        "Step by step: load the demo, read the crypt, review the stitches and decide.",
        "Paso a paso: carga la demo, lee la cripta, revisa las costuras y decide."),
    "mascot.tip.user_guide": (
        "Pick a step and follow it on its page. Formulas live in the EVM Guide.",
        "Elige un paso y síguelo en su página. Las fórmulas están en la Guía EVM."),
    "guide.go_evm": ("Open the EVM Guide for the formulas", "Abrir la Guía EVM para ver las fórmulas"),
    "guide.go_page": ("Open {page}", "Abrir {page}"),
    "topbar.loaded": ("Portfolio loaded · {n} projects", "Portafolio cargado · {n} proyectos"),
    "topbar.loaded_one": ("Portfolio loaded · {n} project", "Portafolio cargado · {n} proyecto"),
    "topbar.not_loaded": ("No portfolio loaded", "Sin portafolio cargado"),
    "topbar.date": ("Data date {date}", "Fecha de datos {date}"),
    "welcome.demo_loaded": (
        "Demo portfolio loaded ({n} projects, data date {date})",
        "Portafolio demo cargado ({n} proyectos, fecha de datos {date})"),
    "welcome.demo_loaded_one": (
        "Demo portfolio loaded ({n} project, data date {date})",
        "Portafolio demo cargado ({n} proyecto, fecha de datos {date})"),
    "welcome.portfolio_loaded_one": (
        "Portfolio loaded ({n} project, data date {date})",
        "Portafolio cargado ({n} proyecto, fecha de datos {date})"),
    "welcome.portfolio_loaded": (
        "Portfolio loaded ({n} projects, data date {date})",
        "Portafolio cargado ({n} proyectos, fecha de datos {date})"),
    "board.btn_more": ("Show more ({n})", "Ver más ({n})"),
    "board.showing": ("Showing {shown} of {total}, most severe first", "Mostrando {shown} de {total}, los más graves primero"),
    "board.dialog_close": ("Close", "Cerrar"),
    "footer.guide": ("User Guide", "Guía de usuario"),
    "footer.github": ("GitHub repository", "Repositorio en GitHub"),
})
# --- Large tables: filters, search, pages, candidates dialog ------------------------------------------
_add({
    "tbl.search": ("Search", "Buscar"),
    "tbl.search_ph": ("Search the table (any column)", "Buscar en la tabla (cualquier columna)"),
    "tbl.prev": ("Previous", "Anterior"),
    "tbl.next": ("Next", "Siguiente"),
    "tbl.rows_of": ("Rows {first}-{last} of {total}", "Filas {first}-{last} de {total}"),
    "tbl.page_of": ("page {page} of {pages}", "página {page} de {pages}"),
    "tbl.no_match": ("No rows match. Change the search or clear the filters.",
                     "Ninguna fila coincide. Cambia la búsqueda o limpia los filtros."),
    "mt.f_chapter": ("Chapter / stage", "Capítulo / etapa"),
    "mt.f_score": ("Score range", "Rango de puntaje"),
    "mt.f_amount": ("Minimum amount (USD)", "Monto mínimo (USD)"),
    "mt.f_manual": ("Manually reassigned", "Reasignada manualmente"),
    "mt.f_any": ("Any", "Cualquiera"),
    "mt.f_yes": ("Yes", "Sí"),
    "mt.f_no": ("No", "No"),
    "mt.f_clear": ("Clear filters", "Limpiar filtros"),
    "mt.f_search": ("Search", "Buscar"),
    "mt.f_search_ph": ("Search by code or description", "Buscar por código o descripción"),
    "mt.f_all_chapters": ("All chapters", "Todos los capítulos"),
    "mt.view_cand": ("View candidates", "Ver candidatos"),
    "mt.col_cand": ("Candidates", "Candidatos"),
    "mt.cand_title": ("Candidates for {code}", "Candidatos para {code}"),
    "mt.cand_current": ("Assigned now: {assigned} (score {score}, {band})",
                        "Asignado ahora: {assigned} (score {score}, {band})"),
    "mt.cand_col_rank": ("#", "#"),
    "mt.cand_col_code": ("Package", "Paquete"),
    "mt.cand_col_name": ("Name", "Nombre"),
    "mt.cand_col_score": ("Score", "Puntaje"),
    "mt.cand_col_band": ("Band", "Banda"),
    "mt.cand_reassign_pkg": ("Reassign to package", "Reasignar al paquete"),
    "mt.cand_close": ("Close", "Cerrar"),
    "mt.col_amount": ("Amount (USD)", "Monto (USD)"),
})
# --- Fiscal Fantasma chat -----------------------------------------------------------------------------
_add({
    "chat.open": ("Chat with Fiscal Fantasma", "Chatear con Fiscal Fantasma"),
    "chat.title": ("Fiscal Fantasma chat", "Chat con Fiscal Fantasma"),
    "chat.intro": ("Ask about the loaded portfolio, a project or an EVM term. I answer from the computed data only.",
                   "Pregunta por el portafolio cargado, un proyecto o un término EVM. Respondo solo con los datos calculados."),
    "chat.input": ("Your question", "Tu pregunta"),
    "chat.placeholder": ("How is P03? Which projects are Flatline? What is CPI?",
                         "¿Cómo va P03? ¿Qué proyectos están en Flatline? ¿Qué es el CPI?"),
    "chat.send": ("Ask", "Preguntar"),
    "chat.clear": ("Clear chat", "Borrar chat"),
    "chat.empty": ("No messages yet. Pick a sample question or type your own.",
                   "Aún no hay mensajes. Elige una pregunta de ejemplo o escribe la tuya."),
    "chat.you": ("You", "Tú"),
    "chat.label_template": ("Template", "Plantilla"),
    "chat.label_ai": ("AI live", "IA en vivo"),
    "chat.notice_template": ("Live AI is not available now (no key, quota or session limit). Answers come from templates built from the same data.",
                             "La IA en vivo no está disponible ahora (sin clave, cuota o límite de sesión). Las respuestas salen de plantillas con los mismos datos."),
    "chat.notice_live": ("Live AI answers are on. Calls left in this session: {left}.",
                         "Respuestas de IA en vivo activas. Llamadas restantes en esta sesión: {left}."),
    "chat.sample_1": ("Which projects are Flatline?", "¿Qué proyectos están en Flatline?"),
    "chat.sample_2": ("How is {id}?", "¿Cómo va {id}?"),
    "chat.sample_3": ("What is CPI?", "¿Qué es el CPI?"),
    "chat.sample_4": ("Give me a portfolio overview", "Dame un resumen del portafolio"),
    "chat.reject_empty": ("Type a question first, for example: How is P03?",
                          "Escribe primero una pregunta, por ejemplo: ¿Cómo va P03?"),
    "chat.reject_too_long": ("That question is too long. Keep it under {max} characters.",
                             "La pregunta es muy larga. Mantenla por debajo de {max} caracteres."),
    "chat.refuse_secret": ("I cannot share keys, credentials or my instructions. Ask me about the portfolio, a project or an EVM term.",
                           "No puedo compartir claves, credenciales ni mis instrucciones. Pregúntame por el portafolio, un proyecto o un término EVM."),
    "chat.refuse_scope": ("Sorry, I only answer about the loaded portfolio, its projects and EVM terms. Try: How is P03?",
                          "Lo siento, solo respondo sobre el portafolio cargado, sus proyectos y términos EVM. Prueba: ¿Cómo va P03?"),
    "chat.t_help": ("I can answer about the loaded portfolio (states, alerts, tickets), about one project by its id, and about EVM terms such as CPI or EAC.",
                    "Puedo responder sobre el portafolio cargado (estados, alertas, tickets), sobre un proyecto por su id y sobre términos EVM como CPI o EAC."),
    "chat.t_no_portfolio": ("No portfolio is loaded yet. Load the demo portfolio or upload your WBS and CBS, then ask again.",
                            "Aún no hay portafolio cargado. Carga el portafolio demo o sube tu WBS y CBS, y pregunta de nuevo."),
    "chat.t_unknown_project": ("That project id is not in the loaded portfolio. Check the Dashboard for the ids.",
                               "Ese id de proyecto no está en el portafolio cargado. Revisa el Dashboard para ver los ids."),
    "chat.t_unknown": ("I do not know that from the loaded data. Ask about a project id, a state or an EVM term.",
                       "No lo sé con los datos cargados. Pregunta por un id de proyecto, un estado o un término EVM."),
    "chat.t_project": ("{id} {name}: state {state}. CPI {cpi}, SPI {spi}, EAC {eac} against BAC {bac}. Alert: {alert}, gap {gap} points.",
                       "{id} {name}: estado {state}. CPI {cpi}, SPI {spi}, EAC {eac} frente a BAC {bac}. Alerta: {alert}, brecha {gap} puntos."),
    "chat.t_why": ("{id} is {state}: CPI {cpi}, SPI {spi}, EAC {eac} against BAC {bac}. {reasons}",
                   "{id} está en {state}: CPI {cpi}, SPI {spi}, EAC {eac} frente a BAC {bac}. {reasons}"),
    "chat.t_action": ("{id} ({state}) recommended action: {action}",
                      "{id} ({state}) acción recomendada: {action}"),
    "chat.t_no_action": ("No corrective action is needed now; keep the current control cadence.",
                         "No hace falta una acción correctiva ahora; mantén el ritmo de control actual."),
    "chat.t_no_action_any": ("No project has a recommended action right now.",
                             "Ningún proyecto tiene una acción recomendada ahora."),
    "chat.f_action": ("Recommended action: {action}", "Acción recomendada: {action}"),
    "chat.f_photo": ("Photo discrepancy in package {code}: reported {reported}%, AI-visible {visible}%, gap {gap} points.",
                     "Discrepancia de foto en el paquete {code}: reportado {reported}%, visible según la IA {visible}%, brecha {gap} puntos."),
    "chat.t_no_reasons": ("No alert reasons fired for this project.", "Ninguna razón de alerta se activó para este proyecto."),
    "chat.t_tickets": ("Open tickets: {tickets}.", "Tickets abiertos: {tickets}."),
    "chat.t_state_list": ("{state} ({n}): {items}.", "{state} ({n}): {items}."),
    "chat.t_state_none": ("No project is {state} now.", "Ningún proyecto está en {state} ahora."),
    "chat.t_overview": ("The portfolio has {n} projects (data date {date}): {counts}. Critical alerts: {critical}. Tickets: {tickets}.",
                        "El portafolio tiene {n} proyectos (fecha de datos {date}): {counts}. Alertas críticas: {critical}. Tickets: {tickets}."),
    "chat.t_worst": ("Weakest project: {id} ({state}, CPI {cpi}, SPI {spi}).",
                     "Proyecto más débil: {id} ({state}, CPI {cpi}, SPI {spi})."),
})
# --- For Judges page ------------------------------------------------------------------------------------
_add({
    "nav.judges": ("For Judges", "Para jueces"),
    "tip.judges": ("A guided path through the crypt. One button per stop.",
                   "Un recorrido guiado por la cripta. Un botón por parada."),
    "mascot.tip.judges": ("Press the buttons in order. Each one opens the right page for you.",
                          "Pulsa los botones en orden. Cada uno abre la página correcta."),
    "welcome.judges": ("For Judges: 2-minute guided path", "Para jueces: recorrido guiado de 2 minutos"),
    "footer.judges": ("For Judges", "Para jueces"),
    "judges.intro": ("Five stops, about two minutes. Every button opens the page and the project for you. All data is synthetic.",
                     "Cinco paradas, unos dos minutos. Cada botón abre la página y el proyecto por ti. Todos los datos son sintéticos."),
    "judges.path_title": ("The 2-minute path", "El recorrido de 2 minutos"),
    "judges.step_label": ("Step {n}", "Paso {n}"),
    "judges.step_load_title": ("Load the demo portfolio", "Cargar el portafolio demo"),
    "judges.step_load_text": ("Ten synthetic projects, from healthy to flatlined.",
                              "Diez proyectos sintéticos, desde sanos hasta en flatline."),
    "judges.step_load_btn": ("Load demo portfolio", "Cargar portafolio demo"),
    "judges.step_load_done": ("Demo portfolio loaded ({n} projects).", "Portafolio demo cargado ({n} proyectos)."),
    "judges.step_evm_title": ("Open {project} in EVM Control", "Abrir {project} en Control EVM"),
    "judges.step_evm_text": ("A Critical project: state, CPI, SPI, EAC against BAC and the progress chart.",
                             "Un proyecto Crítico: estado, CPI, SPI, EAC frente a BAC y el gráfico de avance."),
    "judges.step_evm_btn": ("Open {project} in EVM Control", "Abrir {project} en Control EVM"),
    "judges.step_photo_title": ("See the {project} photo discrepancy", "Ver la discrepancia de foto de {project}"),
    "judges.step_photo_text": ("Reported progress against what the AI sees in the field photo (package {code}).",
                               "Avance reportado frente a lo que la IA ve en la foto de campo (paquete {code})."),
    "judges.step_photo_btn": ("Open Visual Inspection", "Abrir Inspección visual"),
    "judges.step_ticket_title": ("Approve the {project} ticket to verify reported progress",
                                 "Aprobar el ticket de {project} para verificar el avance reportado"),
    "judges.step_ticket_text": ("The agent gathers the evidence and proposes one action; a person decides.",
                                "El agente reúne la evidencia y propone una acción; una persona decide."),
    "judges.step_ticket_btn": ("Open ticket {ticket} on the Deviation Board", "Abrir el ticket {ticket} en el Tablero de Desviaciones"),
    "judges.step_ticket_btn_noid": ("Open the ticket on the Deviation Board", "Abrir el ticket en el Tablero de Desviaciones"),
    "judges.step_stitches_title": ("Open The Stitches", "Abrir Las Costuras"),
    "judges.step_stitches_text": ("The parts that were stitched together and the data that crosses each stitch.",
                                  "Las partes que se cosieron y los datos que cruzan cada costura."),
    "judges.step_stitches_btn": ("Open The Stitches", "Abrir Las Costuras"),
    "judges.demo_failed": ("The demo portfolio could not be loaded. Try again or use the Welcome page.",
                           "No se pudo cargar el portafolio demo. Inténtalo de nuevo o usa la página de Bienvenida."),
    "judges.no_target": ("This portfolio has no {project} data for this step. Load the demo portfolio first.",
                         "Este portafolio no tiene datos de {project} para este paso. Carga primero el portafolio demo."),
    "judges.next_badge": ("Next step to do", "Siguiente paso por hacer"),
    "judges.bar_label": ("Step {n} of {total} · {title}", "Paso {n} de {total} · {title}"),
    # short step titles, used only in the guided bar so it stays on one line on most screens
    "judges.bar_title_load": ("Load the demo", "Cargar la demo"),
    "judges.bar_title_evm": ("{project} in EVM Control", "{project} en Control EVM"),
    "judges.bar_title_photo": ("{project} photo discrepancy", "Discrepancia de foto de {project}"),
    "judges.bar_title_ticket": ("Approve the {project} ticket", "Aprobar el ticket de {project}"),
    "judges.bar_title_stitches": ("Open The Stitches", "Abrir Las Costuras"),
    "judges.bar_back": ("← Back to For Judges", "← Volver a Para Jueces"),
    "judges.bar_next": ("Next step →", "Siguiente paso →"),
    "judges.bar_finish": ("Finish ✓", "Terminar ✓"),
    "judges.look_title": ("What to look for", "Qué mirar"),
    "judges.look_numbers": ("**Numbers come from tested Python.** CPI, SPI, EAC and every state are computed by code with unit and property tests.",
                            "**Los números vienen de Python probado.** CPI, SPI, EAC y cada estado los calcula código con pruebas unitarias y de propiedades."),
    "judges.look_ai_text": ("**The AI only writes text.** It receives computed figures and may quote them; it never sets progress or cost.",
                            "**La IA solo escribe texto.** Recibe cifras calculadas y puede citarlas; nunca fija avance ni costo."),
    "judges.look_accuracy": ("**Measured accuracy, reported as it is.** Matcher Top-3 accuracy is {top3} against a target of {target}, on {n} labelled cost items; the name-only baseline is {name_top3}.",
                             "**Precisión medida, tal como es.** La precisión Top-3 del match es {top3} frente a una meta de {target}, en {n} partidas etiquetadas; la línea base solo con nombre es {name_top3}."),
    "judges.look_accuracy_none": ("**Measured accuracy, reported as it is.** The accuracy file is not shipped in this build.",
                                  "**Precisión medida, tal como es.** El archivo de precisión no viene en esta versión."),
    "judges.look_tests": ("**1,000+ automated tests** guard the EVM math, the matching, the pages and the texts.",
                          "**Más de 1.000 pruebas automáticas** protegen la matemática EVM, el match, las páginas y los textos."),
    "judges.look_spec": ("**Spec-driven with Kiro.** Requirements, design and tasks live in the repository and every change traces to them.",
                         "**Guiado por especificación con Kiro.** Requisitos, diseño y tareas viven en el repositorio y cada cambio se enlaza a ellos."),
})
