# Kiro journey

How Kiro was used to build Frankenstein Fiscal for Kiroween 2026. It covers what worked and what did not.
Counts below come from the repository as of 2026-12-01.

## Spec-driven development

The work followed the contract in `docs/00_project_control/SDD_CONTRACT_v1.md`: specification first, design second,
code third, validation always. Each phase had a checkpoint that the owner approved before the next began.

| Phase | File in `.kiro/specs/frankenstein-fiscal-platform/` | Size | What it holds |
| --- | --- | --- | --- |
| Requirements | `requirements.md` | 760 lines, 33 numbered requirements | Acceptance criteria for upload, matching, EVM, change orders, i18n, deployment |
| Design | `design.md` | 988 lines, 53 "Property N" statements | Architecture, SQLite model, module flow, and the correctness properties that became Hypothesis tests |
| Tasks | `tasks.md` | 839 lines, 118 checked and 51 unchecked boxes | Ordered implementation steps, each tied to requirement numbers |

The rule "if a task shows the spec is wrong, update the spec first" was used in practice. Several commits are spec
changes that precede the code: ISO dates, duplicate codes and name-only accuracy (2026-11-29), and the
provider-agnostic LLM client (2026-11-29).

Test files carry the task number and the requirements they check in their first line, for example
`tests/tier1/test_repo_checks.py` ("Task 10.2 ... Requirements: 14.6, 16.2, ..."). The suite currently collects
791 tests.

## Steering files

Four files in `.kiro/steering/` are loaded into every session. Each one limits a different kind of mistake.

| File | What it enforces |
| --- | --- |
| `product.md` | Scope and cut rule: modules 1 to 3 plus diagnosis and dashboard must work before the extras. States "synthetic data only" and "the LLM never computes numbers". |
| `domain-oilgas-evm.md` | EVM formulas, state thresholds, matching bands (0.80 and 0.60), photo discrepancy rule (15 points), diagnosis and report structure, and the shape of real budgets and daily reports. It stops Kiro from inventing domain rules. |
| `tech.md` | Stack, per-session in-memory SQLite, the 1 GB memory limit on Streamlit Community Cloud, shipped caches so the demo needs no model or LLM, and the LLM provider decision. |
| `structure.md` | Logic in `src/`, UI only in `app/`, colors only in `app/theme.py`, English by default with an ES toggle, and no real data in `data/`. |

Where a steering file and the spec disagreed, the contract says the steering file wins. That happened with the data
store (a shared database in the first draft, per-session databases after 2026-11-27).

## Hooks

Two hooks live in `.kiro/hooks/`. Both run a script on save, so the result is deterministic and does not depend on
an LLM reading the file.

- **i18n guard** (`i18n-guard.kiro.hook`): on save of `app/**/*.py` or `src/i18n.py`, runs
  `scripts/check_i18n_keys.py`. It parses `t("...")` calls and `metric_help("...")` calls in `app/` and `src/`,
  expands the glossary keys, and reports any key that is missing from `src/i18n.py` or has no English or Spanish
  text. It was added after raw keys such as `help.ev` and `sr.generate` showed up on the deployed site. Limits: it
  cannot check keys built at run time (29 calls at the moment, listed as "dynamic" in its output), so a mistake in
  those still needs a test or a visual check.
- **Secrets guard** (`secrets-guard.kiro.hook`): on save of any file, runs `scripts/scan_secrets.py`, which scans the
  files git reports as changed for Google API keys, AWS access key ids, AWS secret keys, private key blocks and
  similar tokens. `.streamlit/secrets.toml` and `.env` are skipped because secrets belong there. It complements
  `tests/tier1/test_repo_checks.py`, which does the same scan over the whole repository at test time.

## Permissions

Kiro's shell permissions are set in a user-level file (`permissions.yaml`, created 2026-11-29). There are three
tiers:

- **Allow:** running Python, pytest and Streamlit, read-only commands (`cat`, `grep`, `ls`, `head`, `tail`, `wc`),
  and read-only git (`status`, `diff`, `log`, `show`, `ls-files`).
- **Ask:** every delete (`rm`, `Remove-Item`, `del`, `rmdir`).
- **Deny:** `git commit`, `git push`, `git reset`, `git checkout`, `git rebase`, `git clean`, `sed -i`, and downloads
  (`curl`, `wget`, `iwr`).

The effect is that Kiro prepares changes and the owner reviews and commits them. In this polish pass, for
example, Kiro was blocked from `sed -i` and edited the file with its edit tool instead. The deny list also made
multi-line shell commands with heredocs fail to parse in places, so some scripts were written with the file tool.

## Sessions

Work was split into sessions by block, with the spec and steering files as the shared memory between them:
spec writing and approval (2026-11-27), core engine and matching (2026-11-27 to 2026-11-29), screens and LLM
provider switch (2026-11-29), visual inspection, progress report, site report and cached diagnoses
(2026-11-30), and the polish pass (2026-12-01). A new session starts from the repository and the steering files, not
from the previous conversation, so decisions that mattered were written into `tech.md` or the spec the same day
(for example the model and region decision on 2026-11-29).

## What Kiro did well

- **Turning a domain brief into a testable spec.** The EVM formulas, thresholds and matching bands in the steering
  file became numbered requirements and then Hypothesis properties (identities, monotonicity, zero denominators,
  BAC by date, PV conservation).
- **Keeping the architecture rules.** The split between `src/` and `app/`, the single color palette and the i18n
  dictionary were respected across many files because steering was always in context.
- **Finding the cause of flaky tests.** The offline run in `test_repo_checks.py` failed only when the whole file
  ran. The cause was that Hypothesis snapshots the active settings profile when `@given` is applied, and the
  profile was registered in a module that some test files imported later. Moving the profile into
  `tests/conftest.py` fixed it.
- **Working with an unusual constraint set**: a 1 GB memory limit, shipped caches and a no-network test run.

## What was hard

- **Terminal loops.** Long test runs (the full Tier 1 suite takes about 100 to 180 seconds) and commands that
  failed to parse sometimes led Kiro to retry the same command or poll a running process repeatedly. The fixes were
  to run long jobs in the background with output sent to a file, to keep commands short, and to put non-trivial
  logic in scripts under `scripts/` instead of inline shell.
- **LLM quota and provider changes.** The provider decision changed more than once. Amazon Bedrock was chosen on
  2026-11-27 and Nova Lite as the model on 2026-11-29. The same day the client became provider-agnostic with Gemini
  as the default, after LLM quota and access constraints changed. The cached outputs in `data/synthetic/cache/`
  were produced with a Gemini model, and the generation script is resumable and rate-limit aware so a quota
  stop does not lose finished work. Keeping `tech.md`, the spec and the README consistent after each switch took
  extra passes, and the steering text still describes Bedrock as the decision.
- **Spec drift.** With 33 requirements and 169 task boxes, small spec changes sometimes needed follow-up edits in
  three places (requirements, design, tasks). The "update the spec first" rule helped, but it needed the owner to
  insist on it.
- **Vision accuracy.** The vision model reads low on every demo photo (see "Vision accuracy" in the README). Kiro could
  generate the pipeline and the checks, but judging the photos needed the owner's field experience.
