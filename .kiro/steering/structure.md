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
│   └── config.toml      # Fiscal Fantasma dark theme, hides the default file-name menu
├── app/
│   ├── Home.py                      # Dashboard: profile card, Portfolio_Board, Table view
│   ├── theme.py                     # PALETTE, CSS, Plotly template (single source of colors)
│   ├── chrome.py                    # icon sidebar, EN/ES toggle, header, profile card, ghost tip, footer
│   ├── ui_helpers.py, charts.py, session.py
│   └── pages/                       # English file names; menu labels come from src/i18n.py
│       ├── 1_Project_Upload.py
│       ├── 2_Semantic_Match.py
│       ├── 3_EVM_Control.py
│       ├── 4_Visual_Inspection.py
│       ├── 5_Progress_Report.py
│       └── 6_Site_Report.py
├── src/
│   ├── config.py        # thresholds, model names, license name
│   ├── i18n.py          # EN/ES strings, English by default
│   ├── profile.py       # Session_Profile rules (name, role, initials; no storage)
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
│   ├── generate_synthetic.py
│   └── generate_output_cache.py   # resumable, rate-limit aware (--status, --pause)
├── tests/
├── docs/
│   ├── 00_project_control/   # SDD contract
│   ├── kiro-spec-prompt.md
│   └── kiro-journey.md       # daily log of how Kiro was used
└── README.md
```

Rules:
- Logic in `src/`, UI only in `app/`. Pages call `src/` functions; no business logic in pages.
- Page files and every UI string default to English. Spanish only through the EN/ES toggle (`src/i18n.py`); the sidebar menu is drawn by `app/chrome.py`, not by Streamlit's file-name menu.
- Colors live only in `app/theme.py` (`PALETTE`). No hex color elsewhere in `app/`.
- The Session_Profile (display name and role) lives only in `st.session_state`: no password, no stored personal data, never sent to the LLM.
- Never put real company data in `data/`. Session databases live in memory (no shared `data/app.db`); any local `.db` file stays git-ignored.
