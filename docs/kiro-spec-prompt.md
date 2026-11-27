# Prompt para generar el spec en Kiro

Uso: en Kiro, abre el chat, elige el modo **Spec** y pega el texto de abajo. Revisa `requirements.md` con criterio de fiscal antes de aprobar y pasar a `design.md` y `tasks.md`.

---

Build "Frankenstein Fiscal", an AI project-control platform for oil & gas capital projects, as a Streamlit multipage web app deployed to the cloud. Follow the steering files in .kiro/steering and the process rules in docs/00_project_control/SDD_CONTRACT_v1.md.

The platform has six modules that share one SQLite data store:

1. Carga de proyecto: upload a WBS schedule (work packages with code, name, budget, planned start/finish, physical % complete) and a CBS budget/cost file (cost items with description, amount, project id), as CSV or Excel with a fixed, validated schema; or load the bundled synthetic demo portfolio of 10 projects with one click.
2. Match semántico: runs automatically right after upload. Match every CBS item to its WBS package using multilingual sentence embeddings, with a confidence score and bands (high / review / unmatched). The user can reassign low-confidence items.
3. Control EVM: compute PV, EV, AC, CV, SV, CPI, SPI, EAC, ETC, VAC, TCPI per project and per package with pure, unit-tested Python functions; classify each project as Alive, Zombie or Flatline with configurable thresholds; show a portfolio dashboard (KPI cards per state, projects sorted by severity) and a project detail view with an LLM diagnosis that only quotes computed numbers.
4. Inspección visual: analyze field photos with a vision LLM, estimate visible progress for the linked WBS package and flag a discrepancy when it is more than 15 points below the reported %.
5. Parte de avance: a mobile-friendly form where a field inspector reports date, project, WBS package, % complete, comment and optional photo. Saving it updates the package progress, recomputes EVM and runs the photo check. Keep the full report history.
6. Reporte de obra: generate a structured weekly site report per project with the LLM (state and metrics, progress by package, inspection findings, unmatched cost items, up to 3 recommended actions), shown in the app and downloadable as Markdown and HTML.

Also include:
- A script that generates the synthetic demo dataset (10 projects: pipelines, flowlines, compressor plants, separation batteries; Spanish cost descriptions with field abbreviations), with at least 2 Flatline and 3 Zombie projects, and one demo photo whose visible progress clearly contradicts the reported %.
- A dark Halloween theme with a ghost guide ("Fiscal Fantasma") that explains each page in one line, and friendly, slightly funny error messages that always say what to do next.

Non-functional: synthetic data only; API key from environment/secrets; pytest unit tests plus property-based tests (hypothesis) for EVM math and state classification; deployable on Streamlit Community Cloud; UI in English by default with a Spanish toggle; a demo mode where the bundled portfolio uses precomputed LLM outputs from a cache so judges can explore without live API calls.

Prioritize tasks so that modules 1, 2 and 3 work end to end first; modules 4, 5 and 6 come after.
