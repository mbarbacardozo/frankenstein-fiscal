# Requirements Document

## Introduction

Frankenstein Fiscal is an AI project-control platform for oil and gas capital projects, built as a Streamlit multipage web app on Streamlit Community Cloud. It stitches together semantic matching (NLP), earned value management (EVM), and vision-based photo checks. The platform contains six modules that share one SQLite data store per user session (each Streamlit session has its own private store):

1. Carga de proyecto (upload)
2. Match semántico (CBS to WBS matching)
3. Control EVM (metrics, state, dashboard, diagnosis)
4. Inspección visual (photo check)
5. Parte de avance (field progress report)
6. Reporte de obra (weekly site report)

**Priority tiers.** Requirements are grouped into two tiers so that the design and tasks phases can sequence work.

- **Tier 1 (priority):** modules 1, 2 and 3, the diagnosis text, the dashboard, the synthetic dataset, and the cross-cutting needs that these depend on (data store, theme, i18n, demo mode, tests, deployment). Tier 1 must work end to end first.
- **Tier 2 (after Tier 1):** modules 4, 5 and 6. Tier 2 starts only when Tier 1 works end to end (SDD Contract, section 5).

**Governing rules.** Steering files in `.kiro/steering` take precedence over this document. The LLM never computes numbers and never sets progress or cost values. Only synthetic data is allowed in the repository. All monetary amounts are in USD. The LLM provider is chosen with `LLM_PROVIDER` (`gemini` by default for now, `bedrock` once the AWS account is activated) and is reached only through the provider-agnostic interface in `src/llm.py`.

**Confirmed assumptions** (confirmed in review):

- A1 (revised, confirmed). PV is a calendarized budget S-curve: each budget line is spread over the planned dates of its matched Work_Package (Requirement 7). The earlier package-level linear PV is the default distribution of that curve (`linear`). Revised 2026-12-01: the default distribution is `s_curve` (Requirement 48).
- A2 (confirmed). The status date is configurable. The demo portfolio uses the fixed status date 2026-11-30, stored with the dataset so results are reproducible. A saved Progress_Report moves the Status_Date of its project to the report date when that date is later (Requirement 21.15), so that PV, EV and AC always refer to one data date.
- A3 (revised, confirmed). The CBS is a budget bill of quantities, so AC no longer comes from CBS amounts. AC of a Work_Package is the `actual_cost_usd` of its latest Weekly_Snapshot at or before the Status_Date, and project-level AC is the sum over Work_Packages. Cost_Items in the Unmatched band count in project-level PV (spread over the project duration) but in no package-level PV. Each Cost_Item belongs to exactly one Work_Package; the Top3_Candidates are shown for review and never split an amount across packages.
- A4 (confirmed). A CBS item manually reassigned by the user counts as matched to the chosen package.
- A5 (confirmed). The state rule uses min(CPI, SPI); if only one of the two is defined, that value is used. If neither is defined, the state is "Undetermined".
- A6 (confirmed). The site report week is the 7-day period ending on the status date.
- A7 (confirmed). An approved Change_Order adds its `amount_usd` (positive for an additive order, negative for a deductive order) to the budget of its Work_Package. From the Change_Order `date` onward, its full `amount_usd` counts in PV as one step on that date; the amount is not spread over the planned dates and is not multiplied by any PV_Distribution fraction. PV at a date d therefore equals the calendarized budget PV at d plus the sum of the approved Change_Order amounts dated on or before d, so PV on or after the latest planned finish equals BAC_current. Pending Change_Orders affect no metric.
- A8 (changed, confirmed). An approved Change_Order affects BAC and PV only from its `date` onward, so the S_Curve shows a step on that date. BAC_current at a date d equals BAC_original plus the `amount_usd` of the approved Change_Orders with `date` on or before d. At the Status_Date, BAC_current counts the approved Change_Orders dated on or before the Status_Date. An approved Change_Order dated after the Status_Date is excluded from BAC, PV and EV at the Status_Date. A pending Change_Order never affects BAC, PV or EV.
- A9 (confirmed). The accuracy target is a Top3_Accuracy of 85 percent. The target is never lowered; when the measured value is below the target, the Platform and the README show the measured figures, and an accuracy report with expected failures shown honestly is accepted.
- A10 (confirmed, known limitation). The Matcher assigns each Cost_Item to exactly one Work_Package and shows the Top3_Candidates with their scores. In real projects one resource line (for example a motor grader) can serve several schedule activities (many-to-many); that case is a known limitation and is out of scope for this version, so no Cost_Item total is split across Work_Packages. Realistic semantic scores are often 0.4 to 0.65, and the Platform shows them honestly with score, Confidence_Band and manual reassignment.

**Constraints from the steering files.** The Streamlit Community Cloud memory limit (about 1 GB RAM) drives Requirement 19. The demo portfolio ships with precomputed embeddings, matches and LLM outputs.

## Glossary

- **Platform**: The Frankenstein Fiscal Streamlit multipage web application.
- **Data_Store**: The private in-memory SQLite database of one Session, used by all modules within that Session. No Data_Store is shared between Sessions.
- **Session**: One Streamlit user session, identified by a session id.
- **Session_Registry**: The component in `src/db.py` that maps each session id to its Data_Store and enforces MAX_SESSIONS and SESSION_TTL_SECONDS.
- **MAX_SESSIONS**: The maximum number of Data_Stores held at one time (default 20), set in the Threshold_Config.
- **SESSION_TTL_SECONDS**: The idle time after which a Data_Store is evicted (default 1800), set in the Threshold_Config.
- **WBS**: Work Breakdown Structure; the list of work packages of a project.
- **Work_Package**: One WBS row with code, name, optional scope_description, original budget, planned start, planned finish and physical percent complete. Its current budget at a date is its original budget plus the approved Change_Orders of its code with `date` on or before that date.
- **Scope_Description**: The optional short text in the `scope_description` column of a Work_Package that describes its scope. When present, it is embedded together with the Work_Package name; when absent or empty, only the Work_Package name is embedded.
- **CBS**: Cost Breakdown Structure; the hierarchical unit-price bill of quantities of a project (chapter `1.`, sub-chapter `1.1`, line item `1.1.1`).
- **Chapter_Row**: A CBS row whose code has one level (`1.`) or two levels (`1.1`); it carries only a description and a total, and is excluded from matching and from PV spreading.
- **Cost_Item**: One CBS line item (code with three levels, such as `2.1.3`) with description, unit, quantity, unit price, total and project id. A Cost_Item is either a resource line (equipment hours, crew days, materials in m3, transport in ton-km) or a specialist activity line (welding, NDT, hydrostatic test). Its `amount` equals its total.
- **WBS_File**: A CSV or Excel file that contains Work_Packages in the fixed WBS schema. The `scope_description` column is optional, so WBS_Files written before that column existed remain valid.
- **CBS_File**: A CSV or Excel file that contains Chapter_Rows and Cost_Items in the fixed CBS schema.
- **Construction_Stage**: One of Engineering, Procurement, Civil, Installation, Welding_NDT or Hydro_Test; the stage of a Work_Package in the construction precedence order. The Dataset_Generator records it per Work_Package in the ground-truth companion file.
- **Change_Order**: A signed or proposed modification of the budget of one Work_Package, with `co_id`, `description`, `amount_usd`, `status` (approved or pending) and `date`. A Change_Order is additive when `amount_usd` is positive and deductive when `amount_usd` is negative.
- **Change_Order_File**: A CSV or Excel file `change_orders.csv` with the columns `project_id`, `wbs_code`, `co_id`, `description`, `amount_usd`, `status`, `date`.
- **BAC_original**: The sum of the original Work_Package budgets of a project.
- **BAC_current**: The budget at completion at a given date d: BAC_original plus the sum of the `amount_usd` (positive or negative) of the approved Change_Orders of the project with `date` on or before d. Without a date, BAC_current means BAC_current at the Status_Date. Pending Change_Orders and approved Change_Orders dated after d are excluded.
- **CBS_Total**: The sum of the `total` of the Cost_Items of a project (Chapter_Rows excluded), in USD.
- **WBS_Total**: The sum of the original `budget` of the Work_Packages of a project (BAC_original), in USD.
- **Approved_Total**: The sum of the `amount_usd` of the approved Change_Orders of a project with `date` on or before the Status_Date.
- **Pending_Total**: The sum of the `amount_usd` of the pending Change_Orders of a project, whatever their `date`.
- **Weekly_Snapshot**: One weekly site-report record of a Work_Package with `project_id`, `wbs_code`, `snapshot_date`, `actual_percent` and `actual_cost_usd` (cumulative).
- **Snapshot_File**: A CSV or Excel file with the Weekly_Snapshot columns.
- **ISO_Date**: A calendar date written as text in ISO 8601 form `YYYY-MM-DD` (four-digit year, two-digit month, two-digit day, separated by hyphens), such as `2026-11-30`. The date columns are `planned_start` and `planned_finish` (WBS_File), `date` (Change_Order_File) and `snapshot_date` (Snapshot_File).
- **Native_Date_Cell**: An Excel (.xlsx) cell that holds a real date value (not text). The File_Parser stores it as an ISO_Date.
- **PV_Distribution**: The shape used to spread a budget amount over a date interval: `linear` (default), `front_loaded`, `back_loaded` or `s_curve`.
- **S_Curve**: The time series of cumulative PV, EV and AC of a project, in USD.
- **Abbreviation_Normalizer**: The single function in `src/` that expands domain abbreviations (for example "Sold." to "soldadura") using the configurable abbreviation list in the Threshold_Config.
- **Schema_Validator**: The component that checks uploaded files against the fixed schemas.
- **File_Parser**: The component that reads a WBS_File or CBS_File into records.
- **File_Printer**: The component that writes records back into a file in the fixed schema.
- **Demo_Portfolio**: The bundled synthetic portfolio of 10 projects.
- **Dataset_Generator**: The script `scripts/generate_synthetic.py` that creates the Demo_Portfolio data files. The Dataset_Generator does not create photos.
- **Currency**: United States dollars (USD), the single currency of every monetary amount in the Platform.
- **Demo_Photo**: A free-license stock image or AI-generated image that the project owner adds manually to `data/photos/`.
- **Photo_Metadata_File**: The file `data/photos/metadata.json` that records, for each Demo_Photo, its source, license, AI-generated flag, linked project, linked Work_Package, visible progress (the human expert ground-truth estimate), reported progress (the synthetic contractor report) and a description.
- **Embedding_Model**: The small multilingual sentence-transformers model (`paraphrase-multilingual-MiniLM-L12-v2`) that runs on CPU only.
- **Embedding_Cache**: The precomputed Demo_Portfolio embeddings, top-1 matches and top-3 candidates stored in `data/synthetic/cache/`.
- **Memory_Limit**: The approximately 1 GB RAM available to the Platform on Streamlit Community Cloud.
- **Matcher**: The component that assigns each Cost_Item to a Work_Package using Embedding_Model sentence embeddings and cosine similarity, or reads the Embedding_Cache for Demo_Portfolio projects.
- **Match_Score**: The cosine similarity, from 0 to 1, between a Cost_Item and its top-1 Work_Package.
- **Top3_Candidates**: The three Work_Packages of the same project with the highest cosine similarity to a Cost_Item, each with its score, in descending order of score.
- **Ground_Truth**: The intended Work_Package of each Demo_Portfolio Cost_Item, written by the Dataset_Generator.
- **Accuracy_Target**: The Top3_Accuracy target of 85 percent, held in the Threshold_Config and never lowered.
- **Top1_Accuracy**: The share of Demo_Portfolio Cost_Items whose top-1 Work_Package equals the Ground_Truth Work_Package.
- **Top3_Accuracy**: The share of Demo_Portfolio Cost_Items whose Ground_Truth Work_Package is among the Top3_Candidates.
- **Name_Only_Top1_Accuracy**: The Top1_Accuracy measured with a Work_Package text made of the normalized Work_Package name only, ignoring the Scope_Description.
- **Name_Only_Top3_Accuracy**: The Top3_Accuracy measured with a Work_Package text made of the normalized Work_Package name only, ignoring the Scope_Description.
- **Confidence_Band**: One of High (score ≥ 0.80), Review (0.60 ≤ score < 0.80), or Unmatched (score < 0.60).
- **EVM_Engine**: The set of pure Python functions in `src/evm.py` that compute metrics and states.
- **BAC**: Budget at completion; BAC_current unless stated otherwise.
- **PV**: Planned value (BCWS) at a date, the Status_Date by default; the cumulative sum of the daily calendarized budget plus the effective approved Change_Order contributions (Requirement 7).
- **EV**: Earned value; the sum over packages of current budget at the date × physical percent complete.
- **AC**: Actual cost; the sum over Work_Packages of the `actual_cost_usd` of the latest Weekly_Snapshot at or before the Status_Date.
- **CV, SV, CPI, SPI, EAC, ETC, VAC, TCPI**: EVM metrics defined as in `.kiro/steering/domain-oilgas-evm.md`.
- **Undefined_Metric**: A metric whose denominator is zero; displayed as "n/d".
- **Project_State**: One of Alive, Zombie, Flatline, or Undetermined.
- **Threshold_Config**: The single configuration (`src/config.py`) that holds state thresholds, band limits, discrepancy margin, model names, the PV_Distribution, the Accuracy_Target and the abbreviation list of the Abbreviation_Normalizer.
- **Status_Date**: The single data date of a project at which PV, EV and AC are evaluated. The Demo_Portfolio Status_Date starts at 2026-11-30; a saved Progress_Report moves it to the report date (Requirement 21.15).
- **Dashboard**: The portfolio view on `pages/0_Dashboard.py` (Requirement 47) with the KPI bar, the Portfolio_Board, the Table_View and the variance alert summary.
- **Portfolio_Board**: The three-column board on the Dashboard (Alive, Zombie, Flatline) with one Project_Card per project.
- **Project_Card**: The card of one project on the Portfolio_Board: name, Project_Type_Label, progress bar (EV / BAC_current), CPI, SPI, EAC and a "View details" button.
- **Table_View**: The sortable table of all projects shown below the Portfolio_Board.
- **Project_Type_Label**: The human-readable English name of a project type identifier (`pipeline` is "Pipeline", `flowline` is "Flowline", `compressor_plant` is "Compressor plant", `separation_battery` is "Separation battery", `well_pad` is "Well pad").
- **Sample_Files**: The downloadable synthetic sample WBS_File and CBS_File offered on the upload page.
- **Severity_Order**: The ordering Flatline, then Zombie, then Alive, then Undetermined; within a state, lower min(CPI, SPI) first.
- **Project_Detail_View**: The per-project view with metrics, package table and diagnosis.
- **LLM_Client**: The provider-agnostic wrapper in `src/llm.py` that exposes `generate_text` and `analyze_image`.
- **LLM_Provider**: The model service behind the LLM_Client, selected by the `LLM_PROVIDER` setting: `bedrock` or `gemini`. The default is `gemini` until the AWS account has Bedrock activated.
- **Bedrock_Provider**: The Amazon Bedrock implementation of the LLM_Provider (Converse API, model `amazon.nova-lite-v1:0`, region from `AWS_REGION`, default `us-east-2`); the model identifiers are set in the Threshold_Config.
- **Gemini_Provider**: The Google Gemini implementation of the LLM_Provider (`google-genai` SDK, a multimodal Flash model set in the Threshold_Config) for text and image input.
- **LLM_Credentials**: The credentials of the selected LLM_Provider. For `bedrock`: the AWS access key id, secret access key and region of an IAM user whose policy allows only `bedrock:InvokeModel`. For `gemini`: the `GEMINI_API_KEY`. LLM_Credentials come only from environment variables or Streamlit secrets.
- **Diagnosis_Generator**: The component that produces the one-paragraph project diagnosis.
- **Diagnosis_Validator**: The component that checks that every monetary amount, percentage and EVM index (CPI, SPI, TCPI) in a generated text appears in its input context, and that accepts any number that appears in the WBS codes, package names or cost descriptions passed in that context. The Diagnosis_Validator does not check other numbers, such as WBS codes, kilometers or pipe sizes.
- **Output_Cache**: Precomputed LLM outputs (diagnoses, photo checks, site reports) in `data/synthetic/cache/`, stored next to the Embedding_Cache.
- **Demo_Mode**: The state in which Demo_Portfolio projects use Output_Cache instead of live LLM calls.
- **Vision_Analyzer**: The component that sends a photo to the LLM_Client and returns a visible-progress estimate.
- **Visible_Progress**: The percent complete estimated from a photo.
- **Discrepancy**: The condition in which Visible_Progress is more than 15 percentage points below the reported percent complete.
- **Progress_Report**: One saved field report with date, project, Work_Package, percent complete, comment and optional photo.
- **Report_History**: The full, append-only list of Progress_Reports.
- **Site_Report**: The structured weekly report per project written by the LLM.
- **Report_Exporter**: The component that renders a Site_Report as Markdown and HTML files.
- **Fiscal_Fantasma**: The ghost guide that explains each page in one short line (a Ghost_Tip). It is also the name of the visual design of the Platform.
- **Ghost_Tip**: The one-line, Halloween-flavored explanation of a page, shown at the top of the page. It contains no numbers.
- **Session_Profile**: The display name and role a visitor picks for the current Session. It lives only in the Session state; there is no password, no account and no stored personal data.
- **Role**: One of Project Manager, Field Inspector or Cost Controller (Spanish: Gerente de proyecto, Fiscal de campo, Controlador de costos).
- **Guest**: The default Session_Profile (display name "Guest", no role) that a visitor gets with one click by skipping the profile step. In exports and reports Guest is shown as "Frankenstein Fiscal" (Requirement 43.2).
- **Palette**: The set of color constants of the Fiscal_Fantasma design defined once in `app/theme.py` and used by the CSS, the state colors and every Plotly chart.
- **i18n_Dictionary**: The dictionary of UI strings in English (en) and Spanish (es).
- **Session_Rate_Limit**: The maximum number of live LLM calls per user session, set in Threshold_Config.
- **Tier_3**: The last group of improvements before the submission, in four blocks: Block 1 Readability, Block 4 Showcase, Block 2 Export with traceability and Block 3 Chat (optional).
- **Wide_Table**: A read-only table drawn by `chrome.wide_table` with wrapped text inside a horizontally scrollable container.
- **Untranslated_String**: An English sentence, label or snake_case identifier in a Spanish page or report (or a Spanish sentence in an English page), other than an allow-listed term.
- **Stitches_Page**: The page "The Stitches" (Spanish "Las Costuras") that draws the parts of the Platform and the data that flows between them.
- **Tech_Badge**: The small label under the title of a page that names the technologies behind that page.
- **Guided_Tour**: The optional four-step walk (Dashboard, Alerts, Match, Report) started by the "Watch demo" button of the Welcome page.
- **Traceability_Block**: The set of fields added to every exported report: app name and version, project or portfolio, data cut-off date, generation date and time (America/La_Paz), "Generated by", AI provider and model, and the "Synthetic data" label.
- **Portfolio_Summary**: The structured summary of the loaded portfolio (ids, names, states, indices, amounts, alert levels, gaps and the cut-off date) that is the only data sent to the LLM_Client by the chat.
- **Baseline_Comparison**: The label "Baseline (comparison)" (Spanish "Línea base (comparación)") of the name-only accuracy pair. It replaces any pass or fail wording for that pair in the README, the Matcher accuracy block and the Semantic Match page.
- **Alert_Level**: The variance alert of a project: Critical, Watch, Verify progress, On track or Undetermined (Requirement 50).
- **Chat_Assistant**: The optional free-text question box "Ask the Fiscal Ghost" in the mascot panel.
- **Deviation_Board**: The page "Deviation Board" (Spanish "Tablero de Desviaciones") that lists every detected deviation as a Ticket in the columns Detected, In analysis and Ready for review, plus a Resolved section (Requirements 55 to 61).
- **Ticket**: One detected deviation with a stable id "FF-<n>". It is either a package Ticket (a Work_Package whose alert is Watch, Critical or "actual ahead of plan") or a match Ticket (one per project that has Unmatched or Review Cost_Items, with the counts per band and the total USD).
- **Ticket_Status**: One of Detected, In analysis, Ready for review, Approved, Rejected.
- **Assignee**: Who works the Ticket: the agent "Fiscal Fantasma" (default) or "Human".
- **Proposed_Action**: The single action the agent proposes for a Ticket, from a fixed list: recovery plan (corrective action), change request (re-baseline), change request (additional budget), verify reported progress (field inspection), confirm or fix the CBS-WBS match, monitor (no action).
- **Ticket_Evidence**: The computed facts shown on a Ticket: package EVM metrics, change-order totals, photo-check result (reported versus AI-estimated progress) if any, and match confidence.
- **Decision_Record**: The stored human decision on a Ticket: Approved or Rejected, decider name, timestamp in America/La_Paz, an optional comment and the text source.
- **Board_Explanation_Cache**: The file `data/synthetic/cache/board_explanations.json` with the precomputed agent explanations of the demo Tickets, shown as "AI (cached)".

## Requirements

## Tier 1: Priority (modules 1, 2, 3 and supporting needs)

### Requirement 1: Upload WBS and CBS files [Tier 1]

**User Story:** As a project control engineer, I want to upload a WBS schedule and a CBS cost file with a fixed schema, so that my project is loaded into the Platform without manual data entry.

#### Acceptance Criteria

1. THE Platform SHALL accept WBS_Files and CBS_Files in CSV and Excel (.xlsx) formats.
2. THE Schema_Validator SHALL require these WBS columns: `project_id`, `wbs_code`, `wbs_name`, `budget`, `planned_start`, `planned_finish`, `percent_complete`, and SHALL accept an optional `scope_description` column.
3. THE Schema_Validator SHALL require these CBS columns: `project_id`, `code`, `description`, `unit`, `quantity`, `unit_price`, `total`, and SHALL accept an optional `amount` column.
4. WHEN a file is uploaded, THE Schema_Validator SHALL validate column names, data types, and value ranges before any record is stored.
5. THE Schema_Validator SHALL accept `percent_complete` values from 0 to 100 and `budget`, `quantity`, `unit_price`, `total` and `amount` values greater than or equal to 0, and SHALL interpret `budget`, `unit_price`, `total` and `amount` as USD.
6. IF a WBS row has a `planned_finish` earlier than its `planned_start`, THEN THE Schema_Validator SHALL reject the file and list the row number and the reason.
7. IF a required column is missing, a value has the wrong type, or a value is out of range, THEN THE Schema_Validator SHALL reject the file and list each error with its row number, column name and expected format.
8. IF a CBS_File contains a `project_id` that does not exist in the stored or uploaded WBS data, THEN THE Schema_Validator SHALL report the unknown `project_id` values and reject the file.
9. WHEN a file passes validation, THE File_Parser SHALL store its records in the Data_Store.
10. THE File_Printer SHALL write stored WBS and CBS records into CSV files that follow the fixed schema.
11. FOR ALL valid sets of WBS or CBS records, including Chapter_Rows, empty and non-empty `scope_description` values, `unit`, `quantity` and `unit_price` values, parsing, then printing, then parsing SHALL produce records equivalent to the original (round-trip property).
12. IF an uploaded file is not CSV or .xlsx, THEN THE Platform SHALL display a message that names the accepted formats and tells the user to export the file again.
13. THE Platform SHALL display on the upload page the text "All amounts in USD" next to the file schema description.
14. THE Schema_Validator SHALL require that each CBS `code` has the form `N.` (chapter), `N.N` (sub-chapter) or `N.N.N` (line item), that each code is unique within its project, and that the parent code of every sub-chapter and line item exists in the same project.
15. THE Schema_Validator SHALL require that each Chapter_Row has empty `unit`, `quantity` and `unit_price`, and that each Cost_Item has a non-empty `unit`, a `quantity` greater than 0 and a `unit_price`.
16. IF the `total` of a Cost_Item differs from `quantity` multiplied by `unit_price` by more than 0.01 USD, THEN THE Schema_Validator SHALL reject the file and list the row number, the stated total and the expected total.
17. IF the `total` of a Chapter_Row differs by more than 0.01 USD from the sum of the totals of its direct children, THEN THE Schema_Validator SHALL reject the file and list the row number, the stated total and the expected total.
18. IF an `amount` value is present and differs from `total` by more than 0.01 USD, THEN THE Schema_Validator SHALL reject the file and list the row number; otherwise THE File_Parser SHALL store `amount` equal to `total`.
19. THE File_Printer SHALL write the CBS columns in the order `project_id`, `code`, `description`, `unit`, `quantity`, `unit_price`, `total`, and SHALL write each Chapter_Row before its children.
20. IF a WBS_File has no `scope_description` column, or a row has an empty `scope_description`, THEN THE Schema_Validator SHALL accept the file and THE File_Parser SHALL store an empty Scope_Description for that Work_Package.
21. THE File_Printer SHALL write the WBS columns in the order `project_id`, `wbs_code`, `wbs_name`, `scope_description`, `budget`, `planned_start`, `planned_finish`, `percent_complete`, leaving `scope_description` empty for a Work_Package without a Scope_Description.
22. IF the CBS_Total of a project differs from the WBS_Total of that project by more than 0.01 USD after an upload, THEN THE Platform SHALL display a warning that shows the CBS_Total, the WBS_Total and the difference (CBS_Total minus WBS_Total) in USD, and THE Platform SHALL store the uploaded records without blocking the upload.
23. WHEN the CBS_Total and the WBS_Total of a project differ by 0.01 USD or less, THE Platform SHALL display no budget-total warning for that project.
24. THE Schema_Validator SHALL require every date value of an uploaded file (`planned_start` and `planned_finish` of a WBS_File, `date` of a Change_Order_File, `snapshot_date` of a Snapshot_File, and any other date column) to be an ISO_Date, and THE File_Printer SHALL write every date as an ISO_Date.
25. IF a date value in a CSV file or a text cell of an .xlsx file is not an ISO_Date (for example "3/11/25", "03-11-2025" or "11 Mar 2025"), THEN THE Schema_Validator SHALL reject the file and list an error that names the row number and the column name and states the expected format `YYYY-MM-DD`.
26. THE Schema_Validator SHALL not infer the day and month order of a non-ISO date from the locale, the operating system or the other values of the file, and SHALL reject every ambiguous or non-ISO text date under criterion 25.
27. WHEN an .xlsx file holds a Native_Date_Cell in a date column, THE Schema_Validator SHALL accept the value as a real date and THE File_Parser SHALL store it as an ISO_Date.
28. IF a text date has the ISO form but is not a real calendar date (for example `2026-02-30`), THEN THE Schema_Validator SHALL reject the file and list the row number, the column name and the expected format `YYYY-MM-DD`.
29. THE Schema_Validator SHALL require that no two Cost_Items of the same project in a CBS_File have the same `code`, and IF a `code` is repeated within a project, THEN THE Schema_Validator SHALL reject the file and list each duplicated `code` with the project id and the row numbers where it appears (this makes the uniqueness rule of criterion 14 explicit for Cost_Items).
30. THE Schema_Validator SHALL require that no two Work_Packages of the same project in a WBS_File have the same `wbs_code`, and IF a `wbs_code` is repeated within a project, THEN THE Schema_Validator SHALL reject the file and list each duplicated `wbs_code` with the project id and the row numbers where it appears.
31. THE Schema_Validator SHALL accept the same `code` or `wbs_code` in two different projects.
32. THE upload page SHALL offer a download of a sample WBS_File and a sample CBS_File (CSV), made of synthetic data only, so that a visitor can test an upload without preparing files.
33. THE Sample_Files SHALL pass the Schema_Validator (including the BOQ hierarchy, the date and the duplicate-code rules), SHALL belong to one project whose `project_id` is not a Demo_Portfolio project id, and SHALL have equal CBS_Total and WBS_Total so that uploading both files raises no budget-total warning.
34. THE Sample_Files SHALL be written by the File_Printer, so that they follow the fixed schema and column order of criteria 19 and 21.

### Requirement 2: Load the demo portfolio in one click [Tier 1]

**User Story:** As a judge, I want to load the bundled demo portfolio with one click, so that I can explore the Platform without preparing files.

#### Acceptance Criteria

1. THE Platform SHALL display a single "Load demo portfolio" action on the upload page.
2. WHEN the user activates the "Load demo portfolio" action, THE Platform SHALL copy the 10 Demo_Portfolio projects, with their WBS, CBS, Change_Orders and Weekly_Snapshots, from `data/synthetic/` into the Data_Store of the current Session.
3. WHEN the Demo_Portfolio is loaded, THE Platform SHALL load the Demo_Portfolio matches from the Embedding_Cache without loading the Embedding_Model.
4. WHEN the Demo_Portfolio is loaded, THE Platform SHALL activate Demo_Mode for Demo_Portfolio projects.
5. IF the Demo_Portfolio is already loaded in the current Session, THEN THE Platform SHALL replace the Demo_Portfolio records in the Data_Store of that Session with the bundled originals and keep the records of non-demo projects in that Data_Store.
6. IF the files in `data/synthetic/` are missing, THEN THE Platform SHALL display a message that tells the user to run `python scripts/generate_synthetic.py`.
7. WHEN the Demo_Portfolio is loaded, THE Platform SHALL set the Status_Date to the value stored with the dataset (2026-11-30).
8. IF the Demo_Photo or its Photo_Metadata_File entry is missing, THEN THE Platform SHALL load the rest of the Demo_Portfolio and display a message that tells the user to add the photo to `data/photos/` and list it in the Photo_Metadata_File.
9. IF the Data_Store of the current Session contains no projects, THEN THE Dashboard SHALL display a prominent "Load demo portfolio" button; WHEN the user activates it, THE Platform SHALL load the Demo_Portfolio as in criteria 2 to 4 and 7 and THE Dashboard SHALL show the loaded projects on the same page without a visit to the upload page.
10. IF the Data_Store of the current Session contains at least one project, THEN THE Dashboard SHALL NOT display that prominent button (the upload page keeps its "Load demo portfolio" action, criterion 1).

### Requirement 3: Generate the synthetic demo dataset [Tier 1]

**User Story:** As the project owner, I want a script that generates the synthetic demo dataset, so that the repository contains only synthetic data and the demo is reproducible.

#### Acceptance Criteria

1. WHEN the Dataset_Generator runs, THE Dataset_Generator SHALL create WBS_Files, CBS_Files, a Change_Order_File (`change_orders.csv`) and a Snapshot_File for 10 projects in `data/synthetic/`.
2. THE Dataset_Generator SHALL create projects of these types: pipelines, flowlines, compressor plants, and separation batteries, with at least one project of each type.
3. THE Dataset_Generator SHALL write Cost_Item descriptions in Spanish that include field abbreviations such as "Sold.", "Mov.", "Inst.", "Tub.", "END" and "Ing.".
4. THE Dataset_Generator SHALL produce a portfolio in which, at the Status_Date of 2026-11-30, at least 2 projects are classified Flatline, at least 3 projects are classified Zombie, and at least 1 project is classified Alive, using the Threshold_Config values.
5. THE Dataset_Generator SHALL produce a fixed output for a given random seed.
6. THE Dataset_Generator SHALL include in each CBS_File a ground-truth column or companion file that maps each Cost_Item to its intended Work_Package (the Ground_Truth), and that maps each Work_Package to its Construction_Stage, for use in matching and precedence tests.
7. WHEN the Dataset_Generator runs, THE Dataset_Generator SHALL read the Photo_Metadata_File and set the `percent_complete` of each photo-linked Work_Package to the `reported_progress` of its Photo_Metadata_File entry, unchanged, using the project ids P01 to P10 so that P01, P03, P05 and P07 match the Photo_Metadata_File entries.
8. THE Photo_Metadata_File SHALL record for each Demo_Photo the file name, the source, the license, an AI-generated flag, the linked project id, the linked `wbs_code`, the `visible_progress` from 0 to 100 as the human expert ground-truth estimate, the `reported_progress` from 0 to 100 as the synthetic contractor report, and a description.
9. THE repository SHALL contain at least one Demo_Photo in `data/photos/`, added manually as a free-license stock image or an AI-generated image, and labeled in the Photo_Metadata_File.
10. IF the Photo_Metadata_File is missing or has no entry with a linked project and `wbs_code`, THEN THE Dataset_Generator SHALL stop with a message that names the missing metadata and tells the owner to add it.
11. THE Dataset_Generator SHALL write the Status_Date 2026-11-30 into the dataset.
12. THE Dataset_Generator SHALL write all `budget` and `amount` values in USD and SHALL record the Currency "USD" in the dataset.
13. THE Dataset_Generator SHALL contain only synthetic data and no real company, field or well names, amounts or identifiers.
14. THE Dataset_Generator SHALL write the Embedding_Cache for the Demo_Portfolio, as specified in Requirement 19.
15. THE Dataset_Generator SHALL write each project CBS as a hierarchy of Chapter_Rows and Cost_Items that satisfies Requirement 1 (criteria 14 to 18), using chapters such as preliminary activities, road and pad maintenance, civil works, pipeline laying or mechanical installations, testing and commissioning, and demobilization.
16. THE Dataset_Generator SHALL include in each project CBS both resource lines (heavy equipment in hours, crews in days, materials in m3, transport in ton-km or m3-km) and specialist activity lines, and SHALL include welding, NDT and hydrostatic test lines in pipeline and flowline projects.
17. THE Dataset_Generator SHALL write each Work_Package with a non-empty `scope_description` and SHALL set, for each project, the sum of Cost_Item totals equal to BAC_original within 0.01 USD.
18. THE Dataset_Generator SHALL set the planned dates of Work_Packages following the construction precedence Engineering, Procurement, Civil, Installation, Welding_NDT, Hydro_Test, where the planned start of a stage is not earlier than the planned start of the preceding stage, the planned finish of a stage is not earlier than the planned finish of the preceding stage, and successive stages may overlap, independently of the order of the WBS codes. A project without a stage SHALL apply the precedence to the stages it has.
19. THE Dataset_Generator SHALL set the `percent_complete` of every Work_Package that is not photo-linked so that, at the Status_Date, percent complete of Engineering is greater than or equal to Procurement, Procurement to Civil, Civil to Installation, Installation to Welding_NDT, and Welding_NDT to Hydro_Test, counting the photo-linked value of the same project as a fixed input, and so that Hydro_Test does not exceed Installation within the same project.
20. IF the fixed photo-linked `reported_progress` makes the precedence of criterion 19 impossible for its project, THEN THE Dataset_Generator SHALL stop with a message that names the project, the Work_Package and the violated rule.
21. THE Dataset_Generator SHALL write for each Work_Package Weekly_Snapshots spaced 7 days apart, from the week of the planned start of the Work_Package (revised 2026-12-01, Requirement 48: no longer 12 to 20), with the last snapshot dated on the Status_Date, with `actual_percent` and `actual_cost_usd` that do not decrease over time, with the `actual_percent` of the last snapshot equal to the Work_Package `percent_complete` (including photo-linked packages) and with the sum of the last `actual_cost_usd` values of a project equal to its AC.
22. THE Dataset_Generator SHALL write at least one project with approved Change_Orders and at least one project with pending Change_Orders, each Change_Order referring to an existing `wbs_code` of its project, with at least one approved deductive Change_Order (negative `amount_usd`) and at least one approved Change_Order dated after the Status_Date.
23. THE Dataset_Generator SHALL produce a Demo_Portfolio that still satisfies criterion 4 (at least 1 Alive, at least 3 Zombie, at least 2 Flatline, with P03 as Flatline) after applying BAC_current, because approved Change_Orders alter BAC and therefore EAC, the EAC to BAC ratio and the state.
24. THE Dataset_Generator SHALL keep each Work_Package name and each Cost_Item description realistic and SHALL not rename a Work_Package to raise its Match_Score.
25. THE Dataset_Generator SHALL leave the values of the Photo_Metadata_File unchanged.

### Requirement 4: Match Cost_Items to Work_Packages automatically [Tier 1]

**User Story:** As a project control engineer, I want each cost item matched to its WBS package right after upload, so that actual cost is assigned to the correct package without manual work.

#### Acceptance Criteria

1. WHEN a project upload or demo load completes, THE Matcher SHALL match every Cost_Item of that project to a Work_Package of the same project without user action.
2. THE Matcher SHALL compute the Match_Score as the cosine similarity between multilingual sentence embeddings of the normalized Cost_Item description and the normalized text formed by the Work_Package name followed by its Scope_Description, or by the Work_Package name alone when the Scope_Description is empty, where normalization is the Abbreviation_Normalizer of Requirement 27.
3. THE Matcher SHALL return the top-1 Work_Package, its Match_Score and the Top3_Candidates with their scores for every Cost_Item.
4. THE Matcher SHALL store the top-1 Work_Package code, Match_Score, Confidence_Band and the Top3_Candidates with their scores for each Cost_Item in the Data_Store.
5. THE Matcher SHALL produce one match record for every Cost_Item, so that the number of match records equals the number of Cost_Items; Chapter_Rows have no match record.
6. WHILE matching runs, THE Platform SHALL display a progress indicator on the upload page.
7. WHEN matching completes, THE Platform SHALL display the count of Cost_Items in each Confidence_Band.
8. IF the embedding model cannot be loaded, THEN THE Platform SHALL keep the uploaded data, mark the matching as pending, and display a message that tells the user to retry matching from the Match page.
9. IF a project has no Work_Packages, THEN THE Matcher SHALL mark all its Cost_Items as Unmatched and THE Platform SHALL display a message that tells the user to upload a WBS_File for that project.
10. THE Matcher SHALL target a Top3_Accuracy of at least 85 percent (the Accuracy_Target) over all Demo_Portfolio Cost_Items against the Ground_Truth.
11. WHILE a project belongs to the Demo_Portfolio, THE Matcher SHALL read its matches from the Embedding_Cache, as specified in Requirement 19.
12. THE Platform SHALL compute the Top1_Accuracy and the Top3_Accuracy of the Demo_Portfolio from the Ground_Truth and SHALL display both values on the Match page while Demo_Mode is active, whether or not they reach 85 percent.
13. THE project README SHALL state the measured Top1_Accuracy and the measured Top3_Accuracy of the Demo_Portfolio as computed by the cache generation script, together with the Accuracy_Target of 85 percent for the Top3_Accuracy.
14. WHEN a Cost_Item falls in the Review or Unmatched band, THE Platform SHALL list that Cost_Item for manual reassignment on the Match page and SHALL show its Top3_Candidates with their scores.
15. THE Matcher SHALL use the Work_Package names and Scope_Descriptions as stored and SHALL not rename or edit a Work_Package to raise a Match_Score.
16. IF the measured Top3_Accuracy is below the Accuracy_Target, THEN THE cache generation script SHALL print the shortfall with the measured Top1_Accuracy and Top3_Accuracy, THE project README SHALL instruct the owner to improve the synthetic Scope_Descriptions and the abbreviation list in the Threshold_Config and to regenerate the Embedding_Cache, and THE Threshold_Config SHALL keep the Accuracy_Target at 85 percent.
17. THE Platform SHALL display the measured Top1_Accuracy and Top3_Accuracy on the Match page and THE project README SHALL state them, whether or not the Top3_Accuracy reaches the Accuracy_Target, and THE Platform SHALL show the Accuracy_Target next to the measured Top3_Accuracy. THE name-only pair SHALL be labelled "Baseline (comparison)" and SHALL NOT carry the words "NOT met" in the README, the Matcher accuracy block or the Semantic Match page (decision of 2026-12-01). THE tests and the cache script keep computing and printing whether the name-only values reach the target, so the shortfall stays visible in the log.
18. THE Matcher SHALL assign each Cost_Item to exactly one Work_Package, and THE Platform SHALL show the Top3_Candidates as review information without splitting the Cost_Item total across packages (many-to-many assignment is a known limitation and out of scope, assumption A10).
19. THE Platform SHALL measure the Name_Only_Top1_Accuracy and the Name_Only_Top3_Accuracy of the Demo_Portfolio, using the normalized Work_Package name only and ignoring the Scope_Description, and SHALL display them on the Match page, in the project README and in `accuracy.json`, next to the Top1_Accuracy and the Top3_Accuracy (name plus Scope_Description), each pair with a label that states its text composition.
20. THE Platform SHALL keep the Accuracy_Target of 85 percent for the Top3_Accuracy and SHALL show it next to the Top3_Accuracy and the Name_Only_Top3_Accuracy, whether or not either value reaches it. For the name-only pair, the user-facing text SHALL read "Baseline (comparison)" (Spanish "Línea base (comparación)") instead of a pass or fail wording; the main pair keeps "meets" and "below" against the target.
21. THE Dataset_Generator and the Threshold_Config SHALL keep the Work_Package names, Scope_Descriptions, Cost_Item descriptions and abbreviation list unchanged to raise the Name_Only_Top1_Accuracy or the Name_Only_Top3_Accuracy.

### Requirement 5: Assign Confidence_Bands [Tier 1]

**User Story:** As a project control engineer, I want each match labeled with a confidence band, so that I know which matches to trust and which to review.

#### Acceptance Criteria

1. WHEN the Match_Score is greater than or equal to 0.80, THE Matcher SHALL assign the High band.
2. WHEN the Match_Score is greater than or equal to 0.60 and less than 0.80, THE Matcher SHALL assign the Review band.
3. WHEN the Match_Score is less than 0.60, THE Matcher SHALL assign the Unmatched band.
4. THE Matcher SHALL read the band limits from the Threshold_Config.
5. THE Platform SHALL display each Cost_Item with its code, description, unit, total, assigned Work_Package, Match_Score, Confidence_Band and Top3_Candidates on the Match page.
6. THE Platform SHALL allow the user to filter the Match page by Confidence_Band and by project.
7. THE Platform SHALL include Unmatched Cost_Items in project-level PV, spread over the project duration (Requirement 7), and display them in a visible list.
8. THE Platform SHALL show the Top3_Candidates with their scores for every Cost_Item in the Review or Unmatched band.

### Requirement 6: Reassign low-confidence matches [Tier 1]

**User Story:** As a project control engineer, I want to reassign low-confidence cost items to the right package, so that the EVM metrics use correct actual costs.

#### Acceptance Criteria

1. THE Platform SHALL allow the user to select a different Work_Package of the same project for any Cost_Item in the Review or Unmatched band.
2. WHEN the user confirms a reassignment, THE Platform SHALL store the new Work_Package and mark the match as manually assigned.
3. WHEN the user confirms a reassignment, THE Platform SHALL recompute the EVM metrics and Project_State of the affected project.
4. THE Platform SHALL keep a manually assigned match unchanged when matching is re-run for the project.
5. WHEN a Cost_Item is manually assigned, THE Platform SHALL display it as manually assigned and exclude it from the Unmatched list.
6. IF the user selects a Work_Package that belongs to a different project, THEN THE Platform SHALL reject the reassignment and display a message that tells the user to pick a package of the same project.
7. WHEN the user confirms a reassignment, THE Platform SHALL respread the PV of that Cost_Item over the planned dates of the chosen Work_Package.
8. THE Platform SHALL offer the Top3_Candidates of the Cost_Item first in the reassignment control and SHALL keep the Cost_Item assigned to exactly one Work_Package after the reassignment.

### Requirement 7: Compute EVM metrics [Tier 1]

**User Story:** As a project control engineer, I want EVM metrics per project and per package, so that I can measure cost and schedule performance.

#### Acceptance Criteria

1. THE EVM_Engine SHALL compute BAC (BAC_current at the Status_Date), PV, EV, AC, CV, SV, CPI, SPI, EAC, ETC, VAC and TCPI for each project, and SHALL also return BAC_original.
2. THE EVM_Engine SHALL compute the same metrics for each Work_Package, using the AC from the latest Weekly_Snapshot of that package at or before the Status_Date and the current budget of that package at the Status_Date.
3. THE EVM_Engine SHALL compute CV as EV minus AC, SV as EV minus PV, CPI as EV divided by AC, and SPI as EV divided by PV.
4. THE EVM_Engine SHALL compute EAC as BAC divided by CPI, ETC as EAC minus AC, VAC as BAC minus EAC, and TCPI as (BAC minus EV) divided by (BAC minus AC).
5. THE EVM_Engine SHALL compute EV as the sum over Work_Packages of current budget at the evaluation date multiplied by percent complete divided by 100.
6. THE EVM_Engine SHALL compute PV as the cumulative sum, up to and including the Status_Date, of the daily calendarized budget, where each Cost_Item total is spread over the planned dates (planned start to planned finish, both inclusive) of its matched Work_Package, and a Cost_Item in the Unmatched band is spread over the project duration (earliest planned start to latest planned finish of the project); Chapter_Rows contribute nothing (assumption A1).
7. THE EVM_Engine SHALL be implemented as pure, typed functions with no file, database or network access.
8. THE EVM_Engine SHALL have unit tests with hand-computed expected values for every metric.
9. FOR ALL valid inputs, THE EVM_Engine SHALL satisfy CV equal to EV minus AC, SV equal to EV minus PV, and VAC equal to BAC minus EAC (invariant properties).
10. FOR ALL valid inputs, THE EVM_Engine SHALL return project-level EV equal to the sum of package-level EV values (invariant property).
11. FOR ALL valid inputs with percent complete of 100 in every package, THE EVM_Engine SHALL return EV equal to BAC.
12. THE EVM_Engine SHALL spread a budget amount over an interval of N days using the PV_Distribution read from the Threshold_Config, where the cumulative fraction at the end of day k (k from 1 to N) is F(k/N), with F(t) = t for `linear` (default), F(t) = 1 − (1 − t)² for `front_loaded`, F(t) = t² for `back_loaded` and F(t) = 3t² − 2t³ for `s_curve`; the cumulative fraction is 0 before the interval and 1 after it.
13. THE EVM_Engine SHALL compute PV at each date d as the calendarized budget PV at d plus the sum of the `amount_usd` (positive or negative) of the approved Change_Orders with `date` on or before d, counting each Change_Order amount in full on its `date` and never spreading it over time, so that the S_Curve shows a step equal to the Change_Order amount on that date (assumptions A7 and A8).
14. THE EVM_Engine SHALL return PV as the sum of the package-level PV values (calendarized budget plus the effective Change_Order amounts of that package) and the PV of Unmatched Cost_Items.
15. FOR ALL valid inputs, each PV_Distribution and each pair of dates d1 earlier than d2, THE EVM_Engine SHALL return PV(d2) minus PV(d1) greater than or equal to the sum of the `amount_usd` of the deductive approved Change_Orders dated after d1 and on or before d2, so that PV does not decrease over time when no approved Change_Order is deductive and decreases only on the date of a deductive Change_Order otherwise (invariant property).
16. FOR ALL valid budget lines and intervals, the daily amounts spread by THE EVM_Engine SHALL sum to the line total within 0.01 USD, whatever the PV_Distribution (invariant property).
17. FOR ALL valid inputs whose Cost_Item totals sum to BAC_original, each PV_Distribution and each date on or after the latest planned finish of the project, THE EVM_Engine SHALL return a PV equal to the BAC_current at that date (invariant property).
18. IF an approved Change_Order has a `date` after the Status_Date, THEN THE EVM_Engine SHALL exclude it from BAC, PV and EV at the Status_Date, and IF a Change_Order is pending, THEN THE EVM_Engine SHALL exclude it from BAC, PV and EV at every date.

### Requirement 8: Handle undefined metrics [Tier 1]

**User Story:** As a project control engineer, I want undefined metrics shown as "n/d", so that division by zero never produces wrong numbers or crashes.

#### Acceptance Criteria

1. IF AC is zero, THEN THE EVM_Engine SHALL return CPI, EAC, ETC and VAC as Undefined_Metrics.
2. IF PV is zero, THEN THE EVM_Engine SHALL return SPI as an Undefined_Metric.
3. IF BAC equals AC, THEN THE EVM_Engine SHALL return TCPI as an Undefined_Metric.
4. IF CPI is zero, THEN THE EVM_Engine SHALL return EAC, ETC and VAC as Undefined_Metrics.
5. THE Platform SHALL display every Undefined_Metric as "n/d".
6. IF a metric is an Undefined_Metric, THEN THE Diagnosis_Generator SHALL omit that metric from its input context and THE Diagnosis_Validator SHALL not require it.
7. IF an input to the EVM_Engine is negative or percent complete is outside 0 to 100, THEN THE EVM_Engine SHALL raise a validation error that names the invalid field.
8. FOR ALL valid inputs including zero values, THE EVM_Engine SHALL return without raising an exception for division by zero.

### Requirement 9: Classify Project_State with configurable thresholds [Tier 1]

**User Story:** As a project manager, I want each project classified as Alive, Zombie or Flatline, so that I can see which projects need attention.

#### Acceptance Criteria

1. WHEN min(CPI, SPI) is greater than or equal to 0.95 and the EAC is less than or equal to 1.15 times BAC (BAC_current), THE EVM_Engine SHALL classify the project as Alive.
2. WHEN min(CPI, SPI) is greater than or equal to 0.85 and less than 0.95 and the EAC is less than or equal to 1.15 times BAC, THE EVM_Engine SHALL classify the project as Zombie.
3. WHEN min(CPI, SPI) is less than 0.85, THE EVM_Engine SHALL classify the project as Flatline.
4. WHEN EAC is greater than 1.15 times BAC, THE EVM_Engine SHALL classify the project as Flatline.
5. IF CPI or SPI is an Undefined_Metric but the other is defined, THEN THE EVM_Engine SHALL classify the project using the defined value (assumption A5).
6. IF both CPI and SPI are Undefined_Metrics, THEN THE EVM_Engine SHALL classify the project as Undetermined.
7. THE EVM_Engine SHALL read the values 0.95, 0.85 and 1.15 from the Threshold_Config.
8. WHEN a threshold value in the Threshold_Config changes, THE EVM_Engine SHALL apply the new value without any change to classification logic.
9. FOR ALL valid metric inputs, THE EVM_Engine SHALL return exactly one Project_State.
10. FOR ALL valid metric inputs, a higher min(CPI, SPI) with the same EAC and BAC SHALL not produce a more severe Project_State (monotonic property).
11. FOR ALL valid inputs, THE EVM_Engine SHALL return the same Project_State when classifying the same inputs twice (idempotence property).
12. THE EVM_Engine SHALL have unit tests for each threshold boundary value (0.95, 0.85 and 1.15).

### Requirement 10: Portfolio Dashboard [Tier 1]

**User Story:** As a project manager, I want a portfolio board with one column per state and one card per project, so that I can see who is alive, who is a zombie and who is flatlining at a glance, and open any project from its card.

#### Acceptance Criteria

1. THE Dashboard SHALL display the Portfolio_Board with three columns in this order: Alive, Zombie, Flatline. Each column header SHALL show the state label and the count of projects in that state.
2. THE Portfolio_Board SHALL show one Project_Card per project in the column of its Project_State, ordered by Severity_Order inside the column. Projects whose state is Undetermined SHALL be shown in a separate "Undetermined" group below the three columns, with the same cards.
3. EACH Project_Card SHALL display the project name, the Project_Type_Label, a progress bar showing EV divided by BAC_current as a percentage, CPI, SPI and EAC. An Undefined_Metric SHALL be shown as "n/d" (Requirement 8). THE progress bar SHALL show 0 percent with the text "n/d" when EV or BAC_current is undefined or BAC_current is not greater than 0, and SHALL never show a value outside 0 to 100 percent.
4. EACH Project_Card SHALL have a "View details" button. WHEN the user presses it, THE Platform SHALL select that project and open the EVM Control page (the Project_Detail_View) for it.
5. WHEN a Progress_Report, a reassignment or an upload in a Session changes project data, THE Dashboard of that Session SHALL show updated metrics on its next render and SHALL show no change made in any other Session.
6. IF the Data_Store contains no projects, THEN THE Dashboard SHALL display a message that tells the user to load the demo portfolio or upload files, with a link to the upload page.
7. THE Dashboard SHALL display the Status_Date used for the metrics.
8. THE Dashboard SHALL display every monetary amount (EAC and BAC) in USD with the label "USD".
9. THE Dashboard SHALL display, below the Portfolio_Board, the Table_View under the heading "Table view": a sortable table of all projects in Severity_Order with project id, name, Project_Type_Label, Project_State, CPI, SPI, EAC and BAC (BAC_current). WHEN the user selects a row of the Table_View, THE Platform SHALL open the Project_Detail_View for that project.
10. THE Portfolio_Board and the Table_View SHALL be built from the same computed rows, so a project has the same state, CPI, SPI and EAC in both.
11. THE Portfolio_Board SHALL use the Palette state colors for the column accents and the state labels (Requirement 30), and THE Halloween wording SHALL never change a number or a state label.

### Requirement 11: Project_Detail_View [Tier 1]

**User Story:** As a project control engineer, I want a detail view per project with metrics by package, so that I can see which package drives the variance.

#### Acceptance Criteria

1. THE Project_Detail_View SHALL display the project-level metrics BAC (BAC_current), PV, EV, AC, CV, SV, CPI, SPI, EAC, ETC, VAC and TCPI.
2. THE Project_Detail_View SHALL display a table of Work_Packages with budget, percent complete, PV, EV, AC, CPI and SPI.
3. THE Project_Detail_View SHALL identify the Work_Package with the largest absolute cost variance (CV) as the main variance driver.
4. THE Project_Detail_View SHALL display the project-level budget (BAC_original) split into the matched amount and the Unmatched amount.
5. THE Project_Detail_View SHALL display the S_Curve as a Plotly chart of cumulative PV, EV and AC in USD over time, with the Status_Date marked and BAC_current drawn as a step line that changes on each approved Change_Order `date`, and with the PV line stepping by the full Change_Order amount on that same date (Requirement 26).
6. THE Project_Detail_View SHALL display the project diagnosis defined in Requirement 12.
7. THE Project_Detail_View SHALL display every monetary amount in USD with the label "USD", including the Plotly chart axis.
8. THE Project_Detail_View SHALL display BAC_original, BAC_current at the Status_Date and the list of the Change_Orders of the project, marking each approved Change_Order dated after the Status_Date as not yet in effect and each pending Change_Order as not counted (Requirement 25).
9. THE Dashboard and THE Project_Detail_View SHALL display the project type as a Project_Type_Label (for example "Compressor plant" for `compressor_plant`) and SHALL never show the raw type identifier; for a type identifier outside the known list, THE Platform SHALL show the identifier with underscores replaced by spaces and the first letter capitalized.

### Requirement 12: LLM diagnosis that quotes only computed numbers [Tier 1]

**User Story:** As a project manager, I want a short diagnosis for each project, so that I understand why the project has its state and what to do next.

#### Acceptance Criteria

1. WHEN the user opens the Project_Detail_View of a project outside Demo_Mode, THE Diagnosis_Generator SHALL produce one paragraph of diagnosis through the LLM_Client, which calls the selected LLM_Provider.
2. THE Diagnosis_Generator SHALL pass to the LLM_Client the Project_State, CPI, SPI, EAC, BAC_current, BAC_original, the Approved_Total and the Pending_Total (all amounts in USD, the Approved_Total possibly negative), the main variance driver package, and any photo Discrepancy, all computed by Python; the Change_Order totals are computed values subject to the Diagnosis_Validator number rules of criteria 5 and 6.
3. THE Diagnosis_Generator SHALL instruct the LLM_Client to quote only the numbers provided and to end with one concrete recommended action.
4. THE Diagnosis_Generator SHALL produce the diagnosis in the UI language selected by the user (Spanish or English).
5. WHEN the LLM_Client returns text, THE Diagnosis_Validator SHALL check that every monetary amount, percentage and EVM index (CPI, SPI, TCPI) in the text equals a value of the same kind in the input context after rounding to the displayed precision, and SHALL accept any number that appears in the WBS codes, package names or cost descriptions passed in the input context.
6. IF the Diagnosis_Validator finds a monetary amount, percentage or EVM index (CPI, SPI, TCPI) that is not in the input context, THEN THE Diagnosis_Generator SHALL discard the text, retry once, and if the retry also fails, display a template-based diagnosis built only from the computed values.
7. IF the LLM_Client call fails or times out, THEN THE Platform SHALL display the template-based diagnosis and a message that tells the user to press "Regenerate" later.
8. WHEN the user presses "Regenerate", THE Diagnosis_Generator SHALL create a new diagnosis through the LLM_Client, subject to the Session_Rate_Limit.
9. THE Diagnosis_Generator SHALL not change any progress, cost or metric value stored in the Data_Store.
10. THE LLM_Client SHALL expose the two operations `generate_text` and `analyze_image`, and the Diagnosis_Generator SHALL call the LLM_Client only through these operations.
11. THE LLM_Client SHALL read the provider name (`LLM_PROVIDER`, from the environment or Streamlit secrets, with the Threshold_Config default `gemini`) and the model identifiers from the Threshold_Config, so that a change of provider requires a configuration change only.
12. THE LLM_Client SHALL support two LLM_Providers behind the same two operations `generate_text` and `analyze_image`: `bedrock` (Amazon Bedrock Converse API, `amazon.nova-lite-v1:0`, `AWS_REGION` default `us-east-2`) and `gemini` (`google-genai` SDK, `GEMINI_API_KEY`, a multimodal Flash model). WHEN `LLM_PROVIDER` holds any other value, THE LLM_Client SHALL raise a configuration error that names the accepted values.
13. THE LLM_Client SHALL apply the same Session_Rate_Limit, the same sanitized error classes and the same vision-response parsing to both LLM_Providers, and THE Diagnosis_Validator and the Site_Report validation SHALL apply to the output of both without change.
14. THE LLM_Client SHALL report, with each text or vision result, the provider name and model identifier that produced it.

### Requirement 13: Demo mode and live-call protection [Tier 1]

**User Story:** As a judge, I want the demo portfolio to use precomputed LLM outputs, so that I can explore the Platform without live API calls.

#### Acceptance Criteria

1. THE Dataset_Generator or a companion script SHALL create the Output_Cache with a diagnosis, in Spanish and English, for each of the 10 Demo_Portfolio projects.
2. WHILE Demo_Mode is active for a project, THE Platform SHALL read the diagnosis from the Output_Cache and make no live LLM call for that project.
3. WHEN the user uploads their own files, THE Platform SHALL treat the uploaded projects as outside Demo_Mode and use live LLM calls.
4. WHEN the user presses "Regenerate", THE Platform SHALL make a live LLM call for the selected item.
5. WHEN a session reaches the Session_Rate_Limit, THE Platform SHALL stop live LLM calls for that session and display a message that tells the user to continue with the cached demo content or to start a new session.
6. IF an Output_Cache entry is missing for a Demo_Portfolio item, THEN THE Platform SHALL display the template-based output and a message that tells the user to run the cache generation script.
7. WHILE Demo_Mode is active and the Output_Cache and the Embedding_Cache are complete, THE Platform SHALL operate all Tier 1 pages without LLM_Credentials and without any call to an LLM_Provider.
8. THE Platform SHALL label cached content with "Precomputed demo output".
9. THE Output_Cache SHALL record the `provider` and the `model_id` that produced every cached output (diagnosis, photo check and site report), and THE Platform SHALL show them next to the "Precomputed demo output" label.

### Requirement 14: Shared SQLite Data_Store [Tier 1]

**User Story:** As a project control engineer, I want all modules to share one data store, so that a change in one module appears in the others.

#### Acceptance Criteria

1. THE Data_Store SHALL hold the projects, Work_Packages, Chapter_Rows, Cost_Items, matches (top-1 and Top3_Candidates), Change_Orders, Weekly_Snapshots, Progress_Reports and photo metadata of one Session in one private in-memory SQLite database keyed by the session id.
2. WHEN a Session first accesses the Data_Store, THE Platform SHALL create an empty Data_Store with the full schema for that Session.
3. THE Platform SHALL access the Data_Store only through functions in `src/db.py`.
4. WHEN a module writes data in a Session, THE Platform SHALL make that data visible to all other modules of the same Session without restarting the app.
5. IF a write operation fails, THEN THE Platform SHALL roll back the operation, keep earlier data of that Session unchanged, and display a message that tells the user to retry.
6. THE Platform SHALL keep no database file that is shared between Sessions, and THE repository SHALL exclude `data/app.db` from version control.
7. THE Platform SHALL prevent every Session from reading or modifying the Data_Store of any other Session.
8. WHEN the user loads the Demo_Portfolio, THE Platform SHALL seed the Data_Store of the current Session by copying the bundled demo data.
9. THE Session_Registry SHALL hold at most MAX_SESSIONS Data_Stores at one time.
10. WHEN a new Session needs a Data_Store and the Session_Registry holds MAX_SESSIONS Data_Stores, THE Session_Registry SHALL evict the least recently used Data_Store and close its connection.
11. WHEN a Data_Store has been idle for more than SESSION_TTL_SECONDS, THE Session_Registry SHALL evict that Data_Store and close its connection.
12. THE Platform SHALL read MAX_SESSIONS and SESSION_TTL_SECONDS from the Threshold_Config.
13. THE Embedding_Cache and the Output_Cache SHALL stay global, read-only and immutable, and THE Platform SHALL let every Session read them without any Session writing to them.

### Requirement 15: Halloween theme, Fiscal_Fantasma, i18n and friendly errors [Tier 1]

**User Story:** As a user, I want a dark Halloween interface with a ghost guide and clear, funny messages, so that the Platform is memorable and easy to use.

#### Acceptance Criteria

1. THE Platform SHALL apply the Fiscal_Fantasma dark Halloween design defined in `.streamlit/config.toml`, `app/theme.py` and custom CSS (Requirement 30).
2. THE Fiscal_Fantasma SHALL display a Ghost_Tip at the top of each page (Requirement 31).
3. THE Platform SHALL use the colors and labels Alive, Zombie and Flatline consistently for Project_State on every page.
4. THE Platform SHALL display the UI in English by default, including the sidebar menu (Requirement 28).
5. THE Platform SHALL provide an EN/ES toggle in the sidebar.
6. WHEN the user changes the language toggle, THE Platform SHALL display all UI strings from the i18n_Dictionary in the selected language on the next render.
7. THE i18n_Dictionary SHALL contain an English and a Spanish string for every UI key.
8. THE Platform SHALL keep Spanish synthetic data descriptions unchanged when the UI language is English.
9. IF an error occurs, THEN THE Platform SHALL display a message in a friendly, lightly humorous tone that states what happened and what the user should do next.
10. IF an unexpected exception occurs in a page, THEN THE Platform SHALL display a friendly message with a next step and SHALL not display a raw stack trace.
11. WHEN a page has no data to show, THE Platform SHALL display an empty-state message with a link or instruction for the next action.
12. WHILE Demo_Mode is active, THE Platform SHALL label all Demo_Portfolio data shown in the UI with the text "Synthetic demo scenario".

### Requirement 16: Secrets, synthetic data and configuration [Tier 1]

**User Story:** As the project owner, I want secrets and configuration kept out of the code, so that the public repository is safe.

#### Acceptance Criteria

1. THE LLM_Client SHALL read the LLM_Credentials of the selected LLM_Provider (`AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY` and `AWS_REGION` for `bedrock`; `GEMINI_API_KEY` for `gemini`) only from environment variables or from Streamlit secrets.
2. THE Platform SHALL contain no LLM_Credentials in source code, logs, committed files or the user interface.
3. THE Platform SHALL provide `.env.example` with placeholder values for the LLM_Credentials and exclude `.env` and `.streamlit/secrets.toml` from version control.
4. IF the LLM_Credentials are missing and a live LLM call is requested, THEN THE Platform SHALL display a message that tells the user to set the credentials in the environment or in Streamlit secrets, or to use the demo portfolio.
5. THE Platform SHALL read thresholds, band limits, the discrepancy margin, the rate limit, the LLM provider name and the model names from the Threshold_Config.
6. THE project documentation SHALL state that the Bedrock LLM_Credentials belong to an IAM user whose policy allows only the action `bedrock:InvokeModel`, and that the Gemini key is read only from `GEMINI_API_KEY`.
7. IF a call to an LLM_Provider returns an authorization error, THEN THE Platform SHALL display a message that tells the user to check the credentials and the provider permission, without displaying the credential values or the raw error text.
8. WHILE Demo_Mode is active for a project, THE Platform SHALL make no call to an LLM_Provider for that project.
9. THE repository SHALL contain only synthetic data.
10. THE Platform SHALL not store absolute local file paths in committed files or in the Data_Store.
11. THE LLM_Client SHALL never write a credential value (AWS keys, session token, `GEMINI_API_KEY`) to logs, exception messages or the user interface, for either LLM_Provider.

### Requirement 17: Automated tests [Tier 1]

**User Story:** As the project owner, I want unit and property-based tests, so that the calculations and classifications are verified.

#### Acceptance Criteria

1. THE repository SHALL contain pytest unit tests for every EVM_Engine function.
2. THE repository SHALL contain Hypothesis property-based tests for the EVM_Engine invariants in Requirements 7 and 8.
3. THE repository SHALL contain Hypothesis property-based tests for Project_State classification in Requirement 9.
4. THE repository SHALL contain a Hypothesis round-trip test for the File_Parser and File_Printer in Requirement 1.
5. THE repository SHALL contain unit tests for the Confidence_Band limits (0.60 and 0.80) in Requirement 5.
6. THE repository SHALL contain unit tests for the Schema_Validator that cover each error type in Requirement 1.
7. THE repository SHALL contain a test that checks the Dataset_Generator output against the counts in Requirement 3 (10 projects, at least 1 Alive, at least 2 Flatline, at least 3 Zombie, P03 Flatline), computed with BAC_current.
8. THE repository SHALL contain a test for the Diagnosis_Validator in Requirement 12 with one passing text and one failing text, where the failing text contains a monetary amount, percentage or EVM index (CPI, SPI, TCPI) that is not in the input context, and the passing text contains a WBS code, kilometers or a pipe size that the Diagnosis_Validator does not check.
9. WHEN the command `pytest -q` runs, THE test suite SHALL run without live LLM calls, without LLM_Credentials and without network access, and both LLM_Providers SHALL be exercised only through mocked clients.
10. THE repository SHALL contain a test that loads the Demo_Portfolio and asserts that the Embedding_Model is not loaded (Requirement 19).
11. THE repository SHALL contain a test that checks that the Embedding_Cache has one match record for every Demo_Portfolio Cost_Item (Requirement 19).
12. THE repository SHALL contain a test that checks that the Dataset_Generator sets the `percent_complete` of each Demo_Photo-linked Work_Package equal to the `reported_progress` in the Photo_Metadata_File, without requiring a Discrepancy for every photo (Requirement 3).
13. THE repository SHALL contain a session-isolation test that applies writes (upload, demo load, reassignment, Progress_Report) in one Session and asserts that the Data_Store of a second Session, the Embedding_Cache and the Output_Cache stay unchanged (Requirement 14).
14. THE repository SHALL contain a test that recomputes the Top1_Accuracy and the Top3_Accuracy of the Embedding_Cache against the Ground_Truth, asserts that they equal the figures stored in the Embedding_Cache and stated in the README, asserts that the Accuracy_Target in the Threshold_Config equals 85 percent, and reports the Top3_Accuracy shortfall as an expected failure with the measured value when the Top3_Accuracy is below the Accuracy_Target (Requirement 4).
15. THE repository SHALL contain a Hypothesis property test that the Abbreviation_Normalizer is idempotent, and a test that the cache generation script and the live Matcher call the same normalizer function (Requirement 27).
16. THE repository SHALL contain unit tests for the Schema_Validator CBS rules of Requirement 1 (criteria 14 to 18), for the optional `scope_description` of Requirement 1 (criteria 20 and 21) and for the Change_Order_File and Snapshot_File rules of Requirements 25 and 26, including a negative `amount_usd`.
17. THE repository SHALL contain Hypothesis property tests for the PV invariants of Requirement 7 (criteria 15, 16 and 17) for each PV_Distribution, and unit tests with hand-computed values for the PV spreading and for the full-amount step of an approved Change_Order on its `date`, and unit tests for the budget-total warning of Requirement 1 (criteria 22 and 23) and for the report date rule of Requirement 21 (criteria 12 and 13).
18. THE repository SHALL contain a Hypothesis property test that BAC_current at each date minus BAC_original equals the sum of the approved Change_Orders (additive and deductive) dated on or before that date, and that changing a pending Change_Order or an approved Change_Order dated after the Status_Date leaves every metric at the Status_Date unchanged (Requirement 25).
19. THE repository SHALL contain a test that checks the generated Weekly_Snapshots against Requirement 3 (criterion 21), and the precedence of planned dates and of percent complete against Requirement 3 (criteria 18 and 19).
20. THE repository SHALL contain a test that a saved Progress_Report appends a Weekly_Snapshot that carries forward the previous `actual_cost_usd` and leaves all earlier Weekly_Snapshots unchanged (Requirements 21 and 26).
21. THE repository SHALL contain a test that a WBS_File without a `scope_description` column is accepted and that the embedding text of its Work_Packages is the normalized name alone (Requirements 1 and 27).
22. THE repository SHALL contain unit tests for the ISO_Date rules of Requirement 1 (criteria 24 to 28) that cover, for each date column of the WBS_File, Change_Order_File and Snapshot_File: a valid ISO_Date, the text dates "3/11/25" and "03-11-2025", an ISO-form impossible date (`2026-02-30`), a Native_Date_Cell in an .xlsx file, and an error message that contains the row number, the column name and `YYYY-MM-DD`.
23. THE repository SHALL contain a Hypothesis property test that, FOR ALL non-ISO date strings, THE Schema_Validator rejects the file with an error that names the row and the column, and that, FOR ALL valid dates, printing a date and parsing it back produces the same date (Requirement 1, criteria 24 to 28).
24. THE repository SHALL contain unit tests for the duplicate rules of Requirement 1 (criteria 29 to 31) that cover a duplicated Cost_Item `code` in one project, a duplicated `wbs_code` in one project, the same code in two different projects (accepted), and an error message that lists the duplicated codes and the row numbers.
25. THE repository SHALL contain a test that the cache test of criterion 14 also recomputes the Name_Only_Top1_Accuracy and the Name_Only_Top3_Accuracy from the Ground_Truth with the normalized Work_Package name only, asserts that they equal the figures stored in `accuracy.json` and stated in the README, and reports the Name_Only_Top3_Accuracy shortfall as an expected failure with the measured value when it is below the Accuracy_Target (Requirement 4, criteria 19 to 21).

### Requirement 18: Deployment on Streamlit Community Cloud [Tier 1]

**User Story:** As a judge, I want to open the Platform at a public HTTPS URL, so that I can evaluate it without installing anything.

#### Acceptance Criteria

1. THE Platform SHALL run on Streamlit Community Cloud from `app/Home.py`.
2. THE Platform SHALL be reachable at a public HTTPS URL.
3. THE repository SHALL list all dependencies in `requirements.txt`.
4. WHEN a Session starts on Streamlit Community Cloud with an empty Data_Store, THE Platform SHALL display the empty-state message and the "Load demo portfolio" action.
5. WHEN the user loads the demo portfolio on the deployed Platform, THE Platform SHALL show the Dashboard of that Session populated within 60 seconds, reading matches from the Embedding_Cache.
6. THE Platform SHALL stay available until 2027-01-29.
7. IF the Data_Store of a Session has been evicted, THEN THE Platform SHALL create an empty Data_Store for that Session and display a friendly message that states the session timed out and its data was cleared, and that tells the user to load the demo portfolio or upload the files again.

### Requirement 19: Stay within the Streamlit Community Cloud memory limit [Tier 1]

**User Story:** As a judge, I want the Platform to stay online without running out of memory, so that I can explore the demo without crashes.

#### Acceptance Criteria

1. THE Dataset_Generator or a companion script SHALL write the Embedding_Cache to `data/synthetic/cache/`, containing the embeddings and the match records (top-1 Work_Package code, Match_Score, Confidence_Band and the Top3_Candidates with their scores) of every Demo_Portfolio Cost_Item, together with the Top1_Accuracy and the Top3_Accuracy against the Ground_Truth.
2. WHILE a project belongs to the Demo_Portfolio, THE Platform SHALL read its embeddings and matches from the Embedding_Cache and SHALL not load the Embedding_Model.
3. WHEN the user loads the Demo_Portfolio, THE Platform SHALL complete the load with the Embedding_Model not loaded in memory.
4. THE Platform SHALL load the Embedding_Model only when the user uploads files for a project outside the Demo_Portfolio, or when the user retries matching for such a project.
5. WHEN the Platform loads the Embedding_Model, THE Platform SHALL load it once per server process and reuse the loaded instance for later matching runs.
6. THE Platform SHALL run the Embedding_Model on CPU only.
7. THE repository SHALL list in `requirements.txt` a CPU-only build of PyTorch, and THE Threshold_Config SHALL name `paraphrase-multilingual-MiniLM-L12-v2` as the Embedding_Model.
8. IF the Embedding_Model cannot be loaded, THEN THE Platform SHALL keep the uploaded data, mark the matching as pending and display a message that tells the user to retry matching from the Match page, without ending the session.
9. IF an Embedding_Cache entry is missing for a Demo_Portfolio project, THEN THE Platform SHALL mark the matching of that project as pending and display a message that tells the user to run the cache generation script, without loading the Embedding_Model.
10. WHILE Demo_Mode is active, THE Platform SHALL keep the resident memory of the server process below 1 GB on every Tier 1 page.
11. THE Platform SHALL use no paid API for embeddings.
12. FOR ALL Demo_Portfolio Cost_Items, THE Embedding_Cache SHALL contain exactly one match record per Cost_Item (invariant property).
13. THE cache generation script SHALL build the embedding text with the same Abbreviation_Normalizer function and the same text composition (Work_Package name followed by Scope_Description, or the Work_Package name alone when the Scope_Description is empty) as the live Matcher.
14. THE cache generation script SHALL also compute the Name_Only_Top1_Accuracy and the Name_Only_Top3_Accuracy of the Demo_Portfolio against the Ground_Truth, using the normalized Work_Package name only and ignoring the Scope_Description, and SHALL store both values in `accuracy.json` next to the Top1_Accuracy and the Top3_Accuracy.

### Requirement 25: Change orders and current budget [Tier 1]

**User Story:** As a project control engineer, I want change orders to modify the project baseline, so that EVM metrics use the approved budget.

#### Acceptance Criteria

1. THE Platform SHALL accept a Change_Order_File in CSV and Excel (.xlsx) formats with the columns `project_id`, `wbs_code`, `co_id`, `description`, `amount_usd`, `status`, `date`.
2. IF a Change_Order_File has a `status` other than `approved` or `pending`, an `amount_usd` that is not a number, a `date` that is not a valid date, or a `co_id` repeated within a project, THEN THE Schema_Validator SHALL reject the file and list each error with its row number, column name and expected format.
3. IF a Change_Order_File has a `project_id` that does not exist, or a `wbs_code` that does not exist in the WBS of that project, THEN THE Schema_Validator SHALL reject the file and list the row number and the unknown value.
4. THE File_Parser SHALL store valid Change_Orders in the Data_Store and THE File_Printer SHALL write them back into the fixed schema.
5. FOR ALL valid sets of Change_Orders, parsing, then printing, then parsing SHALL produce records equivalent to the original (round-trip property).
6. THE EVM_Engine SHALL compute BAC_current at a date d as BAC_original plus the sum of the `amount_usd` (positive or negative) of the approved Change_Orders of the project with `date` on or before d, and SHALL compute the current budget of a Work_Package at d as its original budget plus the approved Change_Orders of its code with `date` on or before d.
7. THE EVM_Engine SHALL use BAC_current at the Status_Date as BAC in EV, EAC, VAC, TCPI and in the EAC limit of Requirement 9, and SHALL exclude from BAC_current every approved Change_Order dated after the Status_Date and every pending Change_Order.
8. IF a project has no Change_Orders, THEN THE EVM_Engine SHALL return BAC_current equal to BAC_original.
9. THE Project_Detail_View SHALL display BAC_original, BAC_current at the Status_Date, the Approved_Total, the Pending_Total and a table of Change_Orders with `co_id`, `wbs_code`, `description`, `amount_usd`, `status` and `date`, all amounts in USD.
10. THE Diagnosis_Generator and the Site_Report generator SHALL receive the Approved_Total and the Pending_Total as computed values.
11. FOR ALL valid inputs and each date d, BAC_current at d minus BAC_original SHALL equal the sum of the approved Change_Order amounts with `date` on or before d, and changing the amount or presence of a pending Change_Order, or of an approved Change_Order dated after the Status_Date, SHALL leave every metric at the Status_Date unchanged (invariant property).
12. THE Schema_Validator SHALL accept a negative `amount_usd` as a deductive Change_Order.
13. IF the original budget of a Work_Package plus the sum of the approved Change_Orders of its code (all dates) is below 0, THEN THE Schema_Validator SHALL reject the file and list the `wbs_code`, the original budget and the sum of the approved Change_Orders.
14. THE Schema_Validator SHALL apply the ISO_Date rules of Requirement 1 (criteria 24 to 28) to the `date` column of a Change_Order_File, so that a non-ISO text date is rejected with an error that names the row number, the column `date` and the expected format `YYYY-MM-DD`.

### Requirement 26: Weekly actual history and S-curve [Tier 1]

**User Story:** As a project control engineer, I want weekly actual progress and cost per package, so that I can see the project S-curve and the EVM trend over time.

#### Acceptance Criteria

1. THE Platform SHALL accept a Snapshot_File in CSV and Excel (.xlsx) formats with the columns `project_id`, `wbs_code`, `snapshot_date`, `actual_percent`, `actual_cost_usd`.
2. IF a Snapshot_File has an `actual_percent` outside 0 to 100, an `actual_cost_usd` below 0, an invalid `snapshot_date`, an unknown `project_id` or `wbs_code`, or two rows with the same `wbs_code` and `snapshot_date`, THEN THE Schema_Validator SHALL reject the file and list each error with its row number and column name.
3. IF the latest Weekly_Snapshot of a Work_Package has an `actual_percent` different from the `percent_complete` of that Work_Package, THEN THE Schema_Validator SHALL reject the file and list the `wbs_code`, both values and the Weekly_Snapshot date.
4. THE Platform SHALL store Weekly_Snapshots in the Data_Store and SHALL never overwrite or delete a stored Weekly_Snapshot.
5. THE EVM_Engine SHALL compute BAC_current, PV, EV, AC, CPI and SPI of a project for each Weekly_Snapshot date, using for each Work_Package its latest Weekly_Snapshot on or before that date (0 percent and 0 USD when it has none), its current budget at that date and BAC_current at that date (assumption A8).
6. IF a project has no Weekly_Snapshots, THEN THE EVM_Engine SHALL return AC as 0, and THE Platform SHALL display CPI as "n/d" in line with Requirement 8.
7. THE Project_Detail_View SHALL display the S_Curve of PV (daily), EV and AC (at the Weekly_Snapshot dates) in USD over time, with the Status_Date marked, BAC_current drawn as a step line on each approved Change_Order `date`, and the y-axis labeled "USD".
8. IF a project has fewer than 2 Weekly_Snapshot dates, THEN THE Project_Detail_View SHALL display a message that tells the user to upload a Snapshot_File or to save Progress_Reports, instead of the S_Curve.
9. FOR ALL valid inputs, THE EVM_Engine SHALL return a cumulative AC series that does not decrease over time when the `actual_cost_usd` of each Work_Package does not decrease (invariant property).
10. THE Platform SHALL keep the last Weekly_Snapshot of each Work_Package consistent with the current `percent_complete` of that package, and THE project-level AC SHALL equal the sum of the last `actual_cost_usd` values of its Work_Packages.
11. THE Schema_Validator SHALL apply the ISO_Date rules of Requirement 1 (criteria 24 to 28) to the `snapshot_date` column of a Snapshot_File, so that a non-ISO text date is rejected with an error that names the row number, the column `snapshot_date` and the expected format `YYYY-MM-DD`.

### Requirement 27: Abbreviation normalizer [Tier 1]

**User Story:** As a project control engineer, I want field abbreviations expanded before matching, so that "Sold." matches "soldadura" without renaming my packages.

#### Acceptance Criteria

1. THE Abbreviation_Normalizer SHALL replace each whole-token abbreviation found in the abbreviation list of the Threshold_Config with its expansion, including at least "Sold." to "soldadura", "Mov." to "movimiento", "Inst." to "instalacion", "Tub." to "tuberia", "END" to "ensayos no destructivos" and "Ing." to "ingenieria".
2. THE Threshold_Config SHALL hold the abbreviation list as editable data, with one entry per abbreviation giving its expansion and whether the match is case-sensitive.
3. THE Platform SHALL apply the same Abbreviation_Normalizer function to Cost_Item descriptions, Work_Package names and Scope_Descriptions in the cache generation script and in live matching.
4. THE Platform SHALL store and display the original, unnormalized text and use the normalized text only as embedding input.
5. IF an expansion in the abbreviation list contains an abbreviation of the list, THEN THE Threshold_Config loader SHALL reject the list and name the offending entry.
6. FOR ALL input texts, normalizing a normalized text SHALL produce the same text (idempotence property).
7. WHEN a Work_Package has an empty Scope_Description, THE Platform SHALL pass only the normalized Work_Package name as the embedding text of that package, in the cache generation script and in live matching.

### Requirement 28: English by default and a translated menu [Tier 1]

**User Story:** As a judge or an English-speaking user, I want the whole interface in English from the first screen, and as a Spanish-speaking user I want to switch everything to Spanish with one toggle, so that I can use the Platform in my language.

#### Acceptance Criteria

1. WHEN a Session starts, THE Platform SHALL select English, regardless of the browser language.
2. WHILE English is selected, THE Platform SHALL show every UI string in English: sidebar menu labels, page titles, Ghost_Tips, buttons, table headers, chart titles and axis labels, messages and the footer. Only the synthetic data descriptions stay in Spanish (Requirement 15.8).
3. THE Platform SHALL show the sidebar menu with an icon and these English labels, in this order: Dashboard, Project Upload, Semantic Match, EVM Control, Visual Inspection, Progress Report, Site Report.
4. THE Platform SHALL show in the sidebar menu only the pages that exist, so that no menu item leads to an unbuilt page.
5. THE Platform SHALL provide an EN/ES toggle in the sidebar. WHEN Spanish is selected, THE Platform SHALL show the menu labels as Panel, Carga de proyecto, Match semántico, Control EVM, Inspección visual, Parte de avance and Reporte de obra, and every other UI string from the i18n_Dictionary in Spanish.
6. THE Platform SHALL show Spanish only after the user selects it with the toggle. THE default page file names, the browser tab titles and the default menu SHALL be in English.
7. THE Platform SHALL keep the selected language in the Session state and keep it while the user moves between pages.

### Requirement 29: Session profile without accounts [Tier 1]

**User Story:** As a visitor, I want to give a display name and a role in a few seconds, or skip it with one click, so that reports show who reported them without any sign-up.

#### Acceptance Criteria

1. WHEN a Session has no Session_Profile and the user opens the Dashboard, THE Platform SHALL show an optional, collapsed profile card (Requirement 47.6) with a display name field, a Role selector with the options Project Manager, Field Inspector and Cost Controller, a "Continue" button and a "Skip as Guest" button.
2. WHEN the user presses "Skip as Guest", THE Platform SHALL set the Session_Profile to the Guest profile (display name "Guest", no Role) with that one click, and SHALL show the Dashboard.
3. WHEN the user presses "Continue" with a display name of 1 to 30 characters after trimming spaces and a selected Role, THE Platform SHALL set the Session_Profile. IF the name is empty after trimming, or longer than 30 characters, or no Role is selected, THEN THE Platform SHALL not set the profile and SHALL tell the user which field to correct and that "Skip as Guest" is available.
4. THE Platform SHALL keep the Session_Profile only in the Session state. THE Platform SHALL not ask for or store a password, an e-mail address, a phone number or any other personal data, SHALL not use cookies or browser storage for the profile, SHALL not write the profile to a file or a log, and SHALL not send it to the LLM_Provider.
5. WHEN a Session_Profile exists, THE Platform SHALL show in the header of every page an avatar with the initials of the display name and the text "Welcome back, <name>" with the Role label when a Role is set. THE initials SHALL be the first letters of up to the first two words of the name, in upper case ("Guest" shows "G").
6. THE Platform SHALL escape the display name before it is rendered in HTML, so that a name such as `<b>x</b>` is shown as text.
7. THE Platform SHALL provide a "Change profile" action that returns to the profile card and lets the user pick another name and Role.
8. THE Platform SHALL show the profile card only on the Dashboard, and it SHALL never stop the page (revised 2026-12-01, Requirement 47.6). A page opened directly without a Session_Profile SHALL work with the Guest profile and SHALL not block the user.
9. THE Platform SHALL not store the Session_Profile in the Demo_Portfolio, in the Output_Cache or in any shared data; a new Session starts without a profile.

### Requirement 30: Fiscal_Fantasma visual design [Tier 1]

**User Story:** As a judge and as a user, I want a polished, original dark dashboard that scares me first and then makes the work easy, so that the Platform is memorable and easy to read.

#### Acceptance Criteria

1. THE Platform SHALL use one original design called Fiscal_Fantasma, inspired by modern dark dashboards and not copied from any existing product, with a near-black charcoal page background, dark purple card surfaces with a subtle purple glowing border, a pumpkin orange accent, and the state colors toxic green for Alive, amber for Zombie and crimson for Flatline.
2. THE Palette SHALL be defined once in `app/theme.py` (background, sidebar, card surface, card border, glow, accent, text, muted text, and the three state colors plus the Undetermined color). THE CSS, the config theme, the state colors in `app/ui_helpers.py` and every Plotly chart SHALL take their colors from the Palette.
3. THE Platform SHALL show cards with rounded corners (at least 14 px radius), inner padding of at least 16 px and at least 16 px spacing between cards, and SHALL use a readable sans-serif font with a base size of at least 16 px.
4. THE Platform SHALL keep a contrast ratio of at least 4.5:1 between the text colors and the card surface and the page background, and between each state color and the card surface, so that a state color can be used for text.
5. THE Platform SHALL show a sidebar navigation with an icon for each menu item (Requirement 28.3), the language toggle, and the Session_Profile controls, in the same dark purple style.
6. THE Platform SHALL draw every Plotly chart with one shared Plotly template built from the Palette (dark background, same fonts, grid lines in a muted purple). THE S_Curve SHALL label its series "PV", "EV" and "AC" in the legend with their meaning ("planned value", "earned value", "actual cost"), SHALL draw each series with a different color and line style, SHALL label the end of each line directly, and SHALL title the y-axis "USD".
7. THE Platform SHALL never use the Halloween wording or colors to alter a number, a unit, a state label or a metric; the wording applies to titles, tips, empty states and messages only.
8. THE Platform SHALL apply the design to every existing page, and every new page SHALL use the same shared theme helper.

### Requirement 31: Ghost tips and footer [Tier 1]

**User Story:** As a first-time user, I want a short tip on every page and a clear footer, so that I know what the page does and what the Platform is built with.

#### Acceptance Criteria

1. THE Platform SHALL show one Ghost_Tip at the top of every page, in the selected language, of at most 140 characters.
2. THE Ghost_Tip SHALL use light Halloween wording and SHALL contain no digits, so that it never states or changes a number.
3. THE Platform SHALL show a footer on every page with the text "Built with Kiro" and the license name (AGPL-3.0, read from one constant that matches the `LICENSE` file). WHILE Spanish is selected, THE footer SHALL read "Hecho con Kiro" and the same license name.
4. THE empty-state and error messages SHALL keep the light humor of Requirement 15.9 and SHALL always say what to do next.
5. THE help text (tooltip) of every metric SHALL explain the metric in plain words in the selected language, not only repeat its value: its formula and what a low or high value means (for example "CPI = EV / AC; below 1.00 means you are spending more than you are earning"). This covers BAC, PV, EV, AC, CV, SV, CPI, SPI, EAC, ETC, VAC and TCPI, the Project_State labels Alive, Zombie and Flatline with their Threshold_Config thresholds, the Confidence_Bands and the Top-3 candidates and accuracy. A money tooltip SHALL also keep the full money value. Threshold values in the text SHALL be read from the Threshold_Config.

### Requirement 32: Progress charts with a view selector [Tier 1]
**User Story:** As a project control engineer, I want to switch between physical progress in percent and cost performance in USD, so that I can see schedule progress and money without mixing the two.
#### Acceptance Criteria
1. THE Project_Detail_View (page 3) and the Site_Report page (page 6) SHALL show one progress chart with a view selector offering "Physical progress (%)" and "Cost performance (USD)", in the selected language, with "Physical progress (%)" selected first. Each view SHALL have a tooltip that explains what it compares.
2. THE "Physical progress (%)" view SHALL draw "Planned %" as cumulative PV / BAC_current by date, daily from the project start to the planned finish, reaching 100 percent at the planned finish, and "Actual %" as EV / BAC_current at each Weekly_Snapshot date, drawn only up to the Status_Date.
3. THE "Physical progress (%)" view SHALL label only the last Actual % point (the Status_Date) and the Planned % point of that date with their value to one decimal followed by "%", showing every value in the hover tooltip (revised 2026-12-01, Requirement 49), SHALL use a y-axis from 0 to 100 percent, SHALL name the legend entries "Planned %" and "Actual %", and SHALL show the caption "Physical progress weighted by budget (EV/BAC), per PMI EVM practice".
4. THE "Physical progress (%)" view SHALL show a callout at the Status_Date with the gap between Actual % and Planned %, in points: "ahead by X pts" when Actual % is above Planned %, "behind by X pts" when it is below, and "on plan" when both are equal at one decimal. THE gap SHALL be computed by Python from the same series, never by the LLM.
5. THE "Physical progress (%)" view SHALL never use AC or AC / BAC (budget spent) as a progress value.
6. THE "Cost performance (USD)" view SHALL be the S_Curve of Requirement 26.7 and Requirement 30.6 without change.
7. IF a project has fewer than 2 Weekly_Snapshot dates, or BAC_current is not above 0 at every plotted date, THEN THE chart SHALL show the message of Requirement 26.8 instead of a figure.
8. THE Platform SHALL keep the percent series (planned, actual, gap) in a pure function with unit tests, and a test over the Demo_Portfolio SHALL report whether the Actual % curve separates from the Planned % curve in the direction given by each project's SPI (below 1 means behind, above 1 means ahead). THE test SHALL report a mismatch and SHALL NOT change any project parameter or state to force agreement.
### Requirement 33: Fiscal_Fantasma mascot and help panel [Tier 1]
**User Story:** As a first-time user, I want a friendly guide and a glossary at hand, so that I can look up any EVM term without leaving the page.
#### Acceptance Criteria
1. THE Platform SHALL draw the Fiscal_Fantasma mascot as an original inline SVG: a friendly ghost with a yellow construction hard hat, a reflective vest and an inspection clipboard. THE SVG SHALL take its colors from the Palette (no hex value outside `app/theme.py`), SHALL have an accessible title, and SHALL NOT use or imitate the Kiro logo or any third-party character.
2. THE Platform SHALL show the mascot next to the Ghost_Tip on every page and in every empty state.
3. THE Platform SHALL provide an "Ask Fiscal Fantasma" help panel in the sidebar of every page (and, since 2026-12-01, in the floating mascot, Requirement 53), with a glossary in English and Spanish of: BAC, PV, EV, AC, CV, SV, CPI, SPI, EAC, ETC, VAC, TCPI, S-curve, physical progress, Alive, Zombie, Flatline, Confidence_Bands and Top-3.
4. THE glossary SHALL reuse the tooltip texts of Requirement 31.5 (the same i18n keys) and SHALL add texts only for the terms that have no tooltip (S-curve, physical progress). EVERY glossary entry SHALL exist in both languages and be non-empty, and Threshold_Config values in the text SHALL be read from the config.
5. THE mascot and the glossary SHALL never alter a number, unit or state label (Requirement 30.7).
## Tier 2: After Tier 1 works end to end (modules 4, 5 and 6)

### Requirement 20: Visual inspection of field photos [Tier 2]

**User Story:** As a project control engineer, I want field photos analyzed against reported progress, so that I can detect overstated progress.

#### Acceptance Criteria

1. THE Platform SHALL allow the user to select a photo and a linked Work_Package on the inspection page.
2. WHEN the user submits a photo for analysis outside Demo_Mode, THE Vision_Analyzer SHALL send the photo through the `analyze_image` operation of the LLM_Client and return a description of visible progress and a Visible_Progress estimate from 0 to 100.
3. THE Vision_Analyzer SHALL store the description, the Visible_Progress and the linked photo metadata in the Data_Store.
4. WHEN the Visible_Progress is more than 15 percentage points below the reported percent complete of the linked Work_Package, THE Platform SHALL flag a Discrepancy.
5. WHEN the Visible_Progress is 15 or fewer percentage points below the reported percent complete, or above it, THE Platform SHALL not flag a Discrepancy.
6. THE Platform SHALL read the 15-point margin from the Threshold_Config.
7. THE Platform SHALL display a Discrepancy with the reported percent, the Visible_Progress and the difference.
8. THE Platform SHALL present photo results as evidence and SHALL not change the reported percent complete or any cost value.
9. WHILE Demo_Mode is active for the project of the demo photo, THE Platform SHALL show the photo check result from the Output_Cache.
10. IF the LLM_Client call fails or the photo format is unsupported, THEN THE Platform SHALL keep the photo stored and display a message that tells the user to retry or to upload a JPG or PNG file.
11. IF the Visible_Progress returned by the LLM_Client is outside 0 to 100 or missing, THEN THE Vision_Analyzer SHALL discard the result and display a message that tells the user to retry.
12. THE Output_Cache SHALL contain, for each Demo_Photo listed in the Photo_Metadata_File, a photo check that stores the real output of the configured vision model run on that photo, with the provider and model id recorded as provenance, and never a value copied from the Photo_Metadata_File. THE Platform SHALL show the AI Visible_Progress next to the human ground-truth `visible_progress` from the Photo_Metadata_File, and SHALL compute the Discrepancy from the AI Visible_Progress against the reported percent complete (Requirement 3).
13. FOR ALL pairs of reported percent and Visible_Progress from 0 to 100, THE Platform SHALL flag a Discrepancy if and only if reported minus Visible_Progress is greater than 15 (property of the discrepancy rule).
14. THE cache generation script SHALL call the real vision model of the selected LLM_Provider for each Demo_Photo, SHALL record the provider and model id with each cached photo check, and SHALL not use the `visible_progress` of the Photo_Metadata_File as the cached value (integrity rule).
15. THE Platform SHALL label every demo photo check shown in the UI with the text "Synthetic demo scenario".

### Requirement 21: Progress report form [Tier 2]

**User Story:** As a field inspector, I want a mobile-friendly form to report progress, so that I can update a package from the site.

#### Acceptance Criteria

1. THE Platform SHALL provide a form with the fields date, project, Work_Package, percent complete (0 to 100), comment and an optional photo, and with no cost field.
2. THE Platform SHALL display the form in a single-column layout that is usable at a screen width of 360 pixels.
3. WHEN the user selects a project, THE Platform SHALL list only the Work_Packages of that project.
4. WHEN the user saves a valid form, THE Platform SHALL store a Progress_Report in the Data_Store.
5. WHEN a Progress_Report is saved, THE Platform SHALL update the percent complete of the selected Work_Package and SHALL append a Weekly_Snapshot dated on the report date, with the reported percent and the `actual_cost_usd` of the latest earlier Weekly_Snapshot of that package carried forward (0 when the package has no earlier Weekly_Snapshot), without changing any earlier Weekly_Snapshot.
6. WHEN a Progress_Report is saved, THE EVM_Engine SHALL recompute the metrics and Project_State of the project.
7. WHEN a Progress_Report with a photo is saved, THE Vision_Analyzer SHALL run the photo check for the Work_Package and THE Platform SHALL store the result with the report.
8. IF the reported percent is lower than the current percent of the Work_Package and the comment is empty, THEN THE Platform SHALL reject the save and display a message that tells the user to add a comment that explains the decrease.
9. IF a required field is empty or the percent is outside 0 to 100, THEN THE Platform SHALL reject the save and name the field to correct.
10. IF the photo check fails after the report is saved, THEN THE Platform SHALL keep the report, mark the photo check as pending, and display a message that tells the user to retry the check.
11. AFTER a save, THE Platform SHALL display the new Project_State and the photo check result (if any).
12. IF the report date is on or before the date of the latest existing Weekly_Snapshot of the same project (the project-level latest snapshot date, taken over all Work_Packages of that project), THEN THE Platform SHALL reject the save, store nothing, and display an error message that shows the report date and the latest snapshot date and tells the user to choose a later date.
13. WHEN the report date is after the latest existing Weekly_Snapshot date of the project, or the project has no Weekly_Snapshot, THE Platform SHALL accept the report date.
14. WHEN a Progress_Report is saved, THE Platform SHALL record in it `reported_by` (the display name) and `reported_role` (the Role, or empty for Guest) from the Session_Profile of that moment (Requirement 29), and SHALL not show a "reported by" input in the form. WITHOUT a Session_Profile the values SHALL be "Guest" and empty.
15. WHEN a Progress_Report is saved, THE Platform SHALL set the Status_Date of the project of that Session to the report date, in the same transaction as the report, the percent update and the Weekly_Snapshot, whenever the report date is later than the current Status_Date (the Status_Date never moves backwards). A rejected save SHALL leave the Status_Date unchanged.
16. AFTER the Status_Date moves, THE EVM_Engine SHALL compute PV, EV, AC, the other metrics, BAC_current, the Project_State and the S_Curve at that one Status_Date, using only Weekly_Snapshots and approved Change_Orders dated on or before it. THE Platform SHALL NOT show a metric evaluated at a different date than the others.
17. THE Status_Date change SHALL apply only to the private Data_Store of the Session; Output_Cache entries of the Demo_Portfolio keep the numbers of the original Status_Date, and THE Platform SHALL show a template or regenerated text instead of a cached text whose numbers no longer match.

### Requirement 22: Report history [Tier 2]

**User Story:** As a project control engineer, I want the full history of progress reports, so that I can audit who reported what and when.

#### Acceptance Criteria

1. THE Data_Store of a Session SHALL keep every Progress_Report saved in that Session as a separate record, and THE Platform SHALL not show those Progress_Reports in any other Session.
2. WHEN a new Progress_Report is saved for a Work_Package in a Session, THE Data_Store of that Session SHALL keep all earlier Progress_Reports of that Session for that Work_Package unchanged.
3. THE Platform SHALL display the Report_History filtered by project and Work_Package, ordered by report date, newest first.
4. THE Platform SHALL display for each history entry the date, project, Work_Package, percent complete, comment, who reported it (`reported_by` and Role) and the photo check result when one exists.
5. THE Platform SHALL provide no action that edits or deletes a Progress_Report.
6. FOR ALL sequences of N saved Progress_Reports, THE Report_History SHALL contain N entries (invariant property).

### Requirement 23: Weekly Site_Report generation [Tier 2]

**User Story:** As a project manager, I want a structured weekly site report per project, so that I can share a clear status without writing it by hand.

#### Acceptance Criteria

1. WHEN the user requests a Site_Report for a project and period outside Demo_Mode, THE Platform SHALL generate the report through the LLM_Client.
2. THE Platform SHALL generate one Site_Report per project and period (assumption A6).
3. THE Site_Report SHALL contain these sections in this order: 1) Estado general, 2) Avance por paquete, 3) Hallazgos de inspección, 4) Partidas sin asignar, 5) Acciones recomendadas.
4. THE Site_Report SHALL show in section 1 the Project_State, CPI, SPI, EAC, BAC_current, BAC_original and the approved and pending Change_Order totals.
5. THE Site_Report SHALL show in section 2 the five Work_Packages with the largest absolute cost variance.
6. THE Site_Report SHALL list in section 3 each photo Discrepancy of the period, or state that none exist.
7. THE Site_Report SHALL list in section 4 the Unmatched Cost_Items of the project, or state that none exist.
8. THE Site_Report SHALL contain at most 3 recommended actions in section 5.
9. THE Platform SHALL pass all monetary amounts, percentages and EVM indices (CPI, SPI, TCPI) to the LLM_Client as computed values and SHALL apply the Diagnosis_Validator to the generated text, which checks only those three kinds of numbers and accepts any number that appears in the WBS codes, package names or cost descriptions passed in the context.
10. WHILE Demo_Mode is active, THE Platform SHALL display the Site_Report from the Output_Cache and add the footer "Generado con datos sintéticos".
11. IF the LLM_Client call fails or the Session_Rate_Limit is reached, THEN THE Platform SHALL display a template-based report built from computed values and a message that tells the user what to do next.
12. THE Platform SHALL display the generated Site_Report in the app.
13. THE Platform SHALL pass the approved and pending Change_Order totals, BAC_original and BAC_current to the LLM_Client in the Site_Report context as computed values, subject to the number rules of criterion 9.
14. WHEN a Site_Report is generated or shown, THE Platform SHALL show one "Generated by" field (revised 2026-12-01, replacing the earlier "Prepared by <name>, <Role>" line, see Requirement 43.2): the display name of the Session_Profile when the visitor entered one, otherwise "Frankenstein Fiscal" (never "Guest"). THE name SHALL not be sent to the LLM_Client and SHALL be added by the Platform after the text is validated. A Site_Report read from the Output_Cache SHALL show the profile of the current Session, not a stored name.

### Requirement 24: Site_Report export [Tier 2]

**User Story:** As a project manager, I want to download the site report as Markdown and HTML, so that I can send it by email or archive it.

#### Acceptance Criteria

1. THE Platform SHALL provide a "Download Markdown" action for a displayed Site_Report.
2. THE Platform SHALL provide a "Download HTML" action for a displayed Site_Report.
3. THE Report_Exporter SHALL produce a Markdown file whose content equals the displayed report text.
4. THE Report_Exporter SHALL produce an HTML file that contains all sections and values of the Markdown file.
5. THE Report_Exporter SHALL name each file with the project id and the period.
6. FOR ALL valid Site_Report texts, converting the exported Markdown to HTML and extracting its text SHALL contain every section heading of the report (metamorphic property).

## Tier 3: Final improvements before the Kiroween submission (2026-12-03)

Tier 3 groups the last improvements in four blocks. Block 1 (Readability, Requirements 34 to 36) and Block 4 (Showcase, Requirements 37 to 40) come first, then Block 2 (Export with traceability, Requirements 41 to 44). Block 3 (the "Ask the Fiscal Ghost" chat, Requirements 45 and 46) is OPTIONAL and is built last, only if time allows. All user-facing text in these requirements is bilingual (English and Spanish) through the i18n_Dictionary, English by default (Requirement 28). The Welcome page (`app/Home.py`) and the Dashboard (`app/pages/0_Dashboard.py`) are the current names of the entry page and the portfolio page. The Welcome page never gates access, and nothing in Tier 3 changes that rule. Requirements 47 to 54 (at the end of the file) record the polish pass of 2026-12-01, which was built before Requirements 34 to 46.

### Requirement 34: Readable KPI card labels [Tier 3, Block 1]

**User Story:** As a project manager, I want to read the full name of every KPI card, so that I know what each number means without guessing from a truncated label.

#### Acceptance Criteria

1. THE Platform SHALL show the full text of every label of the KPI bar (Projects, Alive, Zombie, Flatline, Critical alerts, Portfolio BAC) on the Dashboard and on page 3, in English and in Spanish, with no ellipsis, wrapping the label onto a second line when it does not fit.
2. THE label font size of a KPI card SHALL be smaller than the default metric label (at most 0.8 rem) and SHALL be defined once in `app/theme.py`. THE value (the number) SHALL keep its current size.
3. THE cards of one KPI row SHALL keep the same height whether a label wraps or not, so the values stay on one line.
4. THE same label rule SHALL apply to every metric card of the Platform (pages 2, 3, 5 and 6), not only to the KPI bar.
5. EVERY KPI label string SHALL have at most 28 characters in each language, so that it fits in at most two lines in a six-column row on a 1366 px screen.

### Requirement 35: Wide tables stay readable [Tier 3, Block 1]

**User Story:** As a project control engineer, I want to read every cell of every table, so that long texts such as the reason of an alert are never cut off.

#### Acceptance Criteria

1. EVERY table of the Platform that can be wider than its container SHALL either wrap its long text onto several lines or scroll horizontally, so no cell content is cut without a way to read it.
2. THE "Variance alerts" table of the Dashboard SHALL show the full text of its Reason column, wrapped onto several lines.
3. THE Platform SHALL provide one helper (`chrome.wide_table`) that draws a read-only table with wrapped text inside a horizontally scrollable container and escapes every cell. THE Portfolio Table_View, which needs sorting and row selection, SHALL keep `st.dataframe` with explicit column widths and its native horizontal scroll.
4. THE helper SHALL be used by every other table of `app/` (variance alerts, package table, Change_Order table, match tables, Report_History, inspection results). A test SHALL scan `app/` and fail when a table is drawn in another way.
5. THE helper SHALL never change a value, unit or number format (Requirement 30.7) and SHALL work in both languages.

### Requirement 36: No untranslated text in reports and pages [Tier 3, Block 1]

**User Story:** As a Spanish-speaking user, I want every page and every report in Spanish when Spanish is selected, so that I never read an English phrase in the middle of a Spanish sentence (for example "unmatched cost items" in the Spanish Site_Report).

#### Acceptance Criteria

1. WHILE Spanish is selected, THE Platform SHALL show no English sentence, label or snake_case identifier (such as `unmatched_total`) in any page or generated report, and WHILE English is selected it SHALL show no Spanish sentence in the interface. Synthetic project and package names stay in Spanish by design (steering), and the terms of the allow-list (EVM acronyms, USD, the state names, product and technology names) are exempt.
2. THE fact labels that the Platform puts into a Site_Report or diagnosis prompt, and the text of the template report, SHALL be written through the i18n_Dictionary in the language of the report, so that no English label enters a Spanish prompt.
3. THE Platform SHALL provide a pure function `find_untranslated(text, lang)` in `src/i18n_audit.py` that returns the offending phrases of a text, using a list of English marker words and phrases, a detector of snake_case identifiers and an allow-list kept in one place.
4. A test SHALL apply the audit to: every i18n_Dictionary entry (a Spanish text equal to its English text must be in the allow-list), the rendered Spanish text of every page with the Demo_Portfolio loaded, the Spanish template Site_Report and diagnosis, and every Spanish entry of the Output_Cache. THE test SHALL list each phrase with its location.
5. THE audit SHALL be tested with a positive case (a Spanish text that contains "unmatched cost items" is flagged) and a negative case (a correct Spanish text with the allow-listed terms is not flagged).
6. A Spanish Output_Cache entry that fails the audit SHALL be regenerated with the resumable cache script and never edited by hand, and the regenerated entry SHALL pass the Diagnosis_Validator (Requirement 12.4).

### Requirement 37: "The Stitches" page and technology badges [Tier 3, Block 4]

**User Story:** As a hackathon judge, I want to see the parts that were stitched together and how data flows between them, so that I understand the Frankenstein idea in one glance.

#### Acceptance Criteria

1. THE Platform SHALL provide a page "The Stitches" (Spanish: "Las Costuras") at `app/pages/8_The_Stitches.py`, listed in the sidebar menu, reachable by its URL (`/The_Stitches`) without passing through the Welcome page.
2. THE page SHALL draw a diagram of the stitched parts and the data flowing between them: the NLP semantic match of CBS to WBS, the EVM engine, the visual inspection of photos against reported progress, the LLM reports, the per-session data store and the Streamlit interface. Each arrow SHALL be labelled with the data it carries.
3. THE diagram SHALL take its colors from the Palette, its structure from one pure data definition in `src/stitches.py` (no hex value in `app/` outside `app/theme.py`), and the name of the LLM provider and model from the Threshold_Config, so the page never states a technology that is not configured.
4. THE page SHALL list each part with a one-line description, the technology that powers it and the page of the Platform where it can be seen, with a link to that page.
5. EVERY page of the Platform SHALL show a small technology badge under its title with the technologies that power it (for example Semantic Match: sentence-transformers and cosine similarity; EVM Control: the Python EVM engine; Visual Inspection: the vision LLM).
6. THE texts of the page and of the badges SHALL exist in English and Spanish, and the badges SHALL contain no number.

### Requirement 38: 60-second guided demo [Tier 3, Block 4]

**User Story:** As a hackathon judge with little time, I want a guided walk through the Platform, so that I see the main value in about one minute.

#### Acceptance Criteria

1. THE Welcome page SHALL show a "Watch demo" button next to "Start demo", with the label "≈ 60 s" (the tour takes about one minute). THE button is an optional shortcut: no page of the Platform SHALL require the tour, and the sidebar menu and every direct URL SHALL keep working during and after it.
2. WHEN the user presses "Watch demo", THE Platform SHALL load the Demo_Portfolio into the Session and open step 1.
3. THE tour SHALL have four steps in this order: Dashboard, Alerts (the EVM Control page of the first Critical project in Severity_Order), Match (the Semantic Match page) and Report (the Site_Report page of that project). EACH step SHALL show a banner at the top of its page with the step number, one sentence of at most 140 characters in the selected language, and "Back", "Next" and "Exit tour" buttons.
4. THE sentences SHALL describe what the page shows and SHALL contain no number that is not read from the computed data (for example the count of Critical projects is passed in from the data).
5. THE tour state SHALL live only in the Session state. "Exit tour" or the end of the last step SHALL clear it, and a page opened by URL without an active tour SHALL show no banner.
6. THE tour logic (steps, transitions, target page and project) SHALL be a pure function in `src/tour.py`, tested without Streamlit.
7. THE tour SHALL be manual: it moves only when the user presses "Next" or "Back", with no automatic advance and no timer (decision of 2026-12-01). EACH banner SHALL show the label "≈ 60 s" for the whole tour, in English and Spanish.

### Requirement 39: README "How it was built with Kiro" [Tier 3, Block 4]

**User Story:** As a hackathon judge, I want a short, verifiable account of how Kiro was used, so that I can score the depth of the Kiro usage.

#### Acceptance Criteria

1. THE README SHALL contain a section "How it was built with Kiro" with: the spec (requirements, design and tasks) and its counts (number of requirements, correctness properties, tasks done and total), the hooks (i18n guard and secrets guard) and what each one does, the steering documents and what each one enforces, the number of tests, and the command to run them (`python -m pytest -q`).
2. THE counts SHALL be computed by `scripts/readme_facts.py` from the repository and written between markers in the README, and a test SHALL fail when the README block differs from the computed block, so no number is typed by hand.
3. THE section SHALL link to `docs/kiro-journey.md` and to the `.kiro/` folder.
4. THE repository SHALL track the `.kiro/` folder (specs, steering and hooks) and `.gitignore` SHALL NOT ignore it. A test SHALL check with git that no file of `.kiro/` is ignored and that its specs, steering files and hooks are tracked, and SHALL be skipped when the checkout has no git metadata.

### Requirement 40: README "Value and market" [Tier 3, Block 4]

**User Story:** As a hackathon judge, I want to know who needs this product and what it improves, so that I can judge its potential impact.

#### Acceptance Criteria

1. THE README SHALL contain a section "Value and market" that names the users (field inspectors and the project management offices of capital projects in energy and infrastructure in Latin America), the pain it solves (cost, schedule and field photos live in separate systems, so overruns are found after they happen) and what the Platform does about it.
2. THE section SHALL present the matching result as a comparison, not as a pass or fail: the Top-3 accuracy with the scope description (91.5 percent) next to the name-only baseline (60.5 percent) and the difference in points, with a short sentence on what the scope description adds. THE section SHALL NOT use the words "NOT met".
3. THE figures SHALL be read from `data/synthetic/cache/accuracy.json` and written between markers by the cache script, and a test SHALL fail when the section differs from them. The 85 percent target and its pass or fail wording stay in the "Matcher accuracy" block (Requirement 4.17), which this requirement does not change.
4. THE section SHALL state that the data is synthetic and that the figures come from the Demo_Portfolio, not from real projects.

### Requirement 41: Excel export of the Site_Report [Tier 3, Block 2]

**User Story:** As a project control engineer, I want the site report as an Excel file, so that I can filter, share and archive its numbers.

#### Acceptance Criteria

1. THE Site_Report page SHALL provide a "Download Excel" action that produces an `.xlsx` file with `openpyxl`, named with the project id and the period (Requirement 24.5).
2. THE workbook SHALL have a "Summary" sheet (the Traceability_Block of Requirement 43, then state, CPI, SPI, EAC, BAC_current, BAC_original and the Change_Order totals) and one sheet per report section: package progress (top 5 by variance), inspection findings, unassigned items and recommended actions.
3. EVERY sheet SHALL have filled header cells, thin borders on every table cell, and column widths fitted to the content. Monetary cells SHALL be numbers (not text) with a USD number format, percentages SHALL be numbers with a percent format, and CPI and SPI SHALL have two decimals.
4. THE sheet names and headers SHALL be in the language of the report (English or Spanish).
5. THE values in the workbook SHALL be the same computed values as in the displayed report. THE LLM SHALL NOT write or change any cell number.

### Requirement 42: Word export of the Site_Report [Tier 3, Block 2]

**User Story:** As a project manager, I want the site report as a Word document, so that I can send it as a formal document.

#### Acceptance Criteria

1. THE Site_Report page SHALL provide a "Download Word" action that produces a `.docx` file with `python-docx`, named with the project id and the period.
2. THE document SHALL use styled headings (title and one heading per section in the order of Requirement 23.3), tables with visible borders for the numeric sections, and the Traceability_Block after the title.
3. THE document SHALL have a header with the app name and the project, and a footer with the generation date and "Synthetic data" when the project belongs to the Demo_Portfolio, plus the page number.
4. THE document SHALL be in the language of the report and SHALL contain the same computed values and the same text as the displayed report.
5. THE addition of `python-docx` (and of `tzdata` for the time zone of Requirement 43) to `requirements.txt` SHALL be explained in the commit message (steering: no dependency outside the list without a reason).

### Requirement 43: Traceability block in every export [Tier 3, Block 2]

**User Story:** As an auditor or reader of an exported report, I want to know which data, version, model and moment produced it, so that I can trust and reproduce it.

#### Acceptance Criteria

1. THE Report_Exporter SHALL add the same Traceability_Block to the Excel file, the Word file, the Markdown file and the HTML file of a Site_Report, with these fields: application name and version (with the short git commit when available), project (or portfolio), data cut-off date (the Status_Date), generation date and time in the America/La_Paz time zone, "Generated by", AI provider and model, and a "Synthetic data" label.
2. "Generated by" SHALL be the single field that names the author of the report: the display name of the Session_Profile when the visitor entered one, otherwise "Frankenstein Fiscal" (never "Guest"). It replaces the "Prepared by" line of Requirement 23.14 in the displayed report and in all four formats. THE name SHALL NOT be sent to the LLM_Client (Requirement 23.14).
3. THE provider and model SHALL be the ones recorded with the text (Requirement 13.9): the Output_Cache entry, or the live call. WHEN the report is the template, THE block SHALL say that no AI model was used.
4. THE "Synthetic data" label SHALL be shown when the project belongs to the Demo_Portfolio (Requirement 15.12) and, for the Markdown and HTML files, SHALL keep the footer of Requirement 23.10.
5. THE version SHALL come from one constant in the Threshold_Config, and the commit from `git rev-parse --short HEAD` or the `APP_COMMIT` environment variable. WHEN neither is available, THE field SHALL show the version alone and SHALL NOT fail.
6. THE block SHALL be built by one pure function (`src/export.py`, `build_traceability`) from explicit inputs (clock, profile, report, project), so that the four formats cannot differ, and its labels SHALL be in the language of the report.
7. THE block SHALL contain no credential, no file path and no personal data other than the display name of the Session_Profile.

### Requirement 44: Export verification [Tier 3, Block 2]

**User Story:** As the owner of the Platform, I want automatic checks of the exported files, so that a broken or incomplete export never reaches a user.

#### Acceptance Criteria

1. A test SHALL generate the Excel, Word, Markdown and HTML files of a Demo_Portfolio Site_Report, in English and in Spanish, and open the Excel with `openpyxl` and the Word with `python-docx` without errors.
2. THE test SHALL check that each of the four files contains every field of the Traceability_Block of Requirement 43, with the value given by the inputs.
3. THE test SHALL check for the Excel file the sheet list, the filled headers, the borders, the USD number format on monetary cells and that monetary cells are numeric, and for the Word file the headings, the tables, the header and the footer.
4. THE test SHALL check that "Generated by" falls back to "Frankenstein Fiscal" for Guest, that a template report states that no model was used, and that a missing git commit does not fail the export.
5. THE tests SHALL run without network access and without credentials (Requirement 17.9).

### Requirement 45: "Ask the Fiscal Ghost" chat [Tier 3, Block 3, OPTIONAL]

**User Story:** As a project manager, I want to ask the Fiscal Ghost a question about my portfolio in my own words, so that I get an answer with the numbers and the project ids without opening every page.

#### Acceptance Criteria

1. THE "Ask Fiscal Fantasma" panel of the floating mascot (Requirement 33) SHALL keep the glossary term selector and SHALL add a free-text question box and the conversation.
2. THE chat SHALL answer only from the loaded portfolio. THE Platform SHALL send the LLM_Client a structured Portfolio_Summary (per project: id, name, state, CPI, SPI, EAC, BAC_current, alert level, gap between planned and actual percent, and the data cut-off date), and SHALL NOT send CSV files, cost items, photos, the Session_Profile or any credential.
3. EVERY answer SHALL cite the project ids it talks about (for example P06) and the figures from the Portfolio_Summary. THE Platform SHALL validate the answer: every project id SHALL exist in the summary and every amount, percentage and index SHALL appear in it (Requirement 12.4); an answer that fails is discarded and a template answer built from the summary is shown.
4. WHEN a question is outside the portfolio or outside EVM and project control, THE chat SHALL say so politely, in the selected language, say what it can answer, and SHALL NOT invent data. THE Platform SHALL decide this before any LLM call with a deterministic scope check, and SHALL also instruct the model to refuse.
5. THE chat SHALL answer in the language selected in the interface (English or Spanish).
6. THE chat SHALL use the existing LLM_Client and LLM_Provider (Requirement 12.12). WHEN no credentials are set (public demo), THE chat SHALL show a clear notice and SHALL offer five sample questions with precomputed answers from the Output_Cache, in both languages.
7. THE Session_Rate_Limit SHALL apply to live chat calls (Requirement 13.5).

### Requirement 46: Chat limits, safety and tests [Tier 3, Block 3, OPTIONAL]

**User Story:** As the owner of the Platform, I want the chat to be bounded and safe, so that it cannot leak secrets, run up the API bill or mislead users.

#### Acceptance Criteria

1. THE chat SHALL keep at most the last 6 question and answer pairs in the Session state and SHALL send at most those to the LLM_Client.
2. THE chat SHALL reject a question longer than 300 characters or empty, with a message that says what to do, and SHALL not call the LLM_Client.
3. THE chat SHALL never show or return an API key, a credential value or the text of the system prompt. WHEN asked for them, it SHALL refuse. THE answer validator SHALL discard any answer that contains a fragment of the system prompt or a credential-shaped string.
4. THE system prompt and the Portfolio_Summary SHALL be built by pure functions in `src/chat.py` and SHALL contain no secret.
5. TESTS SHALL check, with a fake LLM_Client and without network access: the summary contains only portfolio data; the cited project ids and figures come from the summary; a question outside the portfolio is refused without an LLM call; the chat works without credentials with the five sample answers; history and message length are limited; no key or system prompt text appears in any answer; answers follow the selected language.
6. THE five sample questions and their answers SHALL be generated by the resumable cache script (section `chat`), validated by the answer validator, and recorded with provider and model (Requirement 13.9).

## Tier 3, record of the polish pass of 2026-12-01 (already built and tested)

Requirements 47 to 54 record, after the fact, the changes made in the final polish pass so that the spec stays complete and every line of the code traces to a requirement. They are implemented and tested (task 22). Where one of them changes the wording of an earlier requirement, the earlier requirement carries a revision note that points here, and this section wins.

### Requirement 47: Welcome page that never gates access, Dashboard on its own page [Tier 3, record]

**User Story:** As a first-time visitor or judge, I want to see what the product is and reach any module in one click, so that nothing stands between me and the data.

#### Acceptance Criteria

1. THE entry page `app/Home.py` SHALL be a Welcome page with no login, no password, no form and no required click. THE sidebar menu with every module SHALL be visible from the first second, and every page SHALL open directly from its URL (for example `/EVM_Control`) without passing through the Welcome page.
2. THE Welcome page SHALL show, on the left, the hard-hat Fiscal_Fantasma mascot, the product name, the line "AI project control for oil and gas capital projects" and a short subtitle, and on the right a card "Enter the haunted portfolio" with a "Start demo" button and the note "Synthetic data only. No account needed." All texts SHALL exist in English and Spanish.
3. THE "Start demo" button SHALL be an optional shortcut: it loads the Demo_Portfolio into the Session and opens the Dashboard.
4. BELOW the card, THE Welcome page SHALL show six module cards (Project Upload, Semantic Match, EVM Control, Visual Inspection, Progress Report, Site Report), each with its icon, one line on what it does and a direct link to the module.
5. THE Dashboard (Portfolio_Board, Table_View, KPI bar and variance alert summary) SHALL live on `app/pages/0_Dashboard.py`, listed in the menu as "Dashboard".
6. THE Session_Profile card (Requirement 29) SHALL be an optional collapsed card on the Dashboard. It SHALL never stop the page: the portfolio is always drawn below it, and "Skip as Guest" and "Continue" keep working.
7. THE page keys SHALL be, in menu order: welcome, dashboard, project_upload, semantic_match, evm_control, visual_inspection, progress_report, site_report, evm_guide. THE Stitches_Page of Requirement 37 is added after the guide.

### Requirement 48: Planned and actual progress built from the same baseline [Tier 3, record]

**User Story:** As a project control engineer, I want the planned and the actual curves to come from the same schedule and to be credible, so that a project with near-zero progress for months cannot look Alive.

#### Acceptance Criteria

1. THE default PV_Distribution SHALL be `s_curve` (Requirement 7.12), so the planned curve follows an S shape from the baseline schedule. THE `linear`, `front_loaded` and `back_loaded` distributions SHALL stay available through the Threshold_Config.
2. THE Dataset_Generator SHALL write the Weekly_Snapshots of each Work_Package from the week of its planned start to the Status_Date (revising Requirement 3.21: the count is no longer 12 to 20). THE percent history SHALL follow the planned S-curve of that package, stretched so that it ends exactly on the reported `percent_complete`, with a small seeded week-to-week variation; the cost history SHALL follow the percent history with a seeded exponent between 0.92 and 1.08 and end exactly on the package AC.
3. THE first snapshot of a package SHALL be within 6 days of its planned start and at most 5 percent, and every snapshot SHALL stay within 12 points of the package's own planned percent scaled to its final percent. Percent and cost SHALL never decrease.
4. THE generator SHALL keep the seed (42) and the stream of random draws of the other generated files, so `cbs.csv`, the Ground_Truth, the matches and the embeddings do not change.
5. THE generator SHALL keep calibrating the CPI and SPI targets of each project as before and SHALL NOT tune any value to reach a state. THE state of every project SHALL be reported after a regeneration, and a state change SHALL be reported to the owner.
6. THE Output_Cache entries whose numbers depend on the regenerated data (diagnoses and site reports) SHALL be regenerated with the resumable script and SHALL pass the Diagnosis_Validator.
7. THE generated-data tests SHALL check that each history starts with the package, follows its planned S-curve within 12 points and never decreases (revising Requirement 17.19).

### Requirement 49: Chart labels only on the last point [Tier 3, record]

**User Story:** As a user of the progress charts, I want labels that do not overlap, so that I can read the chart and still get every value when I need it.

#### Acceptance Criteria

1. THE "Physical progress (%)" view SHALL draw a text label only on the last point of each series (the Status_Date), revising Requirement 32.3, and SHALL show every value, with its date, in the hover tooltip.
2. THE "Cost performance (USD)" view SHALL keep its direct labels on the last point of PV, EV and AC (Requirement 30.6).
3. A test SHALL check that the Actual % series has exactly one non-empty label, on its last point, and that the tooltip template shows the value.

### Requirement 50: Variance alerts [Tier 3, record]

**User Story:** As a project manager, I want a clear alert level per project with the recommended action, so that I know which projects need a corrective action or a change request.

#### Acceptance Criteria

1. THE Platform SHALL compute for each project the gap in points between Actual % and Planned % at the Status_Date as `(EV - PV) / BAC_current x 100`, rounded to one decimal, the same value as the callout of Requirement 32.4. THE computation SHALL be a pure function in `src/alerts.py`, never done by the LLM.
2. THE alert level SHALL be Critical when the project is behind plan by 10 points or more, or min(CPI, SPI) is below 0.85, or EAC is above 1.15 times BAC_current; otherwise Watch when it is behind plan by 5 points or more, or min(CPI, SPI) is below 0.95; otherwise "Verify progress" when it is ahead of plan by 10 points or more; otherwise On track. When no value is defined the level SHALL be Undetermined.
3. THE limits SHALL live in the Threshold_Config (`ALERT_WATCH_GAP_POINTS`, `ALERT_CRITICAL_GAP_POINTS`, `ALERT_AHEAD_GAP_POINTS`, `ALERT_WATCH_INDEX`, `ALERT_CRITICAL_INDEX`, `ALERT_EAC_CRITICAL_RATIO`). THE index limits and the EAC ratio SHALL default to the Project_State limits (0.95, 0.85 and 1.15), so an alert is never softer than the state: a Flatline project is always Critical and a Zombie project is at least Watch. THE EAC rule uses the 1.15 ratio and not "EAC above BAC" (decision of the owner, 2026-12-01), because every project with CPI below 1.00 has EAC above BAC.
4. THE alert of a project that is ahead of plan by 10 points or more SHALL carry a "Verify that reported progress is not overstated" action and a link to the Visual Inspection page, in addition to the action of its level.
5. THE recommended action SHALL be: Watch, "Investigate the cause and prepare a recovery plan (corrective action)"; Critical, "Consider a change request (re-baseline or additional budget) through integrated change control"; Verify progress, "Verify that reported progress is not overstated". All texts SHALL exist in English and Spanish.
6. THE EVM Control page SHALL show an alert panel for the selected project (level, planned %, actual %, gap, the reasons that fired with the project's own numbers, the action and the thresholds note). THE Dashboard SHALL show the alert level in its table and a "Variance alerts" summary of the projects that are not On track, most urgent first.
7. THE UI SHALL state that these are the control thresholds of this app, configurable in `src/config.py`, and not values mandated by PMI.

### Requirement 51: Portfolio KPI bar [Tier 3, record]

**User Story:** As a project manager, I want the portfolio figures at the top of the page, so that I see the size and health of the portfolio at a glance.

#### Acceptance Criteria

1. THE Dashboard and the EVM Control page SHALL show at the top a KPI bar with: number of projects, count of projects per state (Alive, Zombie, Flatline), number of Critical alerts and the portfolio BAC (sum of BAC_current, USD).
2. THE figures SHALL be computed by one pure function (`portfolio.portfolio_kpis`) from the same rows as the rest of the page, with compact money formatting and a tooltip on every card (the full value in the BAC tooltip).
3. THE readability of the labels is covered by Requirement 34.

### Requirement 52: EVM Guide page [Tier 3, record]

**User Story:** As a user who is not an EVM specialist, I want every term explained with a real example, so that I can read the numbers of the Platform without leaving it.

#### Acceptance Criteria

1. THE Platform SHALL provide the page "EVM Guide" (Spanish "Guía EVM") at `app/pages/7_EVM_Guide.py`, in the menu, in English and Spanish.
2. THE page SHALL cover BAC, PV, EV, AC, CV, SV, CPI, SPI, EAC, ETC, VAC, TCPI, S-curve, physical progress versus budget consumption, change request versus corrective action, and the thresholds and states of the Platform. EACH term SHALL have a definition written in the Platform's own words (no text copied from PMBOK or any standard), the formula, how to read it and a worked example.
3. THE worked examples SHALL use the numbers that the Platform's own calculation gives for the synthetic project P01 at its Status_Date, computed by `src/guide.py` through the same functions as EVM Control, never typed by hand.
4. THE page SHALL end with an "Official references" section with exactly three links: PMI, The Standard for Earned Value Management (https://www.pmi.org/standards/earned-value-management); U.S. GAO, Cost Estimating and Assessment Guide, GAO-20-195G (https://www.gao.gov/products/GAO-20-195G); U.S. GAO, Schedule Assessment Guide, GAO-16-89G (https://www.gao.gov/products/GAO-16-89G).
5. EACH glossary entry (Requirement 33) that has a guide term SHALL offer a "Read more in the EVM Guide" button that opens the guide on that term without losing the Session.
6. THE thresholds text SHALL state that the thresholds are the control thresholds of this app and not values mandated by PMI.

### Requirement 53: Floating Fiscal Fantasma [Tier 3, record]

**User Story:** As a user, I want the ghost guide to stay with me while I scroll and to tell me something useful for the page I am on, so that help is always one click away.

#### Acceptance Criteria

1. THE Platform SHALL draw the hard-hat mascot in a fixed position in the bottom-right corner of every page, with a gentle floating animation, built in `app/mascot.py` with colors from the Palette.
2. EVERY so often the mascot SHALL show a small speech bubble with a tip that depends on the current page (for example, on EVM Control, "CPI below 1.00 means the project spends more than it earns"). THE tips SHALL exist in English and Spanish, one per page key.
3. WHEN the user clicks the mascot, THE Platform SHALL open the "Ask Fiscal Fantasma" glossary in place (term selector, explanation and the "Read more" button of Requirement 52.5). THE sidebar glossary of Requirement 33.3 SHALL remain.
4. THE mascot SHALL never cover the main content on a normal laptop screen (the page reserves a right gutter) and SHALL respect `prefers-reduced-motion`: no movement, and the bubble shown only on hover or focus.
5. THE mascot widgets SHALL be drawn after the page content, so they never precede the widgets of the page.

### Requirement 54: Deployment polish, guards and honest vision accuracy [Tier 3, record]

**User Story:** As the owner of the Platform, I want a clean deployment and guards against the mistakes we already made, so that the submission does not show raw keys, secrets or warnings.

#### Acceptance Criteria

1. THE `.streamlit/config.toml` SHALL set `toolbarMode = "minimal"` under `[client]`, and the file SHALL stay equal to what `app/theme.py` generates.
2. THE `app/` code SHALL use `width="stretch"` or `width="content"` and no `use_container_width`.
3. THE repository SHALL have two Kiro hooks in `.kiro/hooks/`: an i18n guard that runs `scripts/check_i18n_keys.py` on save of `app/**/*.py` or `src/i18n.py` and reports i18n keys that are missing or lack English or Spanish text, and a secrets guard that runs `scripts/scan_secrets.py` on save of any file and warns when an API-key pattern is found outside `.streamlit/secrets.toml` and `.env`.
4. THE README SHALL have a "Vision accuracy" section computed by `scripts/vision_accuracy.py` from `photo_checks.json` and the photo metadata: mean absolute error, direction of the bias, whether the P03 overreport is flagged, and the statement that photo checks are a triage signal for a human inspector, not a verdict.
5. THE Hypothesis profile of the tests (no deadline, `too_slow` suppressed, 100 examples) SHALL be registered in `tests/conftest.py`, so it is active before any test module is imported.
6. THE "Matcher accuracy" block of the Semantic Match page SHALL be laid out in rows (titles, descriptions, metric cards, notes) so the cards of the two columns line up, with the labels "Top-1 accuracy" and "Top-3 accuracy" in both columns.
7. THE steering file `tech.md` SHALL describe Gemini (`gemini-3.1-flash-lite`) as the default provider that produced the shipped caches and Amazon Bedrock Nova Lite (`us-east-2`) as supported by the same client through `LLM_PROVIDER`.

## Tier 3, Block 5: Deviation Board (human-in-the-loop)
### Requirement 55: Ticket detection and identity [Tier 3, Block 5]
**User Story:** As a project controls engineer, I want each detected deviation turned into a ticket that the agent analyses and I approve or reject, so that every corrective action has a traceable human decision.
#### Acceptance Criteria
1. WHEN a portfolio is loaded, THE Deviation_Board SHALL create one package Ticket per Work_Package whose variance alert level (Requirement 50) is Watch or Critical, or whose "actual ahead of plan" alert is raised, using the existing thresholds in `src/config.py` and the same pure functions of `src/alerts.py`, applied to the Work_Package metrics. THE Deviation_Board SHALL NOT add or change any threshold.
2. WHEN a project has one or more Cost_Items that are Unmatched or in the Review band and have not been reassigned by the user, THE Deviation_Board SHALL create exactly ONE match Ticket for that project, not one per Cost_Item. THE match Ticket SHALL show the count of Unmatched items, the count of Review items and the total USD amount of those items. A project without such Cost_Items SHALL NOT have a match Ticket, and a Cost_Item in the High band SHALL NOT count.
3. THE Deviation_Board SHALL give each Ticket a stable id "FF-<n>", numbered from 1 in this order: severity (Critical, Watch, Verify, Match), then project id, then Work_Package code. IT SHALL give each Ticket a title that names the project, the package and the deviation, for example "FF-12 · P03 / 3.2 · cost overrun 18%"; the title of a match Ticket names the project, the number of Cost_Items and the total in compact USD, for example "FF-15 · P03 · 34 cost items need match review (USD 1.2M)". Each Ticket SHALL also show its severity, the metric values and its status. THE title SHALL be built from computed values and an i18n template, in the selected language.
4. WHEN the demo portfolio is loaded, THE Deviation_Board SHALL produce the same Tickets with the same ids every time.
5. THE detection SHALL be a pure function in `src/deviation_board.py`, with no I/O and no LLM call.
### Requirement 56: Board columns, assignment and manual moves [Tier 3, Block 5]
**User Story:** As a project controls engineer, I want to see where each deviation is in the workflow and to take a ticket over myself, so that I stay in control of the agent.
#### Acceptance Criteria
1. THE Deviation_Board SHALL show three columns, Detected, In analysis and Ready for review, plus a Resolved section with the Approved and Rejected Tickets, and a count per column and for the section.
2. WHEN a Ticket is created, THE Deviation_Board SHALL assign it to the agent "Fiscal Fantasma". THE user SHALL be able to reassign it to "Human" and back to the agent.
3. WHILE a Ticket is assigned to Human, THE user SHALL move it between the columns Detected, In analysis and Ready for review with buttons, one step at a time, without the agent and without any LLM call.
4. WHEN a Human-assigned Ticket enters Ready for review without an agent analysis, THE Deviation_Board SHALL attach its Ticket_Evidence and Proposed_Action computed by the same pure rules (Requirement 57.3) and the template text (Requirement 58.2), and SHALL label the source "Template".
5. THE Deviation_Board SHALL allow only the transitions of the state machine in the design; every other move SHALL be rejected with a message that says what the user can do. The agent SHALL NOT act on a Human-assigned Ticket.
### Requirement 57: Agent analysis and Proposed_Action [Tier 3, Block 5]
**User Story:** As a project controls engineer, I want the agent to gather the evidence and propose one action, so that I decide on facts and not from scratch.
#### Acceptance Criteria
1. WHEN the user runs the agent on a Ticket or presses "Analyse all", THE agent SHALL move each Ticket assigned to it from Detected to In analysis, gather the Ticket_Evidence (package EVM metrics, change orders, photo-check result if any, match confidence) and propose exactly one Proposed_Action from the fixed list of the glossary.
2. "Analyse all" SHALL process only the Tickets in Detected that are assigned to the agent, one at a time, and SHALL show progress.
3. THE Proposed_Action SHALL be chosen deterministically from the computed metrics by a pure function. The first rule that applies wins: (a) a match Ticket gives "confirm or fix the CBS-WBS match" while its project still has Unmatched or Review Cost_Items that were not reassigned, and "monitor (no action)" otherwise; (b) WHEN the latest valid photo check of the Work_Package has its discrepancy flag true (the 15-point margin of Requirement 20), the action is "verify reported progress (field inspection)" regardless of CPI and SPI; (c) a Critical alert gives a change request, "additional budget" when the cost reasons fired (`eac_critical`, or `index_critical` with CPI below the critical index) and "re-baseline" otherwise; (d) a Watch alert gives "recovery plan (corrective action)"; (e) an alert that is only "actual ahead of plan" gives "verify reported progress (field inspection)"; (f) a Work_Package that no longer raises an alert gives "monitor (no action)". An ahead-of-plan flag that comes with a Watch or Critical alert SHALL be shown in the evidence and SHALL NOT change the action of rules (c) and (d), as in Requirement 50.4.
4. WHEN the agent finishes, THE Ticket SHALL move to Ready for review and show the Ticket_Evidence, the Proposed_Action and the rationale.
5. THE evidence SHALL be read from the Data_Store and the computed metrics at the time of the analysis. THE agent SHALL NOT write progress, cost or match values, and SHALL NOT change any threshold.
6. WHEN the Ticket has a photo check, THE Ticket_Evidence SHALL show the reported progress and the AI-estimated progress of the Work_Package side by side with the discrepancy flag and the source of the check. THE Demo_Portfolio SHALL produce for project P03, package 3.2, a package Ticket whose Proposed_Action is "verify reported progress (field inspection)" (reported 80%, AI-estimated 0%).
7. THE match Ticket SHALL show, in its evidence, the count per band, the total USD and the largest Cost_Items, and SHALL offer a link that opens the Semantic Match page filtered to its project.
### Requirement 58: Explanation text, its source and the cache [Tier 3, Block 5]
**User Story:** As a project controls engineer, I want to know whether the explanation came from the AI, from a stored AI answer or from a template, so that I can judge how much to trust it.
#### Acceptance Criteria
1. THE explanation text of a Ticket SHALL come, in this order, from: (a) the Board_Explanation_Cache, when it holds a valid entry for the same Ticket facts, Proposed_Action and language, labelled "AI (cached)"; (b) the LLM_Client (Requirement 12.12), when credentials are available and the Session_Rate_Limit allows it, using a prompt that contains only numbers already computed by Python, labelled "AI (live)"; (c) the deterministic template, labelled "Template". THE LLM SHALL never compute or change a number.
2. IF no cache entry is valid, no credentials are available, the Session_Rate_Limit is used up, the LLM call fails, or the text fails the number check of the Diagnosis_Validator against the Ticket_Evidence, THEN THE agent SHALL use a deterministic template text in the selected language.
3. THE Ticket SHALL show which source produced the text ("AI (cached)", "AI (live)" or "Template") and, for the AI sources, the provider and model; the Decision_Record SHALL store the source.
4. EVERY number, title, severity and Proposed_Action shown on a Ticket SHALL come from the Ticket_Evidence and the pure rules, never from the explanation text.
5. THE Deviation_Board SHALL offer a "Regenerate" action on an analysed Ticket that skips the cache and makes one live call under the Session_Rate_Limit.
6. THE Board_Explanation_Cache SHALL be the file `data/synthetic/cache/board_explanations.json`, written by the section `board_explanations` of `scripts/generate_output_cache.py` with the same pattern as the other sections: resumable, rate limited, `--status` without network, a stop on quota with the progress saved, provider and model recorded in every entry (Requirement 13.9). Each entry (one per demo Ticket and language) SHALL hold the text, the Proposed_Action and a fingerprint of the Ticket facts and evidence, and SHALL pass the number check; an entry whose fingerprint or action no longer matches SHALL be ignored.
7. A test SHALL fail when the shipped cache has no valid entry for a Ticket of the Demo_Portfolio in either language.
8. TESTS SHALL NOT call a live LLM (Requirement 17.9).
### Requirement 59: Human decision [Tier 3, Block 5]
**User Story:** As a project manager, I want every approval or rejection recorded with who, when and why, so that each corrective action has a traceable human decision.
#### Acceptance Criteria
1. WHEN the user presses Approve or Reject on a Ticket in Ready for review, THE Deviation_Board SHALL record the Decision_Record (decision, decider name, timestamp in America/La_Paz, optional comment) and move the Ticket to Approved or Rejected.
2. THE decider name SHALL be the display name of the Session_Profile, or "Frankenstein Fiscal" when the visitor is Guest or has no profile (the rule of Requirement 43.2). THE name SHALL NOT be sent to the LLM_Client.
3. THE user SHALL be able to send a Rejected Ticket back to Detected. THE earlier Decision_Record SHALL stay in the decision log (append-only); a new decision adds a new entry.
4. AN Approved Ticket SHALL be final. THE Deviation_Board SHALL NOT offer Approve or Reject on a Ticket outside Ready for review.
5. THE decision log SHALL list, per entry: ticket id, title, Proposed_Action, decision, decider, timestamp, comment and text source. IT SHALL be shown in the page and SHALL never change a number of the Ticket.
### Requirement 60: Session scope and integration into the app [Tier 3, Block 5]
**User Story:** As a visitor of the public demo, I want the board to work like the other pages without storing anything, so that I can try it freely.
#### Acceptance Criteria
1. THE board state (Tickets, assignees, analyses, decisions and the decision log) SHALL live in `st.session_state` for the current session only. Out of scope: drag and drop, multiple users, database persistence. Reloading the portfolio (demo load or upload) SHALL regenerate the Tickets and clear the decisions.
2. THE page SHALL be at `app/pages/9_Deviation_Board.py` (page key `deviation_board`), with logic only in `src/deviation_board.py` and `src/board_data.py` and no business logic in the page (steering: structure).
3. THE page SHALL be in English and Spanish through `src/i18n.py` (menu label "Deviation Board" / "Tablero de Desviaciones"), use colors only from `app/theme.py`, keep the existing mascot (with a tip for this page) and the Tech_Badge (Requirement 37.5), and have an empty state with light humor that says what to do next (load the demo or upload a project).
4. THE page SHALL appear in the navigation menu, as a module card on the Welcome page, as a Part of The Stitches page, and as step 5 of the Guided_Tour (the tour has five steps; its sentence has at most 140 characters in both languages).
5. EVERY screen SHALL work end to end with the demo portfolio and without credentials (cached or Template source).
### Requirement 61: Decision log in the export [Tier 3, Block 5, OPTIONAL]
**User Story:** As an auditor, I want the board decisions in the exported report, so that the report shows who approved which action.
#### Acceptance Criteria
1. WHERE the Block 2 export is used, THE export SHOULD include the decision log of Requirement 59.5 for the project of the report, as a "Decisions" sheet in the Excel file and a "Decisions" section in the Word, Markdown and HTML files, after the existing sections.
2. WHEN the log is empty, THE export SHALL omit the section and SHALL fail in no format.
3. THE values SHALL be the recorded values, in the language of the report, and the Traceability_Block (Requirement 43) SHALL stay unchanged.

### Requirement 62: UX polish pass [Tier 3, Block 6]
**User Story:** As a first-time visitor on a laptop or a phone, I want to know where I am, load the demo in one click, read every card and find the guide, so that nothing is cut, overlapped or hidden below the fold.
#### Acceptance Criteria
1. THE Welcome page SHALL show either "Demo portfolio loaded (N projects, data date D)" or a "Load demo portfolio" button. "Start demo" SHALL load the demo when it is not loaded and then open the Dashboard.
2. EVERY page SHALL show a top bar that stays fixed while scrolling with the page name, the portfolio status (loaded with project count, or not loaded) and the data date. THE bar SHALL NOT cover content, SHALL work in English and Spanish and SHALL wrap on a narrow screen.
3. THE "Details" button of a Deviation_Board card SHALL open the ticket in an `st.dialog` with the evidence, Proposed_Action, rationale, text source and, for Ready for review, the Approve and Reject buttons. No detail panel SHALL be drawn below the board.
4. EACH board column SHALL show at most 8 tickets, most severe first, with a "Show more" button, and SHALL keep the full count in its heading. Card buttons SHALL be stacked at full width with short labels in both languages, and long titles SHALL wrap.
5. TEXT SHALL wrap in both languages on a laptop and on a phone. THE Dashboard project card SHALL keep a visible gap between the CPI / SPI / EAC values and its button. THE selector option "All" SHALL read "Todos" in Spanish, and no English string SHALL remain in the Spanish view.
6. THE app SHALL have a "User Guide" page (`app/pages/10_User_Guide.py`, page key `user_guide`) in English and Spanish that explains step by step how to use each page and links to the EVM Guide for the formulas. THE same content SHALL be in `docs/user-guide.md`, linked from the README.
7. THE footer of every page SHALL read "Built with Kiro by Montserrat Barba Cardozo" (Spanish: "Hecho con Kiro por Montserrat Barba Cardozo"), keep the license name and link to the User Guide and to the GitHub repository.
