---
inclusion: always
---

# Project structure

```
frankenstein-fiscal/
├── .kiro/
│   ├── steering/        # product, domain, tech, structure rules (this folder)
│   ├── specs/           # Kiro specs: requirements.md, design.md, tasks.md
│   └── hooks/           # Kiro agent hooks
├── .streamlit/
│   └── config.toml      # dark Halloween theme
├── app/
│   ├── Home.py                      # portfolio dashboard + Fiscal Fantasma
│   └── pages/
│       ├── 1_Carga_de_proyecto.py
│       ├── 2_Match_semantico.py
│       ├── 3_Control_EVM.py
│       ├── 4_Inspeccion_visual.py
│       ├── 5_Parte_de_avance.py
│       └── 6_Reporte_de_obra.py
├── src/
│   ├── config.py        # thresholds, model names
│   ├── db.py            # SQLite schema and access
│   ├── io.py            # load and validate CBS / WBS files
│   ├── matching.py      # CBS→WBS semantic matching
│   ├── evm.py           # EVM metrics + state classification
│   ├── vision.py        # photo vs reported progress
│   ├── diagnosis.py     # LLM diagnosis per project
│   ├── report.py        # LLM site report
│   └── llm.py           # thin LLM client wrapper
├── data/
│   ├── synthetic/       # generated demo data (only synthetic data in the repo)
│   └── photos/          # demo field photos (free-license or AI-generated, labeled)
├── scripts/
│   └── generate_synthetic.py
├── tests/
├── docs/
│   ├── 00_project_control/   # SDD contract
│   ├── kiro-spec-prompt.md
│   └── kiro-journey.md       # daily log of how Kiro was used
└── README.md
```

Rules:
- Logic in `src/`, UI only in `app/`. Pages call `src/` functions; no business logic in pages.
- Never put real company data in `data/`. Session databases live in memory (no shared `data/app.db`); any local `.db` file stays git-ignored.
