---
inclusion: always
---

# Product: Frankenstein Fiscal

## One-liner
An AI project-control platform for oil & gas capital projects. Upload your schedule (WBS) and budget (CBS); the platform matches them semantically, measures earned value, checks field photos, flags dying projects and writes the site report.

## Positioning
Existing construction platforms (e.g. general project-management SaaS in LATAM) **record** data: schedules, logbooks, budgets. Frankenstein Fiscal **reads and diagnoses** it: it crosses cost, progress and photos and explains why a project is dying and what to do. Narrower than a full ERP, deeper in intelligence.

## Hackathon context
- Event: Kiroween 2026 (Devpost). Category: **Frankenstein** (stitch technologies that rarely live together). Also targeting Best Startup Project.
- Internal deadline: 2026-12-03. Official deadline: 2026-12-04 2:00 pm PT. A draft is not entered until Submit is clicked.
- Judging: Potential Impact, Technological Implementation (depth of Kiro usage), Design (complete, polished; "scare me, then make it easy"), Innovation, Presentation (video < 3 min).

## Users
- Field: QC inspectors / site supervisors ("fiscales") who report progress and photos.
- Office: project control engineers and project managers of O&G operators in LATAM, managing 10-40 capital projects.

## Platform modules
| # | Module | What it does |
|---|---|---|
| 1 | Carga de proyecto | Upload WBS schedule and CBS budget (CSV/Excel, fixed schema) or load the synthetic demo portfolio |
| 2 | Match semántico | Runs automatically on upload: each CBS cost item → WBS package with confidence score; user can correct low-confidence matches |
| 3 | Control EVM | PV, EV, AC, CV, SV, CPI, SPI, EAC, VAC per project and package; state Alive / Zombie / Flatline |
| 4 | Inspección visual | Vision LLM compares field photos with reported progress and flags discrepancies |
| 5 | Parte de avance | Field form: project, WBS package, reported %, comment, photo. Saved and immediately verified by module 4; updates module 3 |
| 6 | Reporte de obra | LLM writes the weekly site report per project (status, metrics, findings, actions), downloadable |

The modules share one data store, so a new progress report changes the EVM state and the next site report.

## Halloween theme
- States: **Alive** (vivo), **Zombie** (at risk), **Flatline** (critical).
- A ghost guide ("Fiscal Fantasma") explains each screen in one line.
- Error and empty-state messages with light humor, always saying what to do next.

## Priorities and cut rule
Core (must work end to end): modules 1, 2, 3 + diagnosis text + dashboard.
Extras: modules 4, 5, 6, extra hooks, humor details.
Checkpoint on 2026-11-30 night: if the core does not work end to end, extras wait until it does.

## Non-negotiable principles
- **Synthetic data only.** Never commit real company data.
- **The LLM never computes numbers.** It receives metrics computed by tested Python and must quote them. It never sets progress or cost values.
- Every screen works end to end; no half-built pages in the demo.
