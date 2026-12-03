# User Guide

Frankenstein Fiscal reads your schedule (WBS) and budget (CBS), measures earned value, checks field photos and tells you which projects are dying and what to do. Follow these steps in order, or jump to the page you need. All figures come from tested Python code. The AI only writes the text.

## 1. Load the demo

1. Open the **Welcome** page. It shows either the line *Demo portfolio loaded* or the **Load demo portfolio** button.
2. Press **Load demo portfolio**, or press **Start demo** (it loads the demo if needed and opens the Dashboard).
3. All data is synthetic. Nothing you do is stored after the session ends.

## 2. Read the Dashboard

1. The top bar shows where you are, whether a portfolio is loaded and the data date.
2. Each project is a card in one of three columns: **Alive**, **Zombie** or **Flatline**.
3. A card shows progress (EV against BAC), CPI, SPI and EAC. CPI or SPI below 1.00 means the project costs more or runs later than planned.
4. Press **View details** to open the project in EVM Control. The alert list under the cards shows what needs attention first.

## 3. Upload your own project

1. Open **Project Upload**, choose your WBS schedule and CBS budget files (CSV or Excel, fixed schema) and press upload.
2. Fix any error the page lists. The semantic match runs right after a valid upload.

## 4. Review the matches

1. Open **Semantic Match**. Every cost item is assigned to one work package with a score and a band: high, review or unmatched.
2. The table opens on the first project. Use the filters (project, band, chapter, score range, minimum amount, manually reassigned) and the search box; **Clear filters** resets them. Tables show 25 rows per page, with the code column and the header fixed while you scroll.
3. Press **View candidates** on a row to open its top-3 candidates and scores, and pick another package when the first one is wrong.
4. Unmatched items still count in the project actual cost. Reassign them to see the effect on EVM.

## 5. Read EVM and alerts

1. Open **EVM Control** and choose a project (or press **View details** on the Dashboard).
2. Read the state, then PV, EV, AC, CPI, SPI, EAC and VAC. Hover a metric for a plain-words explanation.
3. The progress chart compares planned and actual progress. The alert panel gives the reasons and one recommended action.
4. The text diagnosis only quotes computed numbers. For the formulas, open the **EVM Guide** page.

## 6. Check photos

1. Open **Visual Inspection** and choose a project and package with a field photo.
2. The page compares the visible progress estimated by the AI with the reported progress.
3. A gap above 15 points is flagged as a discrepancy. Treat it as evidence to check on site, not as a correction.

## 7. Send a progress report

1. Open **Progress Report**, pick project and package, enter the reported percent and a comment (a comment is required when the percent goes down).
2. Attach a photo if you have one. On save, EVM is recomputed and the photo check runs.
3. Earlier reports stay in the history. They are never overwritten.

## 8. Use the Deviation Board

1. Open **Deviation Board**. Each deviation is a ticket in **Detected**, **In analysis** or **Ready for review**.
2. Each column shows the 8 most severe tickets. Press **Show more** to see the rest. The count in the heading is the full count.
3. Press **Run agent** on a card, or **Analyse all**, so the ghost gathers evidence and proposes one action.
4. Press **Details** to open the ticket in a window: evidence, proposed action, rationale and text source (AI cached, AI live or Template).
5. For tickets in Ready for review, press **Approve** or **Reject**. Your decision goes to the decision log at the bottom of the page.

## 9. Export reports

1. Open **Site Report**, choose a project and generate the weekly report. Every number comes from computed data.
2. Download it as Markdown, HTML, Word or Excel. The file carries a traceability block with the data date and the text source.

## 10. Ask Fiscal Fantasma

1. Press **Chat with Fiscal Fantasma** in the sidebar entry *Ask Fiscal Fantasma* or in the floating ghost at the bottom right.
2. Ask in English or Spanish about the loaded portfolio, one project or an EVM term, for example *How is P03?*, *Which projects are Flatline?* or *What is CPI?*.
3. Answers use only computed data. A tag shows the source: **AI live** (written by the AI from that data) or **Template** (built by the app when the AI is not available). If the data does not cover a question, the ghost says it does not know; questions outside the portfolio get a short refusal.

Formulas and definitions (CPI, SPI, EAC, TCPI): see the **EVM Guide** page in the app.

Switch the language with the EN/ES toggle in the sidebar.

---

# Guía de usuario

Frankenstein Fiscal lee tu cronograma (WBS) y tu presupuesto (CBS), mide el valor ganado, revisa fotos de campo y te dice qué proyectos se están muriendo y qué hacer. Sigue estos pasos en orden, o ve directo a la página que necesitas. Todas las cifras vienen de código Python probado. La IA solo escribe el texto.

## 1. Cargar la demo

1. Abre la página **Bienvenida**. Muestra la línea *Portafolio demo cargado* o el botón **Cargar portafolio demo**.
2. Pulsa **Cargar portafolio demo**, o pulsa **Iniciar demo** (carga la demo si hace falta y abre el Panel).
3. Todos los datos son sintéticos. Nada de lo que hagas se guarda al terminar la sesión.

## 2. Leer el Panel

1. La barra superior muestra dónde estás, si hay un portafolio cargado y la fecha de datos.
2. Cada proyecto es una tarjeta en una de tres columnas: **Alive** (vivo), **Zombie** o **Flatline**.
3. La tarjeta muestra avance (EV frente a BAC), CPI, SPI y EAC. Un CPI o SPI menor que 1.00 significa que el proyecto cuesta más o va más tarde que lo planificado.
4. Pulsa **Ver detalle** para abrir el proyecto en Control EVM. La lista de alertas bajo las tarjetas muestra qué atender primero.

## 3. Cargar tu propio proyecto

1. Abre **Carga de proyecto**, elige tus archivos de cronograma WBS y presupuesto CBS (CSV o Excel, esquema fijo) y pulsa cargar.
2. Corrige cualquier error que la página liste. El match semántico corre justo después de una carga válida.

## 4. Revisar los matches

1. Abre **Match semántico**. Cada partida de costo se asigna a un paquete de trabajo con un puntaje y una banda: alta, revisión o sin asignar.
2. La tabla abre en el primer proyecto. Usa los filtros (proyecto, banda, capítulo, rango de score, monto mínimo, reasignada manualmente) y el buscador; **Limpiar filtros** los reinicia. Las tablas muestran 25 filas por página, con la columna de código y el encabezado fijos al desplazarte.
3. Pulsa **Ver candidatos** en una fila para abrir sus 3 mejores candidatos con sus scores, y elige otro paquete cuando el primero sea incorrecto.
4. Las partidas sin asignar igual cuentan en el costo real del proyecto. Reasígnalas para ver el efecto en el EVM.

## 5. Leer el EVM y las alertas

1. Abre **Control EVM** y elige un proyecto (o pulsa **Ver detalle** en el Panel).
2. Lee el estado y luego PV, EV, AC, CPI, SPI, EAC y VAC. Pasa el cursor sobre una métrica para ver una explicación en palabras simples.
3. El gráfico de avance compara el avance planificado y el real. El panel de alertas da las razones y una acción recomendada.
4. El diagnóstico en texto solo cita números calculados. Para las fórmulas, abre la página **Guía EVM**.

## 6. Revisar fotos

1. Abre **Inspección visual** y elige un proyecto y un paquete con foto de campo.
2. La página compara el avance visible estimado por la IA con el avance reportado.
3. Una brecha mayor a 15 puntos se marca como discrepancia. Tómala como evidencia para verificar en obra, no como corrección.

## 7. Enviar un parte de avance

1. Abre **Parte de avance**, elige proyecto y paquete, e ingresa el porcentaje reportado y un comentario (el comentario es obligatorio si el porcentaje baja).
2. Adjunta una foto si la tienes. Al guardar, se recalcula el EVM y corre la revisión de la foto.
3. Los partes anteriores quedan en el historial. Nunca se sobrescriben.

## 8. Usar el Tablero de Desviaciones

1. Abre **Tablero de Desviaciones**. Cada desviación es un ticket en **Detectados**, **En análisis** o **Listos para revisión**.
2. Cada columna muestra los 8 tickets más graves. Pulsa **Ver más** para ver el resto. El número del encabezado es el total.
3. Pulsa **Ejecutar agente** en una tarjeta, o **Analizar todos**, para que el fantasma reúna evidencia y proponga una acción.
4. Pulsa **Detalle** para abrir el ticket en una ventana: evidencia, acción propuesta, justificación y origen del texto (IA en caché, IA en vivo o Plantilla).
5. En los tickets listos para revisión, pulsa **Aprobar** o **Rechazar**. Tu decisión queda en el registro de decisiones al final de la página.

## 9. Exportar reportes

1. Abre **Reporte de obra**, elige un proyecto y genera el reporte semanal. Cada número viene de datos calculados.
2. Descárgalo en Markdown, HTML, Word o Excel. El archivo lleva un bloque de trazabilidad con la fecha de datos y el origen del texto.

## 10. Preguntar a Fiscal Fantasma

1. Pulsa **Chatear con Fiscal Fantasma** en la entrada *Pregunta a Fiscal Fantasma* de la barra lateral o en el fantasma flotante abajo a la derecha.
2. Pregunta en inglés o en español por el portafolio cargado, un proyecto o un término EVM, por ejemplo *¿Cómo va P03?*, *¿Qué proyectos están en Flatline?* o *¿Qué es el CPI?*.
3. Las respuestas usan solo datos calculados. Una etiqueta indica el origen: **IA en vivo** (escrita por la IA con esos datos) o **Plantilla** (armada por la app cuando la IA no está disponible). Si los datos no cubren una pregunta, el fantasma dice que no sabe; las preguntas ajenas al portafolio reciben una negativa breve.

Fórmulas y definiciones (CPI, SPI, EAC, TCPI): mira la página **Guía EVM** en la app.

Cambia el idioma con el selector EN/ES de la barra lateral.

---

Built with Kiro by Montserrat Barba Cardozo · https://github.com/mbarbacardozo/frankenstein-fiscal
