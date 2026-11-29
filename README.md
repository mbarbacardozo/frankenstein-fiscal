# Frankenstein Fiscal 🧟‍♀️⚡

**AI that haunts over-budget projects.**
An AI project inspector for oil & gas capital projects that stitches together NLP, computer vision and earned value analytics to flag dying projects before they flatline.

*Inspector de proyectos con IA para proyectos de capital de oil & gas: une NLP, visión por computadora y análisis de valor ganado (EVM) para detectar proyectos que se están muriendo antes de que hagan flatline.*

Built for **Kiroween 2026** — category **Frankenstein** — with [Kiro](https://kiro.dev).

## The problem
In a capital project portfolio, cost (CBS) and progress (WBS) live in different systems. Crossing them is manual, so overruns are detected after they happen.

## What it does
| Part | Technology | Output |
| --- | --- | --- |
| Text → decision | Multilingual sentence embeddings | Each cost item matched to its WBS package |
| Data → insight | Earned Value Management | CPI, SPI, EAC per project |
| Image → decision | Vision LLM | Field photo vs reported progress |
| Diagnosis | LLM (quotes computed numbers only) | Why the project is Alive, Zombie or Flatline |

## How Kiro was used
- **Steering:** `.kiro/steering/` holds product, O&G/EVM domain rules, tech and structure.
- **Specs:** `.kiro/specs/` requirements → design → tasks, executed task by task.
- **Hooks:** `.kiro/hooks/` run tests on save and validate data files.

## Run locally
```bash
python -m venv .venv
.venv\Scripts\activate        # Windows
pip install -r requirements.txt
copy .env.example .env         # add your LLM API key
streamlit run app/main.py
```

## Data
All data in this repository is **synthetic**. No real company data is included.

## Author
Montserrat — Petroleum & Gas Engineer, Energy Data and AI Specialist (LATAM).

## License
Copyright (c) 2026 Montserrat Barba.

Licensed under the **GNU Affero General Public License v3.0 (AGPL-3.0)**. See [LICENSE](LICENSE).
If you want to use Frankenstein Fiscal in a closed-source or commercial product, contact the author for a commercial license.

## Matcher accuracy

<!-- ACCURACY:START -->
Name plus scope (Work_Package name and Scope_Description), 306 Cost_Items:
- Top1 accuracy: 71.2%
- Top3 accuracy: 91.5% (target 85%, met)

Name only (Work_Package name, Scope_Description ignored), 306 Cost_Items:
- Top1 accuracy: 40.5%
- Top3 accuracy: 60.5% (target 85%, NOT met)

Last cache run: 2026-11-29
<!-- ACCURACY:END -->
