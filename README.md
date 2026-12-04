# Frankenstein Fiscal 🧟‍♀️⚡

**AI that haunts over-budget projects.**
An AI project inspector for oil & gas capital projects that stitches together NLP, computer vision and earned value analytics to flag dying projects before they flatline.

*Inspector de proyectos con IA para proyectos de capital de oil & gas: une NLP, visión por computadora y análisis de valor ganado (EVM) para detectar proyectos que se están muriendo antes de que hagan flatline.*

Built for **Kiroween 2026** — category **Frankenstein** — with [Kiro](https://kiro.dev).

**Live app:** https://frankenstein-fiscal.streamlit.app · **For judges (2-minute path):** https://frankenstein-fiscal.streamlit.app/For_Judges · **Demo video (2:10):** https://youtu.be/UYMhJwQusWg

## The problem
In a capital project portfolio, cost (CBS) and progress (WBS) live in different systems. Crossing them is manual, so overruns are detected after they happen.

## What it does
| Part | Technology | Output |
| --- | --- | --- |
| Text → decision | Multilingual sentence embeddings | Each cost item matched to its WBS package |
| Data → insight | Earned Value Management | CPI, SPI, EAC per project |
| Image → decision | Vision LLM | Field photo vs reported progress |
| Diagnosis | LLM (quotes computed numbers only) | Why the project is Alive, Zombie or Flatline |

New here? Read the [User Guide](docs/user-guide.md) (English and Spanish). It is also the **User Guide** page in the app.

## Value and market
**Who uses it:** field inspectors (fiscales) and the project management offices (PMOs) of capital projects in
energy and infrastructure in Latin America, who manage between 10 and 40 projects at a time.

**The pain:** cost, schedule and field photos live in separate systems. Crossing them by hand is slow, so overruns
and overstated progress are found after they happen. Frankenstein Fiscal reads the three together: it matches each
cost item to its work package, measures earned value, checks photos against reported progress, raises a variance
alert per project and writes the site report.

**The measurable part is the match.** Matching each cost line to the right work package is the step that people
do by hand. The table compares the two ways of embedding a work package: its name alone (the baseline) and its name
plus its scope description.

<!-- VALUE:START -->
| Matching method | Top-3 accuracy |
| --- | --- |
| Name plus scope description | 91.5% |
| Name only (baseline) | 60.5% |
| Difference | +31.0 points |

Top-3 accuracy is the share of cost items whose correct work package is among the three suggestions. Adding the scope description of each work package moves it from 60.5% to 91.5%, a gain of 31.0 points, measured on 306 synthetic cost items against a known ground truth.
<!-- VALUE:END -->

All data in this repository is synthetic. These figures come from the Demo_Portfolio, not from real projects.

## How it was built with Kiro
Frankenstein Fiscal was built spec first with Kiro: requirements, then design, then tasks, executed task by task with
tests. The numbers below are computed from the repository by `scripts/readme_facts.py`, so they are never typed by
hand. The full account, including what was hard, is in [docs/kiro-journey.md](docs/kiro-journey.md). The
[`.kiro/`](.kiro/) folder is part of the repository on purpose.

<!-- KIRO:START -->
- **Spec** (`.kiro/specs/frankenstein-fiscal-platform/`): 62 requirements in `requirements.md`, 58 correctness properties in `design.md`, and 189 of 251 tasks done in `tasks.md`.
- **Hooks** (2, in `.kiro/hooks/`):
  - **i18n guard**: When a file in app/ or src/i18n.py is saved, check that every i18n key used in app/ exists in src/i18n.py with both EN and ES text, and report missing keys.
  - **secrets guard**: When any file is saved, scan the changed files for API-key patterns (Google AIza..., AWS AKIA... / aws_secret..., private keys) and warn if one is found outside .streamlit/secrets.toml.
- **Steering** (4 files, in `.kiro/steering/`):
  - `domain-oilgas-evm.md`: EVM formulas, Alive/Zombie/Flatline thresholds, matching bands and report rules; the LLM never computes a number
  - `product.md`: scope, the cut rule and the non-negotiables: synthetic data only, every screen works end to end
  - `structure.md`: logic in `src/`, UI only in `app/`, English by default, colors only in `app/theme.py`
  - `tech.md`: stack, the 1 GB memory limit, one in-memory database per session, the LLM provider and conventions
- **Tests**: 1410 collected by pytest. Run them with `python -m pytest -q` (no network and no credentials needed).
<!-- KIRO:END -->

## Run locally
```bash
python -m venv .venv
.venv\Scripts\activate        # Windows (macOS/Linux: source .venv/bin/activate)
pip install -r requirements.txt
copy .env.example .env         # optional: add an LLM key; the demo works without one
streamlit run app/Home.py
```
Run the tests with `python -m pytest -q`. They need no network and no credentials.

The interface is in English. Use the EN/ES toggle in the sidebar to switch to Spanish.
The app opens on a Welcome page that never gates anything: every module is in the sidebar from the first
second and every page opens directly by its URL (for example `/EVM_Control`). "Start demo" is an optional
shortcut that loads the synthetic portfolio. The Dashboard offers an optional card to set a display name and a
role (Project Manager, Field Inspector or Cost Controller) or skip as Guest. There is no password and no account: the profile
lives only in your browser session and is never stored or sent to the language model.

## Deploy on Streamlit Community Cloud
1. Push the repository to GitHub and create the app at [share.streamlit.io](https://share.streamlit.io).
2. Set **Main file path** to `app/Home.py` and pick Python 3.11 or newer in the advanced settings.
3. Paste the secrets in the app's **Secrets** box (TOML). `.streamlit/secrets.toml` and `.env` are git-ignored;
   never commit them. The placeholders are listed in `.env.example`.
   ```toml
   LLM_PROVIDER = "gemini"           # or "bedrock"
   GEMINI_API_KEY = "..."
   # only when LLM_PROVIDER = "bedrock":
   AWS_ACCESS_KEY_ID = "..."
   AWS_SECRET_ACCESS_KEY = "..."
   AWS_REGION = "us-east-2"
   ```
4. `requirements.txt` installs the CPU-only PyTorch build through the PyTorch CPU wheel index. The theme comes from
   the committed `.streamlit/config.toml`.
5. Keep the app online until the end of judging (2027-01-29). Open it once before the deadline so it is awake.
6. A scheduled GitHub Action (.github/workflows/keep-awake.yml) opens the app every 5 hours and wakes it if Streamlit Cloud put it to sleep.

### Choosing the language model provider
`LLM_PROVIDER` selects the provider; the code behind `src/llm.py` is the same for both.
- **Gemini (default).** Create a key in [Google AI Studio](https://aistudio.google.com/) and set `GEMINI_API_KEY`.
  The free tier has a low requests-per-minute limit, so cached demo outputs are used wherever possible.
- **Amazon Bedrock.** Set `LLM_PROVIDER=bedrock`, plus `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY` and
  `AWS_REGION` (the AWS Free plan account is locked to `us-east-2`). Use an IAM user that can only call the model:
  ```json
  {"Version": "2012-10-17",
   "Statement": [{"Effect": "Allow", "Action": "bedrock:InvokeModel",
                  "Resource": "arn:aws:bedrock:us-east-2::foundation-model/amazon.nova-lite-v1:0"}]}
  ```
  If you call the model through an inference profile, add that profile's ARN to `Resource`.
Without credentials the app still works: the demo portfolio serves its cached outputs and live actions explain
what is missing.

### Regenerating the caches
Run these on your machine; the results are committed so visitors never trigger them.
```bash
python scripts/generate_synthetic.py --caches                          # synthetic data, then the caches below
python scripts/generate_caches.py                                      # caches only: embeddings, matches, accuracy block
python scripts/generate_output_cache.py --section diagnoses --status   # which diagnoses are missing (no network)
python scripts/generate_output_cache.py --section diagnoses            # generate only the missing ones
```
The diagnoses command is resumable: it keeps every entry that passed the number validator, waits at least
15 seconds between calls, and on a 429 or quota error it saves its progress, prints how many entries remain and
exits with code 3. Run the same command again after the quota resets.

### Memory strategy (about 1 GB on Streamlit Community Cloud)
- The demo portfolio ships precomputed embeddings and matches in `data/synthetic/cache/`, so loading it never
  loads the embedding model.
- `sentence-transformers` and `torch` are imported only inside the live matching function, when a visitor
  uploads their own files, and the model loads once per process.
- If the model cannot load, the data is kept and matching is marked pending instead of crashing.
- Session databases are in memory, one per visitor, with a session limit and an idle timeout.

## Data
All data in this repository is **synthetic**. No real company data is included.

## Author
Montserrat Barba Cardozo — Petroleum & Gas Engineer, Energy Data and AI Specialist (LATAM).

## License
Copyright (c) 2026 Montserrat Barba.

Licensed under the **GNU Affero General Public License v3.0 (AGPL-3.0)**. See [LICENSE](LICENSE).
If you want to use Frankenstein Fiscal in a closed-source or commercial product, contact the author for a commercial license.

## Matcher accuracy

<!-- ACCURACY:START -->
Name plus scope (Work_Package name and Scope_Description), 306 Cost_Items:
- Top1 accuracy: 71.2%
- Top3 accuracy: 91.5% (target 85%, met)

Baseline (comparison): name only (Work_Package name, Scope_Description ignored), 306 Cost_Items:
- Top1 accuracy: 40.5%
- Top3 accuracy: 60.5%

Last cache run: 2026-11-29
<!-- ACCURACY:END -->

The figures above are measured by `scripts/generate_caches.py` against the synthetic ground truth and are
copied here without adjustment. The Match page shows the same numbers while the demo is active. The Top-3
target is 85 percent and applies to the name-plus-scope figure, which meets it. The name-only figure is a
baseline for comparison: it shows what the scope description adds, and it is reported as measured.

### If the Top-3 target is not met
1. Improve the synthetic `scope_description` texts in `scripts/generate_synthetic.py` and the abbreviation list in
   `src/config.py` (for example `Sold.` to `soldadura`).
2. Regenerate the data and the caches: `python scripts/generate_synthetic.py --caches`.
3. Never lower the 85 percent target and never rename or edit a work package to raise a score. The script prints
   the shortfall, and the README and the Match page keep showing the real measured values until the target is met.

## Vision accuracy

Figures computed by `python scripts/vision_accuracy.py` from `data/synthetic/cache/photo_checks.json` (what the
model said) against `visible_progress` in `data/photos/metadata.json` (what the author judged by eye).

- **Sample:** 4 photos (P01, P03, P05, P07). This is a sanity check, not a benchmark.
- **Mean absolute error:** 10.0 percentage points.
- **Bias:** the model reads low. It underestimated visible progress on 4 of 4 photos, by 10.0 points on average.
- **P03 overreport (reported 80%, visible about 5%):** flagged. The model estimated 0%, a 5-point error.
- **False alarm:** P01 was flagged although reported and labelled progress agree (60%). The model estimated 40%,
  so the bias toward "less progress" can raise a flag that a human would not.
- **No missed flag on the other two:** P05 and P07 were not flagged, matching their labels.

Photo checks are a triage signal for a human inspector, not a verdict. A flag means "look at this package", and
the reported progress is never changed by the model. The reference values are the author's own estimates, and the
cached checks come from the model recorded in the cache file (`gemini-3.1-flash-lite`).

## File schemas
All files are CSV or `.xlsx`. Dates are ISO text (`YYYY-MM-DD`); anything else is rejected with the row and column.
All amounts are in USD.
- **WBS file:** `project_id`, `wbs_code`, `wbs_name`, `budget`, `planned_start`, `planned_finish`,
  `percent_complete`. **`scope_description` is optional.** Without it, a package is matched on its name alone.
- **CBS file** (unit-price bill of quantities): `project_id`, `code` (`1.`, `1.1`, `1.1.1`), `description`, `unit`,
  `quantity`, `unit_price`, `total`. Chapters leave `unit`, `quantity` and `unit_price` empty.
- **Change order file** (optional): `project_id`, `wbs_code`, `co_id`, `description`, `amount_usd`, `status`
  (`approved` or `pending`), `date`. **`amount_usd` may be negative** (a deductive order). A package budget plus its
  approved orders cannot fall below zero.
- **Snapshot file** (optional): `project_id`, `wbs_code`, `snapshot_date`, `actual_percent` (0 to 100),
  `actual_cost_usd` (cumulative, not below zero). One row per package and date.

### Current budget and change orders
`BAC_current` at a date d is `BAC_original` plus the sum of the approved change orders dated on or before d.
Pending orders and approved orders dated after the status date are not counted. An approved change order counts
in full, as one step, in both the planned value and `BAC_current` on its own date; it is not spread over time.
The EVM metrics (EV, EAC, VAC, TCPI and the EAC limit for the Flatline state) use `BAC_current` at the status date.
Without change orders, `BAC_current` equals `BAC_original`.

## Known limitations
- **One work package per cost item.** The matcher assigns each cost line to exactly one package and shows the top
  three candidates with their scores for review. In a real project one resource line (for example a motor grader)
  can serve several schedule activities. That many-to-many assignment is out of scope: no cost is split across
  packages.
- **Scores are shown as they are.** Realistic semantic scores often fall between 0.4 and 0.65. The platform shows the
  score, the band (High 0.80 or more, Review 0.60 to 0.80, Unmatched below 0.60) and a manual reassignment control
  instead of hiding weak matches. Unmatched items still count in the project's actual cost.
- **Synthetic data only.** Every project, name, amount and photo in this repository is synthetic.
- **Messages from the data layer stay in English.** The interface, the diagnosis text and the page content follow the
  EN/ES toggle, but a few technical messages returned by the language model client are English only.
