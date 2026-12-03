"""User guide content (EN/ES), shared by the User Guide page and docs/user-guide.md.
MODULE: user_guide
PURPOSE: One source for the step-by-step guide (Req 62.6). The page draws `sections(lang)`; `markdown(lang)` and
         `document()` build the Markdown file so the page and `docs/user-guide.md` never drift apart.
         No Streamlit import. Formulas are not repeated here: the guide links to the EVM Guide page.
AUTHOR: Frankenstein Fiscal team
VERSION: 1.0
"""
from __future__ import annotations
from dataclasses import dataclass
from src import ux
@dataclass(frozen=True)
class Section:
    key: str               # page key of the page it explains (matches `nav.<key>`)
    title: str
    steps: tuple[str, ...]
_EN: tuple[Section, ...] = (
    Section("welcome", "1. Load the demo", (
        "Open the **Welcome** page. It shows either the line *Demo portfolio loaded* or the **Load demo portfolio** button.",
        "Press **Load demo portfolio**, or press **Start demo** (it loads the demo if needed and opens the Dashboard).",
        "All data is synthetic. Nothing you do is stored after the session ends.",
    )),
    Section("dashboard", "2. Read the Dashboard", (
        "The top bar shows where you are, whether a portfolio is loaded and the data date.",
        "Each project is a card in one of three columns: **Alive**, **Zombie** or **Flatline**.",
        "A card shows progress (EV against BAC), CPI, SPI and EAC. CPI or SPI below 1.00 means the project costs more or runs later than planned.",
        "Press **View details** to open the project in EVM Control. The alert list under the cards shows what needs attention first.",
    )),
    Section("project_upload", "3. Upload your own project", (
        "Open **Project Upload**, choose your WBS schedule and CBS budget files (CSV or Excel, fixed schema) and press upload.",
        "Fix any error the page lists. The semantic match runs right after a valid upload.",
    )),
    Section("semantic_match", "4. Review the matches", (
        "Open **Semantic Match**. Every cost item is assigned to one work package with a score and a band: high, review or unmatched.",
        "The table opens on the first project. Use the filters (project, band, chapter, score range, minimum amount, manually reassigned) and the search box; **Clear filters** resets them. Tables show 25 rows per page, with the code column and the header fixed while you scroll.",
        "Press **View candidates** on a row to open its top-3 candidates and scores, and pick another package when the first one is wrong.",
        "Unmatched items still count in the project actual cost. Reassign them to see the effect on EVM.",
    )),
    Section("evm_control", "5. Read EVM and alerts", (
        "Open **EVM Control** and choose a project (or press **View details** on the Dashboard).",
        "Read the state, then PV, EV, AC, CPI, SPI, EAC and VAC. Hover a metric for a plain-words explanation.",
        "The progress chart compares planned and actual progress. The alert panel gives the reasons and one recommended action.",
        "The text diagnosis only quotes computed numbers. For the formulas, open the **EVM Guide** page.",
    )),
    Section("visual_inspection", "6. Check photos", (
        "Open **Visual Inspection** and choose a project and package with a field photo.",
        "The page compares the visible progress estimated by the AI with the reported progress.",
        "A gap above 15 points is flagged as a discrepancy. Treat it as evidence to check on site, not as a correction.",
    )),
    Section("progress_report", "7. Send a progress report", (
        "Open **Progress Report**, pick project and package, enter the reported percent and a comment (a comment is required when the percent goes down).",
        "Attach a photo if you have one. On save, EVM is recomputed and the photo check runs.",
        "Earlier reports stay in the history. They are never overwritten.",
    )),
    Section("deviation_board", "8. Use the Deviation Board", (
        "Open **Deviation Board**. Each deviation is a ticket in **Detected**, **In analysis** or **Ready for review**.",
        "Each column shows the 8 most severe tickets. Press **Show more** to see the rest. The count in the heading is the full count.",
        "Press **Run agent** on a card, or **Analyse all**, so the ghost gathers evidence and proposes one action.",
        "Press **Details** to open the ticket in a window: evidence, proposed action, rationale and text source (AI cached, AI live or Template).",
        "For tickets in Ready for review, press **Approve** or **Reject**. Your decision goes to the decision log at the bottom of the page.",
    )),
    Section("site_report", "9. Export reports", (
        "Open **Site Report**, choose a project and generate the weekly report. Every number comes from computed data.",
        "Download it as Markdown, HTML, Word or Excel. The file carries a traceability block with the data date and the text source.",
    )),
    Section("evm_guide", "10. Ask Fiscal Fantasma", (
        "Press **Chat with Fiscal Fantasma** in the sidebar entry *Ask Fiscal Fantasma* or in the floating ghost at the bottom right.",
        "Ask in English or Spanish about the loaded portfolio, one project or an EVM term, for example *How is P03?*, *Which projects are Flatline?* or *What is CPI?*.",
        "Answers use only computed data. A tag shows the source: **AI live** (written by the AI from that data) or **Template** (built by the app when the AI is not available). If the data does not cover a question, the ghost says it does not know; questions outside the portfolio get a short refusal.",
    )),
)
_ES: tuple[Section, ...] = (
    Section("welcome", "1. Cargar la demo", (
        "Abre la página **Bienvenida**. Muestra la línea *Portafolio demo cargado* o el botón **Cargar portafolio demo**.",
        "Pulsa **Cargar portafolio demo**, o pulsa **Iniciar demo** (carga la demo si hace falta y abre el Panel).",
        "Todos los datos son sintéticos. Nada de lo que hagas se guarda al terminar la sesión.",
    )),
    Section("dashboard", "2. Leer el Panel", (
        "La barra superior muestra dónde estás, si hay un portafolio cargado y la fecha de datos.",
        "Cada proyecto es una tarjeta en una de tres columnas: **Alive** (vivo), **Zombie** o **Flatline**.",
        "La tarjeta muestra avance (EV frente a BAC), CPI, SPI y EAC. Un CPI o SPI menor que 1.00 significa que el proyecto cuesta más o va más tarde que lo planificado.",
        "Pulsa **Ver detalle** para abrir el proyecto en Control EVM. La lista de alertas bajo las tarjetas muestra qué atender primero.",
    )),
    Section("project_upload", "3. Cargar tu propio proyecto", (
        "Abre **Carga de proyecto**, elige tus archivos de cronograma WBS y presupuesto CBS (CSV o Excel, esquema fijo) y pulsa cargar.",
        "Corrige cualquier error que la página liste. El match semántico corre justo después de una carga válida.",
    )),
    Section("semantic_match", "4. Revisar los matches", (
        "Abre **Match semántico**. Cada partida de costo se asigna a un paquete de trabajo con un puntaje y una banda: alta, revisión o sin asignar.",
        "La tabla abre en el primer proyecto. Usa los filtros (proyecto, banda, capítulo, rango de score, monto mínimo, reasignada manualmente) y el buscador; **Limpiar filtros** los reinicia. Las tablas muestran 25 filas por página, con la columna de código y el encabezado fijos al desplazarte.",
        "Pulsa **Ver candidatos** en una fila para abrir sus 3 mejores candidatos con sus scores, y elige otro paquete cuando el primero sea incorrecto.",
        "Las partidas sin asignar igual cuentan en el costo real del proyecto. Reasígnalas para ver el efecto en el EVM.",
    )),
    Section("evm_control", "5. Leer el EVM y las alertas", (
        "Abre **Control EVM** y elige un proyecto (o pulsa **Ver detalle** en el Panel).",
        "Lee el estado y luego PV, EV, AC, CPI, SPI, EAC y VAC. Pasa el cursor sobre una métrica para ver una explicación en palabras simples.",
        "El gráfico de avance compara el avance planificado y el real. El panel de alertas da las razones y una acción recomendada.",
        "El diagnóstico en texto solo cita números calculados. Para las fórmulas, abre la página **Guía EVM**.",
    )),
    Section("visual_inspection", "6. Revisar fotos", (
        "Abre **Inspección visual** y elige un proyecto y un paquete con foto de campo.",
        "La página compara el avance visible estimado por la IA con el avance reportado.",
        "Una brecha mayor a 15 puntos se marca como discrepancia. Tómala como evidencia para verificar en obra, no como corrección.",
    )),
    Section("progress_report", "7. Enviar un parte de avance", (
        "Abre **Parte de avance**, elige proyecto y paquete, e ingresa el porcentaje reportado y un comentario (el comentario es obligatorio si el porcentaje baja).",
        "Adjunta una foto si la tienes. Al guardar, se recalcula el EVM y corre la revisión de la foto.",
        "Los partes anteriores quedan en el historial. Nunca se sobrescriben.",
    )),
    Section("deviation_board", "8. Usar el Tablero de Desviaciones", (
        "Abre **Tablero de Desviaciones**. Cada desviación es un ticket en **Detectados**, **En análisis** o **Listos para revisión**.",
        "Cada columna muestra los 8 tickets más graves. Pulsa **Ver más** para ver el resto. El número del encabezado es el total.",
        "Pulsa **Ejecutar agente** en una tarjeta, o **Analizar todos**, para que el fantasma reúna evidencia y proponga una acción.",
        "Pulsa **Detalle** para abrir el ticket en una ventana: evidencia, acción propuesta, justificación y origen del texto (IA en caché, IA en vivo o Plantilla).",
        "En los tickets listos para revisión, pulsa **Aprobar** o **Rechazar**. Tu decisión queda en el registro de decisiones al final de la página.",
    )),
    Section("site_report", "9. Exportar reportes", (
        "Abre **Reporte de obra**, elige un proyecto y genera el reporte semanal. Cada número viene de datos calculados.",
        "Descárgalo en Markdown, HTML, Word o Excel. El archivo lleva un bloque de trazabilidad con la fecha de datos y el origen del texto.",
    )),
    Section("evm_guide", "10. Preguntar a Fiscal Fantasma", (
        "Pulsa **Chatear con Fiscal Fantasma** en la entrada *Pregunta a Fiscal Fantasma* de la barra lateral o en el fantasma flotante abajo a la derecha.",
        "Pregunta en inglés o en español por el portafolio cargado, un proyecto o un término EVM, por ejemplo *¿Cómo va P03?*, *¿Qué proyectos están en Flatline?* o *¿Qué es el CPI?*.",
        "Las respuestas usan solo datos calculados. Una etiqueta indica el origen: **IA en vivo** (escrita por la IA con esos datos) o **Plantilla** (armada por la app cuando la IA no está disponible). Si los datos no cubren una pregunta, el fantasma dice que no sabe; las preguntas ajenas al portafolio reciben una negativa breve.",
    )),
)
_TEXT = {
    "en": {"title": "User Guide", "intro": "Frankenstein Fiscal reads your schedule (WBS) and budget (CBS), measures earned value, "
           "checks field photos and tells you which projects are dying and what to do. Follow these steps in order, or jump to "
           "the page you need. All figures come from tested Python code. The AI only writes the text.",
           "formulas": "Formulas and definitions (CPI, SPI, EAC, TCPI): see the EVM Guide page.",
           "formulas_doc": "Formulas and definitions (CPI, SPI, EAC, TCPI): see the **EVM Guide** page in the app.",
           "lang_note": "Switch the language with the EN/ES toggle in the sidebar."},
    "es": {"title": "Guía de usuario", "intro": "Frankenstein Fiscal lee tu cronograma (WBS) y tu presupuesto (CBS), mide el valor ganado, "
           "revisa fotos de campo y te dice qué proyectos se están muriendo y qué hacer. Sigue estos pasos en orden, o ve directo "
           "a la página que necesitas. Todas las cifras vienen de código Python probado. La IA solo escribe el texto.",
           "formulas": "Fórmulas y definiciones (CPI, SPI, EAC, TCPI): mira la página Guía EVM.",
           "formulas_doc": "Fórmulas y definiciones (CPI, SPI, EAC, TCPI): mira la página **Guía EVM** en la app.",
           "lang_note": "Cambia el idioma con el selector EN/ES de la barra lateral."},
}
def sections(lang: str) -> tuple[Section, ...]:
    return _ES if lang == "es" else _EN
def text(lang: str, key: str) -> str:
    return _TEXT["es" if lang == "es" else "en"][key]
def markdown(lang: str, level: int = 1) -> str:
    """The whole guide in one language as Markdown (headings start at `level`)."""
    h1, h2 = "#" * level, "#" * (level + 1)
    out = [f"{h1} {text(lang, 'title')}", "", text(lang, "intro"), ""]
    for sec in sections(lang):
        out += [f"{h2} {sec.title}", ""] + [f"{n}. {s}" for n, s in enumerate(sec.steps, start=1)] + [""]
    out += [text(lang, "formulas_doc"), "", text(lang, "lang_note"), ""]
    return "\n".join(out)
def document() -> str:
    """Content of docs/user-guide.md: English, then Spanish. A test checks the file equals this."""
    return (markdown("en") + "\n---\n\n" + markdown("es")).rstrip("\n") + "\n" \
        + f"\n---\n\nBuilt with Kiro by {ux.AUTHOR_NAME} · {ux.GITHUB_URL}\n"
