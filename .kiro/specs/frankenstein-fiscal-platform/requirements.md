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

**Governing rules.** Steering files in `.kiro/steering` take precedence over this document. The LLM never computes numbers and never sets progress or cost values. Only synthetic data is allowed in the repository. All monetary amounts are in USD. The LLM provider is Amazon Bedrock, reached only through the provider-agnostic interface in `src/llm.py`.

**Confirmed assumptions** (confirmed in review):

- A1 (confirmed). PV is linear: for each package, PV = budget × fraction of the planned start-to-finish interval elapsed at the status date, limited to the range 0 to 1.
- A2 (confirmed). The status date is configurable. The demo portfolio uses the fixed status date 2026-11-30, stored with the dataset so results are reproducible.
- A3 (confirmed). AC is the sum of CBS item amounts. Items in the "unmatched" band count in project-level AC but in no package-level AC.
- A4 (confirmed). A CBS item manually reassigned by the user counts as matched to the chosen package.
- A5 (confirmed). The state rule uses min(CPI, SPI); if only one of the two is defined, that value is used. If neither is defined, the state is "Undetermined".
- A6 (confirmed). The site report week is the 7-day period ending on the status date.

**Constraints from the steering files.** The Streamlit Community Cloud memory limit (about 1 GB RAM) drives Requirement 19. The demo portfolio ships with precomputed embeddings, matches and LLM outputs.

## Glossary

- **Platform**: The Frankenstein Fiscal Streamlit multipage web application.
- **Data_Store**: The private in-memory SQLite database of one Session, used by all modules within that Session. No Data_Store is shared between Sessions.
- **Session**: One Streamlit user session, identified by a session id.
- **Session_Registry**: The component in `src/db.py` that maps each session id to its Data_Store and enforces MAX_SESSIONS and SESSION_TTL_SECONDS.
- **MAX_SESSIONS**: The maximum number of Data_Stores held at one time (default 20), set in the Threshold_Config.
- **SESSION_TTL_SECONDS**: The idle time after which a Data_Store is evicted (default 1800), set in the Threshold_Config.
- **WBS**: Work Breakdown Structure; the list of work packages of a project.
- **Work_Package**: One WBS row with code, name, budget, planned start, planned finish and physical percent complete.
- **CBS**: Cost Breakdown Structure; the list of cost items of a project.
- **Cost_Item**: One CBS row with description, amount and project id.
- **WBS_File**: A CSV or Excel file that contains Work_Packages in the fixed WBS schema.
- **CBS_File**: A CSV or Excel file that contains Cost_Items in the fixed CBS schema.
- **Schema_Validator**: The component that checks uploaded files against the fixed schemas.
- **File_Parser**: The component that reads a WBS_File or CBS_File into records.
- **File_Printer**: The component that writes records back into a file in the fixed schema.
- **Demo_Portfolio**: The bundled synthetic portfolio of 10 projects.
- **Dataset_Generator**: The script `scripts/generate_synthetic.py` that creates the Demo_Portfolio data files. The Dataset_Generator does not create photos.
- **Currency**: United States dollars (USD), the single currency of every monetary amount in the Platform.
- **Demo_Photo**: A free-license stock image or AI-generated image that the project owner adds manually to `data/photos/`.
- **Photo_Metadata_File**: The file `data/photos/metadata.json` that records, for each Demo_Photo, its source, license, AI-generated flag, linked project, linked Work_Package, visible progress (the human expert ground-truth estimate), reported progress (the synthetic contractor report) and a description.
- **Embedding_Model**: The small multilingual sentence-transformers model (`paraphrase-multilingual-MiniLM-L12-v2`) that runs on CPU only.
- **Embedding_Cache**: The precomputed Demo_Portfolio embeddings and matches stored in `data/synthetic/cache/`.
- **Memory_Limit**: The approximately 1 GB RAM available to the Platform on Streamlit Community Cloud.
- **Matcher**: The component that assigns each Cost_Item to a Work_Package using Embedding_Model sentence embeddings and cosine similarity, or reads the Embedding_Cache for Demo_Portfolio projects.
- **Match_Score**: The cosine similarity, from 0 to 1, between a Cost_Item and its top-1 Work_Package.
- **Confidence_Band**: One of High (score ≥ 0.80), Review (0.60 ≤ score < 0.80), or Unmatched (score < 0.60).
- **EVM_Engine**: The set of pure Python functions in `src/evm.py` that compute metrics and states.
- **BAC**: Budget at completion; the sum of Work_Package budgets.
- **PV**: Planned value at the status date.
- **EV**: Earned value; the sum over packages of budget × physical percent complete.
- **AC**: Actual cost; the sum of matched Cost_Item amounts.
- **CV, SV, CPI, SPI, EAC, ETC, VAC, TCPI**: EVM metrics defined as in `.kiro/steering/domain-oilgas-evm.md`.
- **Undefined_Metric**: A metric whose denominator is zero; displayed as "n/d".
- **Project_State**: One of Alive, Zombie, Flatline, or Undetermined.
- **Threshold_Config**: The single configuration (`src/config.py`) that holds state thresholds, band limits, discrepancy margin and model names.
- **Status_Date**: The date at which PV is evaluated. The Demo_Portfolio Status_Date is 2026-11-30.
- **Dashboard**: The portfolio view on `Home.py` with KPI cards per Project_State and a project list.
- **Severity_Order**: The ordering Flatline, then Zombie, then Alive, then Undetermined; within a state, lower min(CPI, SPI) first.
- **Project_Detail_View**: The per-project view with metrics, package table and diagnosis.
- **LLM_Client**: The provider-agnostic wrapper in `src/llm.py` that exposes `generate_text` and `analyze_image`.
- **Bedrock_Provider**: The Amazon Bedrock implementation behind the LLM_Client; the provider and model identifiers are set in the Threshold_Config.
- **LLM_Credentials**: The AWS access key id, secret access key and region of an IAM user whose policy allows only `bedrock:InvokeModel`. LLM_Credentials come only from environment variables or Streamlit secrets.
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
- **Fiscal_Fantasma**: The ghost guide that explains each page in one line.
- **i18n_Dictionary**: The dictionary of UI strings in English (en) and Spanish (es).
- **Session_Rate_Limit**: The maximum number of live LLM calls per user session, set in Threshold_Config.

## Requirements

## Tier 1: Priority (modules 1, 2, 3 and supporting needs)

### Requirement 1: Upload WBS and CBS files [Tier 1]

**User Story:** As a project control engineer, I want to upload a WBS schedule and a CBS cost file with a fixed schema, so that my project is loaded into the Platform without manual data entry.

#### Acceptance Criteria

1. THE Platform SHALL accept WBS_Files and CBS_Files in CSV and Excel (.xlsx) formats.
2. THE Schema_Validator SHALL require these WBS columns: `project_id`, `wbs_code`, `wbs_name`, `budget`, `planned_start`, `planned_finish`, `percent_complete`.
3. THE Schema_Validator SHALL require these CBS columns: `project_id`, `description`, `amount`.
4. WHEN a file is uploaded, THE Schema_Validator SHALL validate column names, data types, and value ranges before any record is stored.
5. THE Schema_Validator SHALL accept `percent_complete` values from 0 to 100 and `budget` and `amount` values greater than or equal to 0, and SHALL interpret `budget` and `amount` as USD.
6. IF a WBS row has a `planned_finish` earlier than its `planned_start`, THEN THE Schema_Validator SHALL reject the file and list the row number and the reason.
7. IF a required column is missing, a value has the wrong type, or a value is out of range, THEN THE Schema_Validator SHALL reject the file and list each error with its row number, column name and expected format.
8. IF a CBS_File contains a `project_id` that does not exist in the stored or uploaded WBS data, THEN THE Schema_Validator SHALL report the unknown `project_id` values and reject the file.
9. WHEN a file passes validation, THE File_Parser SHALL store its records in the Data_Store.
10. THE File_Printer SHALL write stored WBS and CBS records into CSV files that follow the fixed schema.
11. FOR ALL valid sets of WBS or CBS records, parsing, then printing, then parsing SHALL produce records equivalent to the original (round-trip property).
12. IF an uploaded file is not CSV or .xlsx, THEN THE Platform SHALL display a message that names the accepted formats and tells the user to export the file again.
13. THE Platform SHALL display on the upload page the text "All amounts in USD" next to the file schema description.

### Requirement 2: Load the demo portfolio in one click [Tier 1]

**User Story:** As a judge, I want to load the bundled demo portfolio with one click, so that I can explore the Platform without preparing files.

#### Acceptance Criteria

1. THE Platform SHALL display a single "Load demo portfolio" action on the upload page.
2. WHEN the user activates the "Load demo portfolio" action, THE Platform SHALL copy the 10 Demo_Portfolio projects from `data/synthetic/` into the Data_Store of the current Session.
3. WHEN the Demo_Portfolio is loaded, THE Platform SHALL load the Demo_Portfolio matches from the Embedding_Cache without loading the Embedding_Model.
4. WHEN the Demo_Portfolio is loaded, THE Platform SHALL activate Demo_Mode for Demo_Portfolio projects.
5. IF the Demo_Portfolio is already loaded in the current Session, THEN THE Platform SHALL replace the Demo_Portfolio records in the Data_Store of that Session with the bundled originals and keep the records of non-demo projects in that Data_Store.
6. IF the files in `data/synthetic/` are missing, THEN THE Platform SHALL display a message that tells the user to run `python scripts/generate_synthetic.py`.
7. WHEN the Demo_Portfolio is loaded, THE Platform SHALL set the Status_Date to the value stored with the dataset (2026-11-30).
8. IF the Demo_Photo or its Photo_Metadata_File entry is missing, THEN THE Platform SHALL load the rest of the Demo_Portfolio and display a message that tells the user to add the photo to `data/photos/` and list it in the Photo_Metadata_File.

### Requirement 3: Generate the synthetic demo dataset [Tier 1]

**User Story:** As the project owner, I want a script that generates the synthetic demo dataset, so that the repository contains only synthetic data and the demo is reproducible.

#### Acceptance Criteria

1. WHEN the Dataset_Generator runs, THE Dataset_Generator SHALL create WBS_Files and CBS_Files for 10 projects in `data/synthetic/`.
2. THE Dataset_Generator SHALL create projects of these types: pipelines, flowlines, compressor plants, and separation batteries, with at least one project of each type.
3. THE Dataset_Generator SHALL write Cost_Item descriptions in Spanish that include field abbreviations such as "Sold.", "Mov.", "Inst." and "Tub.".
4. THE Dataset_Generator SHALL produce a portfolio in which, at the Status_Date of 2026-11-30, at least 2 projects are classified Flatline, at least 3 projects are classified Zombie, and at least 1 project is classified Alive, using the Threshold_Config values.
5. THE Dataset_Generator SHALL produce a fixed output for a given random seed.
6. THE Dataset_Generator SHALL include in each CBS_File a ground-truth column or companion file that maps each Cost_Item to its intended Work_Package, for use in matching tests.
7. WHEN the Dataset_Generator runs, THE Dataset_Generator SHALL read the Photo_Metadata_File and set the `percent_complete` of each photo-linked Work_Package to the `reported_progress` of its Photo_Metadata_File entry, unchanged, using the project ids P01 to P10 so that P01, P03, P05 and P07 match the Photo_Metadata_File entries.
8. THE Photo_Metadata_File SHALL record for each Demo_Photo the file name, the source, the license, an AI-generated flag, the linked project id, the linked `wbs_code`, the `visible_progress` from 0 to 100 as the human expert ground-truth estimate, the `reported_progress` from 0 to 100 as the synthetic contractor report, and a description.
9. THE repository SHALL contain at least one Demo_Photo in `data/photos/`, added manually as a free-license stock image or an AI-generated image, and labeled in the Photo_Metadata_File.
10. IF the Photo_Metadata_File is missing or has no entry with a linked project and `wbs_code`, THEN THE Dataset_Generator SHALL stop with a message that names the missing metadata and tells the owner to add it.
11. THE Dataset_Generator SHALL write the Status_Date 2026-11-30 into the dataset.
12. THE Dataset_Generator SHALL write all `budget` and `amount` values in USD and SHALL record the Currency "USD" in the dataset.
13. THE Dataset_Generator SHALL contain only synthetic data and no real company names, amounts or identifiers.
14. THE Dataset_Generator SHALL write the Embedding_Cache for the Demo_Portfolio, as specified in Requirement 19.

### Requirement 4: Match Cost_Items to Work_Packages automatically [Tier 1]

**User Story:** As a project control engineer, I want each cost item matched to its WBS package right after upload, so that actual cost is assigned to the correct package without manual work.

#### Acceptance Criteria

1. WHEN a project upload or demo load completes, THE Matcher SHALL match every Cost_Item of that project to a Work_Package of the same project without user action.
2. THE Matcher SHALL compute the Match_Score as the cosine similarity between multilingual sentence embeddings of the Cost_Item description and the Work_Package name.
3. THE Matcher SHALL return the top-1 Work_Package and its Match_Score for every Cost_Item.
4. THE Matcher SHALL store the Work_Package code, Match_Score and Confidence_Band for each Cost_Item in the Data_Store.
5. THE Matcher SHALL produce one match record for every Cost_Item, so that the number of match records equals the number of Cost_Items.
6. WHILE matching runs, THE Platform SHALL display a progress indicator on the upload page.
7. WHEN matching completes, THE Platform SHALL display the count of Cost_Items in each Confidence_Band.
8. IF the embedding model cannot be loaded, THEN THE Platform SHALL keep the uploaded data, mark the matching as pending, and display a message that tells the user to retry matching from the Match page.
9. IF a project has no Work_Packages, THEN THE Matcher SHALL mark all its Cost_Items as Unmatched and THE Platform SHALL display a message that tells the user to upload a WBS_File for that project.
10. THE Matcher SHALL match the Demo_Portfolio Cost_Items to their ground-truth Work_Packages with an accuracy of at least 85 percent on the High and Review bands combined.
11. WHILE a project belongs to the Demo_Portfolio, THE Matcher SHALL read its matches from the Embedding_Cache, as specified in Requirement 19.

### Requirement 5: Assign Confidence_Bands [Tier 1]

**User Story:** As a project control engineer, I want each match labeled with a confidence band, so that I know which matches to trust and which to review.

#### Acceptance Criteria

1. WHEN the Match_Score is greater than or equal to 0.80, THE Matcher SHALL assign the High band.
2. WHEN the Match_Score is greater than or equal to 0.60 and less than 0.80, THE Matcher SHALL assign the Review band.
3. WHEN the Match_Score is less than 0.60, THE Matcher SHALL assign the Unmatched band.
4. THE Matcher SHALL read the band limits from the Threshold_Config.
5. THE Platform SHALL display each Cost_Item with its description, assigned Work_Package, Match_Score and Confidence_Band on the Match page.
6. THE Platform SHALL allow the user to filter the Match page by Confidence_Band and by project.
7. THE Platform SHALL include Unmatched Cost_Items in project-level AC and display them in a visible list.

### Requirement 6: Reassign low-confidence matches [Tier 1]

**User Story:** As a project control engineer, I want to reassign low-confidence cost items to the right package, so that the EVM metrics use correct actual costs.

#### Acceptance Criteria

1. THE Platform SHALL allow the user to select a different Work_Package of the same project for any Cost_Item in the Review or Unmatched band.
2. WHEN the user confirms a reassignment, THE Platform SHALL store the new Work_Package and mark the match as manually assigned.
3. WHEN the user confirms a reassignment, THE Platform SHALL recompute the EVM metrics and Project_State of the affected project.
4. THE Platform SHALL keep a manually assigned match unchanged when matching is re-run for the project.
5. WHEN a Cost_Item is manually assigned, THE Platform SHALL display it as manually assigned and exclude it from the Unmatched list.
6. IF the user selects a Work_Package that belongs to a different project, THEN THE Platform SHALL reject the reassignment and display a message that tells the user to pick a package of the same project.

### Requirement 7: Compute EVM metrics [Tier 1]

**User Story:** As a project control engineer, I want EVM metrics per project and per package, so that I can measure cost and schedule performance.

#### Acceptance Criteria

1. THE EVM_Engine SHALL compute BAC, PV, EV, AC, CV, SV, CPI, SPI, EAC, ETC, VAC and TCPI for each project.
2. THE EVM_Engine SHALL compute the same metrics for each Work_Package, using the matched AC of that package.
3. THE EVM_Engine SHALL compute CV as EV minus AC, SV as EV minus PV, CPI as EV divided by AC, and SPI as EV divided by PV.
4. THE EVM_Engine SHALL compute EAC as BAC divided by CPI, ETC as EAC minus AC, VAC as BAC minus EAC, and TCPI as (BAC minus EV) divided by (BAC minus AC).
5. THE EVM_Engine SHALL compute EV as the sum over Work_Packages of budget multiplied by percent complete divided by 100.
6. THE EVM_Engine SHALL compute PV per Work_Package as budget multiplied by the elapsed fraction of the planned interval at the Status_Date, limited to the range 0 to 1 (assumption A1).
7. THE EVM_Engine SHALL be implemented as pure, typed functions with no file, database or network access.
8. THE EVM_Engine SHALL have unit tests with hand-computed expected values for every metric.
9. FOR ALL valid inputs, THE EVM_Engine SHALL satisfy CV equal to EV minus AC, SV equal to EV minus PV, and VAC equal to BAC minus EAC (invariant properties).
10. FOR ALL valid inputs, THE EVM_Engine SHALL return project-level EV equal to the sum of package-level EV values (invariant property).
11. FOR ALL valid inputs with percent complete of 100 in every package, THE EVM_Engine SHALL return EV equal to BAC.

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

1. WHEN min(CPI, SPI) is greater than or equal to 0.95 and the EAC is less than or equal to 1.15 times BAC, THE EVM_Engine SHALL classify the project as Alive.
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

**User Story:** As a project manager, I want a portfolio dashboard with a KPI card per state and projects sorted by severity, so that I can find the most critical projects at once.

#### Acceptance Criteria

1. THE Dashboard SHALL display one KPI card for each of Alive, Zombie and Flatline, showing the count of projects in that state.
2. THE Dashboard SHALL list all projects in Severity_Order.
3. THE Dashboard SHALL display for each listed project: name, type, Project_State, CPI, SPI, EAC and BAC.
4. WHEN the user selects a project in the list, THE Platform SHALL open the Project_Detail_View for that project.
5. WHEN a Progress_Report, a reassignment or an upload in a Session changes project data, THE Dashboard of that Session SHALL show updated metrics on its next render and SHALL show no change made in any other Session.
6. IF the Data_Store contains no projects, THEN THE Dashboard SHALL display a message that tells the user to load the demo portfolio or upload files, with a link to the upload page.
7. THE Dashboard SHALL display the Status_Date used for the metrics.
8. THE Dashboard SHALL display every monetary amount (EAC and BAC) in USD with the label "USD".

### Requirement 11: Project_Detail_View [Tier 1]

**User Story:** As a project control engineer, I want a detail view per project with metrics by package, so that I can see which package drives the variance.

#### Acceptance Criteria

1. THE Project_Detail_View SHALL display the project-level metrics BAC, PV, EV, AC, CV, SV, CPI, SPI, EAC, ETC, VAC and TCPI.
2. THE Project_Detail_View SHALL display a table of Work_Packages with budget, percent complete, PV, EV, AC, CPI and SPI.
3. THE Project_Detail_View SHALL identify the Work_Package with the largest absolute cost variance (CV) as the main variance driver.
4. THE Project_Detail_View SHALL display project-level AC split into the matched amount and the Unmatched amount.
5. THE Project_Detail_View SHALL display at least one Plotly chart that compares PV, EV and AC for the project.
6. THE Project_Detail_View SHALL display the project diagnosis defined in Requirement 12.
7. THE Project_Detail_View SHALL display every monetary amount in USD with the label "USD", including the Plotly chart axis.

### Requirement 12: LLM diagnosis that quotes only computed numbers [Tier 1]

**User Story:** As a project manager, I want a short diagnosis for each project, so that I understand why the project has its state and what to do next.

#### Acceptance Criteria

1. WHEN the user opens the Project_Detail_View of a project outside Demo_Mode, THE Diagnosis_Generator SHALL produce one paragraph of diagnosis through the LLM_Client, which calls the Bedrock_Provider.
2. THE Diagnosis_Generator SHALL pass to the LLM_Client the Project_State, CPI, SPI, EAC, BAC (in USD), the main variance driver package, and any photo Discrepancy, all computed by Python.
3. THE Diagnosis_Generator SHALL instruct the LLM_Client to quote only the numbers provided and to end with one concrete recommended action.
4. THE Diagnosis_Generator SHALL produce the diagnosis in the UI language selected by the user (Spanish or English).
5. WHEN the LLM_Client returns text, THE Diagnosis_Validator SHALL check that every monetary amount, percentage and EVM index (CPI, SPI, TCPI) in the text equals a value of the same kind in the input context after rounding to the displayed precision, and SHALL accept any number that appears in the WBS codes, package names or cost descriptions passed in the input context.
6. IF the Diagnosis_Validator finds a monetary amount, percentage or EVM index (CPI, SPI, TCPI) that is not in the input context, THEN THE Diagnosis_Generator SHALL discard the text, retry once, and if the retry also fails, display a template-based diagnosis built only from the computed values.
7. IF the LLM_Client call fails or times out, THEN THE Platform SHALL display the template-based diagnosis and a message that tells the user to press "Regenerate" later.
8. WHEN the user presses "Regenerate", THE Diagnosis_Generator SHALL create a new diagnosis through the LLM_Client, subject to the Session_Rate_Limit.
9. THE Diagnosis_Generator SHALL not change any progress, cost or metric value stored in the Data_Store.
10. THE LLM_Client SHALL expose the two operations `generate_text` and `analyze_image`, and the Diagnosis_Generator SHALL call the LLM_Client only through these operations.
11. THE LLM_Client SHALL read the provider name and model identifiers from the Threshold_Config, so that a change of provider requires a configuration change only.

### Requirement 13: Demo mode and live-call protection [Tier 1]

**User Story:** As a judge, I want the demo portfolio to use precomputed LLM outputs, so that I can explore the Platform without live API calls.

#### Acceptance Criteria

1. THE Dataset_Generator or a companion script SHALL create the Output_Cache with a diagnosis, in Spanish and English, for each of the 10 Demo_Portfolio projects.
2. WHILE Demo_Mode is active for a project, THE Platform SHALL read the diagnosis from the Output_Cache and make no live LLM call for that project.
3. WHEN the user uploads their own files, THE Platform SHALL treat the uploaded projects as outside Demo_Mode and use live LLM calls.
4. WHEN the user presses "Regenerate", THE Platform SHALL make a live LLM call for the selected item.
5. WHEN a session reaches the Session_Rate_Limit, THE Platform SHALL stop live LLM calls for that session and display a message that tells the user to continue with the cached demo content or to start a new session.
6. IF an Output_Cache entry is missing for a Demo_Portfolio item, THEN THE Platform SHALL display the template-based output and a message that tells the user to run the cache generation script.
7. WHILE Demo_Mode is active and the Output_Cache and the Embedding_Cache are complete, THE Platform SHALL operate all Tier 1 pages without LLM_Credentials and without any call to the Bedrock_Provider.
8. THE Platform SHALL label cached content with "Precomputed demo output".

### Requirement 14: Shared SQLite Data_Store [Tier 1]

**User Story:** As a project control engineer, I want all modules to share one data store, so that a change in one module appears in the others.

#### Acceptance Criteria

1. THE Data_Store SHALL hold the projects, Work_Packages, Cost_Items, matches, Progress_Reports and photo metadata of one Session in one private in-memory SQLite database keyed by the session id.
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

1. THE Platform SHALL apply a dark Halloween theme defined in `.streamlit/config.toml` and custom CSS.
2. THE Fiscal_Fantasma SHALL display a one-line explanation of the current page at the top of each page.
3. THE Platform SHALL use the colors and labels Alive, Zombie and Flatline consistently for Project_State on every page.
4. THE Platform SHALL display the UI in English by default.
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

1. THE LLM_Client SHALL read the LLM_Credentials (`AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_REGION`) only from environment variables or from Streamlit secrets.
2. THE Platform SHALL contain no LLM_Credentials in source code, logs, committed files or the user interface.
3. THE Platform SHALL provide `.env.example` with placeholder values for the LLM_Credentials and exclude `.env` and `.streamlit/secrets.toml` from version control.
4. IF the LLM_Credentials are missing and a live LLM call is requested, THEN THE Platform SHALL display a message that tells the user to set the credentials in the environment or in Streamlit secrets, or to use the demo portfolio.
5. THE Platform SHALL read thresholds, band limits, the discrepancy margin, the rate limit, the LLM provider name and the model names from the Threshold_Config.
6. THE project documentation SHALL state that the LLM_Credentials belong to an IAM user whose policy allows only the action `bedrock:InvokeModel`.
7. IF a Bedrock_Provider call returns an authorization error, THEN THE Platform SHALL display a message that tells the user to check the credentials and the IAM permission, without displaying the credential values or the raw error text.
8. WHILE Demo_Mode is active for a project, THE Platform SHALL make no call to the Bedrock_Provider for that project.
9. THE repository SHALL contain only synthetic data.
10. THE Platform SHALL not store absolute local file paths in committed files or in the Data_Store.

### Requirement 17: Automated tests [Tier 1]

**User Story:** As the project owner, I want unit and property-based tests, so that the calculations and classifications are verified.

#### Acceptance Criteria

1. THE repository SHALL contain pytest unit tests for every EVM_Engine function.
2. THE repository SHALL contain Hypothesis property-based tests for the EVM_Engine invariants in Requirements 7 and 8.
3. THE repository SHALL contain Hypothesis property-based tests for Project_State classification in Requirement 9.
4. THE repository SHALL contain a Hypothesis round-trip test for the File_Parser and File_Printer in Requirement 1.
5. THE repository SHALL contain unit tests for the Confidence_Band limits (0.60 and 0.80) in Requirement 5.
6. THE repository SHALL contain unit tests for the Schema_Validator that cover each error type in Requirement 1.
7. THE repository SHALL contain a test that checks the Dataset_Generator output against the counts in Requirement 3 (10 projects, at least 2 Flatline, at least 3 Zombie).
8. THE repository SHALL contain a test for the Diagnosis_Validator in Requirement 12 with one passing text and one failing text, where the failing text contains a monetary amount, percentage or EVM index (CPI, SPI, TCPI) that is not in the input context, and the passing text contains a WBS code, kilometers or a pipe size that the Diagnosis_Validator does not check.
9. WHEN the command `pytest -q` runs, THE test suite SHALL run without live LLM calls, without LLM_Credentials and without network access.
10. THE repository SHALL contain a test that loads the Demo_Portfolio and asserts that the Embedding_Model is not loaded (Requirement 19).
11. THE repository SHALL contain a test that checks that the Embedding_Cache has one match record for every Demo_Portfolio Cost_Item (Requirement 19).
12. THE repository SHALL contain a test that checks that the Dataset_Generator sets the `percent_complete` of each Demo_Photo-linked Work_Package equal to the `reported_progress` in the Photo_Metadata_File, without requiring a Discrepancy for every photo (Requirement 3).
13. THE repository SHALL contain a session-isolation test that applies writes (upload, demo load, reassignment, Progress_Report) in one Session and asserts that the Data_Store of a second Session, the Embedding_Cache and the Output_Cache stay unchanged (Requirement 14).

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

1. THE Dataset_Generator or a companion script SHALL write the Embedding_Cache to `data/synthetic/cache/`, containing the embeddings and the match records (Work_Package code, Match_Score and Confidence_Band) of every Demo_Portfolio Cost_Item.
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

## Tier 2: After Tier 1 works end to end (modules 4, 5 and 6)

### Requirement 20: Visual inspection of field photos [Tier 2]

**User Story:** As a project control engineer, I want field photos analyzed against reported progress, so that I can detect overstated progress.

#### Acceptance Criteria

1. THE Platform SHALL allow the user to select a photo and a linked Work_Package on the inspection page.
2. WHEN the user submits a photo for analysis outside Demo_Mode, THE Vision_Analyzer SHALL send the photo through the `analyze_image` operation of the LLM_Client (Bedrock_Provider) and return a description of visible progress and a Visible_Progress estimate from 0 to 100.
3. THE Vision_Analyzer SHALL store the description, the Visible_Progress and the linked photo metadata in the Data_Store.
4. WHEN the Visible_Progress is more than 15 percentage points below the reported percent complete of the linked Work_Package, THE Platform SHALL flag a Discrepancy.
5. WHEN the Visible_Progress is 15 or fewer percentage points below the reported percent complete, or above it, THE Platform SHALL not flag a Discrepancy.
6. THE Platform SHALL read the 15-point margin from the Threshold_Config.
7. THE Platform SHALL display a Discrepancy with the reported percent, the Visible_Progress and the difference.
8. THE Platform SHALL present photo results as evidence and SHALL not change the reported percent complete or any cost value.
9. WHILE Demo_Mode is active for the project of the demo photo, THE Platform SHALL show the photo check result from the Output_Cache.
10. IF the LLM_Client call fails or the photo format is unsupported, THEN THE Platform SHALL keep the photo stored and display a message that tells the user to retry or to upload a JPG or PNG file.
11. IF the Visible_Progress returned by the LLM_Client is outside 0 to 100 or missing, THEN THE Vision_Analyzer SHALL discard the result and display a message that tells the user to retry.
12. THE Output_Cache SHALL contain, for each Demo_Photo listed in the Photo_Metadata_File, a photo check that stores the real output of the Bedrock vision model run on that photo, with the model id recorded as provenance, and never a value copied from the Photo_Metadata_File. THE Platform SHALL show the AI Visible_Progress next to the human ground-truth `visible_progress` from the Photo_Metadata_File, and SHALL compute the Discrepancy from the AI Visible_Progress against the reported percent complete (Requirement 3).
13. FOR ALL pairs of reported percent and Visible_Progress from 0 to 100, THE Platform SHALL flag a Discrepancy if and only if reported minus Visible_Progress is greater than 15 (property of the discrepancy rule).
14. THE cache generation script SHALL call the real Bedrock vision model for each Demo_Photo, SHALL record the model id with each cached photo check, and SHALL not use the `visible_progress` of the Photo_Metadata_File as the cached value (integrity rule).
15. THE Platform SHALL label every demo photo check shown in the UI with the text "Synthetic demo scenario".

### Requirement 21: Progress report form [Tier 2]

**User Story:** As a field inspector, I want a mobile-friendly form to report progress, so that I can update a package from the site.

#### Acceptance Criteria

1. THE Platform SHALL provide a form with the fields date, project, Work_Package, percent complete (0 to 100), comment and an optional photo.
2. THE Platform SHALL display the form in a single-column layout that is usable at a screen width of 360 pixels.
3. WHEN the user selects a project, THE Platform SHALL list only the Work_Packages of that project.
4. WHEN the user saves a valid form, THE Platform SHALL store a Progress_Report in the Data_Store.
5. WHEN a Progress_Report is saved, THE Platform SHALL update the percent complete of the selected Work_Package.
6. WHEN a Progress_Report is saved, THE EVM_Engine SHALL recompute the metrics and Project_State of the project.
7. WHEN a Progress_Report with a photo is saved, THE Vision_Analyzer SHALL run the photo check for the Work_Package and THE Platform SHALL store the result with the report.
8. IF the reported percent is lower than the current percent of the Work_Package and the comment is empty, THEN THE Platform SHALL reject the save and display a message that tells the user to add a comment that explains the decrease.
9. IF a required field is empty or the percent is outside 0 to 100, THEN THE Platform SHALL reject the save and name the field to correct.
10. IF the photo check fails after the report is saved, THEN THE Platform SHALL keep the report, mark the photo check as pending, and display a message that tells the user to retry the check.
11. AFTER a save, THE Platform SHALL display the new Project_State and the photo check result (if any).

### Requirement 22: Report history [Tier 2]

**User Story:** As a project control engineer, I want the full history of progress reports, so that I can audit who reported what and when.

#### Acceptance Criteria

1. THE Data_Store of a Session SHALL keep every Progress_Report saved in that Session as a separate record, and THE Platform SHALL not show those Progress_Reports in any other Session.
2. WHEN a new Progress_Report is saved for a Work_Package in a Session, THE Data_Store of that Session SHALL keep all earlier Progress_Reports of that Session for that Work_Package unchanged.
3. THE Platform SHALL display the Report_History filtered by project and Work_Package, ordered by report date, newest first.
4. THE Platform SHALL display for each history entry the date, project, Work_Package, percent complete, comment, and the photo check result when one exists.
5. THE Platform SHALL provide no action that edits or deletes a Progress_Report.
6. FOR ALL sequences of N saved Progress_Reports, THE Report_History SHALL contain N entries (invariant property).

### Requirement 23: Weekly Site_Report generation [Tier 2]

**User Story:** As a project manager, I want a structured weekly site report per project, so that I can share a clear status without writing it by hand.

#### Acceptance Criteria

1. WHEN the user requests a Site_Report for a project and period outside Demo_Mode, THE Platform SHALL generate the report through the LLM_Client.
2. THE Platform SHALL generate one Site_Report per project and period (assumption A6).
3. THE Site_Report SHALL contain these sections in this order: 1) Estado general, 2) Avance por paquete, 3) Hallazgos de inspección, 4) Partidas sin asignar, 5) Acciones recomendadas.
4. THE Site_Report SHALL show in section 1 the Project_State, CPI, SPI, EAC and BAC.
5. THE Site_Report SHALL show in section 2 the five Work_Packages with the largest absolute cost variance.
6. THE Site_Report SHALL list in section 3 each photo Discrepancy of the period, or state that none exist.
7. THE Site_Report SHALL list in section 4 the Unmatched Cost_Items of the project, or state that none exist.
8. THE Site_Report SHALL contain at most 3 recommended actions in section 5.
9. THE Platform SHALL pass all monetary amounts, percentages and EVM indices (CPI, SPI, TCPI) to the LLM_Client as computed values and SHALL apply the Diagnosis_Validator to the generated text, which checks only those three kinds of numbers and accepts any number that appears in the WBS codes, package names or cost descriptions passed in the context.
10. WHILE Demo_Mode is active, THE Platform SHALL display the Site_Report from the Output_Cache and add the footer "Generado con datos sintéticos".
11. IF the LLM_Client call fails or the Session_Rate_Limit is reached, THEN THE Platform SHALL display a template-based report built from computed values and a message that tells the user what to do next.
12. THE Platform SHALL display the generated Site_Report in the app.

### Requirement 24: Site_Report export [Tier 2]

**User Story:** As a project manager, I want to download the site report as Markdown and HTML, so that I can send it by email or archive it.

#### Acceptance Criteria

1. THE Platform SHALL provide a "Download Markdown" action for a displayed Site_Report.
2. THE Platform SHALL provide a "Download HTML" action for a displayed Site_Report.
3. THE Report_Exporter SHALL produce a Markdown file whose content equals the displayed report text.
4. THE Report_Exporter SHALL produce an HTML file that contains all sections and values of the Markdown file.
5. THE Report_Exporter SHALL name each file with the project id and the period.
6. FOR ALL valid Site_Report texts, converting the exported Markdown to HTML and extracting its text SHALL contain every section heading of the report (metamorphic property).
