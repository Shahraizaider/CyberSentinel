# CyberSentinel: changes and evidence

This record distinguishes implemented behavior, measured results and work that is
still pending. It describes real changes; it is not reconstructed Git history.
The initial repository import contains the application as a current snapshot;
it does not reconstruct earlier Git history.

## Step 11 Binary attack confusion matrix — 30 November 2026

- **Before:** the app displayed the four-class confusion matrix. Its actual-row
  and predicted-column orientation was valid, but it did not show the standard
  binary Attack-positive / BENIGN-negative TP, FN, FP and TN layout directly.
- **After:** React, the full dashboard and experiment PDF show a second binary
  matrix derived from the same model counts. The four-class matrix remains for
  class-specific errors; labels now distinguish the two views.
- **Meaning:** precision measures how many predicted attacks were attacks;
  recall measures how many actual attacks were detected. Attack groups Bot,
  DDoS and PortScan, while BENIGN is the negative class.
- **Evidence:** [Step 11](docs/IMPLEMENTATION-STEP-11.md). Tests check matrix
  orientation and metric counts. Three focused Python tests and 25 React tests
  passed; the production build and PDF page layout were checked. No training,
  test rescore or model change.

## Step 10 JSON input and Gemini explanations — 3 November 2026

- **Before:** scans accepted CSV only; interpreting a saved record required
  reading SHAP values directly. PDFs could be exported but not reviewed.
- **After:** JSON flows use the same validation and saved classifier. The React
  interface can request a Gemini explanation of selected record facts or a
  previewed text-PDF report, with explicit consent before sending evidence.
- **Boundary:** PDFs are summarized as documents. The LLM cannot retrain the
  model, replace predictions, or confirm attacks. Keys stay in private local
  settings or server environment variables.
- **Evidence and limits:** [Step 10](docs/IMPLEMENTATION-STEP-10.md). Provider
  responses are simulated in tests. The live key/model access check passed, but
  generation returned provider overload/timeouts. A 75-second timeout and visible
  overload errors now distinguish this failure; requests are not retried automatically.
  At that point, successful live explanations remained unverified. 95 Python
  tests passed.

### Follow-up — 29 November 2026

- A previous live PDF explanation read flattened table text as seven attacks;
  the report actually shows five attack predictions and seven benign flows.
- PDF extraction now retains table column positions and the React preview uses
  monospaced text to show that alignment. A regression exercises the generated
  scan report itself.
- Nine PDF/response tests, 25 React tests and the production build passed. The
  full Python rerun stalled in this environment. Network restrictions also
  prevented a live Gemini rerun after the extraction fix, so its interpretation
  remains to be verified.

## Step 9 Prepare Vercel hosting — 31 October 2026

- **Before:** the app expected one running server with local files; the Render
  deployment route stopped at a card requirement.
- **After:** a Vercel entry point and build configuration use the same saved
  model, private Blob storage and a hosted POST token shared between workers.
  Hosted CSV uploads are limited to 4 MB; local uploads remain 10 MB.
- **Checks:** 78 Python tests, 20 React tests, the production frontend build and
  a local Vercel-entry login/scan/SHAP/export/logout check passed. Cloud storage
  was simulated. The trained model hash is unchanged.
- **Remaining:** repository permission, provider setup, Linux build and actual
  HTTPS/private-storage verification. This is not yet a live deployment.

## Step 8 Local laptop traffic capture — 24 October 2026

The CSV scanner accepted extracted flow features, but the project had no path
from a short capture on the laptop to those features.

- **Before:** trying local traffic required an external extraction workflow.
- **After:** a timed Windows capture and offline converter produce the active
  model's required columns. The existing local scan and saved explanation APIs
  accept the output. Raw captures and packet metadata stay under `.private`.
- **Reason:** test the complete capture-to-prediction path with ordinary laptop
  traffic, while keeping extraction and prediction limits visible.
- **Checks:** seven conversion/workflow tests passed, including a known two-packet flow
  through the original Java calculations. A real local capture passed schema
  validation, saved-scan creation and record-explanation identity checks. The
  operational model hash is unchanged. The 28 October review also passed all 70
  Python tests, 19 React tests, the production build and local HTTP/export checks.
- **Limit:** IPv4 TCP/UDP only; unsupported packets and one-packet flows are
  omitted. This capture has no attack labels. No detection-accuracy improvement
  or confirmed attack is claimed. Installation on a second computer remains
  unverified. Capture-to-CSV now runs automatically; app upload stays manual.

The follow-up adds a dependency setup command, safe saved-adapter selection and
a conversion retry command. It fixes an old Java 8 runtime being selected ahead
of the JDK used to compile the bridge, and supplies project/PC/presentation guides.

See the [change review](docs/IMPLEMENTATION-STEP-08.md).

## Step 7 Saved-record inspection in React — 23 October 2026

CSV results showed a prediction and probability, but explaining an individual
record still required the original dashboard.

- **Before:** record IDs in the React results table were plain text.
- **After:** selecting an ID opens its saved RF/XGBoost predictions and a Tree
  SHAP explanation. Signed bars show the strongest contributions, and the total
  includes the remaining features. Closing returns focus to the selected ID.
- **Reason:** inspect why the model produced a prediction without leaving the
  CSV workflow or treating its probability as measured accuracy.
- **Correctness:** the explanation must match the scan, original record index,
  record ID, model run, classifier and prediction. Search, filtering, paging and
  scan changes clear the selection. Pending requests are cancelled on close or
  selection changes. XGBoost raw scores and RF percentage-point contributions
  keep their different units.
- **Checks:** production build, 19 frontend tests and all 70 Python tests passed.
  The in-app browser verified two different predictions, original record 27 on
  page 2, search reset, close/focus behavior and the layout at 461 pixels wide.
  No browser errors or page-wide overflow were observed.
- **Limit:** the browser used existing recorded demo rows and the active
  XGBoost model. RF formatting was checked by tests, not by changing the active
  classifier. No new traffic, training, accuracy result or deployment.

See the [change review and screenshots](docs/IMPLEMENTATION-STEP-07.md).

## Step 6 Experiment results in React — 23 October 2026

The research reports were useful, but inspecting their candidate and class
results still meant opening separate JSON files.

- **Before:** React had an overview and CSV workflow; research results lived in
  files and notes.
- **After:** `/react/#experiments` has separate CV and validation views, all
  candidate scores, a model selector, per-class metrics, confusion matrices and
  original JSON downloads. Each report shows its date and reference run.
- **Reason:** make the experiments inspectable while preserving the difference
  between training selection, previously inspected validation and saved tests.
- **Data handling:** a read-only API serves only three reviewed, hash-checked
  reports. Missing reports remain explicit; a different active run is labelled.
  Remote access still requires the existing login.
- **Checks:** the production build, 14 frontend tests and all 67 Python tests
  passed. Desktop and phone browser checks covered model switching, candidate
  tables, downloads, missing reports, old runs, expired sessions and retry.
  There were no browser exceptions, page-wide overflow or model changes.
- **Limit:** this exposes existing measurements. No new training or evaluation
  was performed. Docker inputs were updated, but image/deployment verification
  remains pending.

See the [change review and screenshots](docs/IMPLEMENTATION-STEP-06.md).

## Step 5 Frozen validation comparison — 23 October 2026

The two parameter searches needed a common validation comparison with the
settings and decision rule fixed before scoring.

- **Before:** separate CV winner records, with no command comparing their
  refits against the saved classifiers on the validation partition.
- **After:** a pinned plan and comparison command record per-class metrics,
  confusion matrices, false alarms, missed attacks and prediction differences.
- **Reason:** check whether the selected configurations change predictions,
  and expose minority-class errors hidden by high overall accuracy.
- **Result:** validation macro-F1 was 0.920060 for RF and 0.952092 for XGBoost.
  Both refits exactly matched their saved counterpart. XGBoost produced eight
  false alarms and zero missed attacks on this split; all eight errors labelled
  benign records as Bot. Bot precision was 68% with only 17 true Bot records.
  Neither candidate improved on the active classifier, so it stays in use.
- **Checks:** 12 new tests and all 60 Python tests passed. Two real fits completed
  in 25.336 seconds without captured warnings. Plan, source and dependency
  checks passed; model, metrics and prediction hashes remained unchanged.
- **Limit:** this is previously inspected validation data. No new test score,
  unseen-network claim, anomaly-policy tuning, frontend change or model promotion.

See the [review](docs/IMPLEMENTATION-STEP-05.md),
[plan](research/validation-plan.json) and
[recorded comparison](research/results/validation-2026-10-23-checked.json).

## Step 4 XGBoost GridSearchCV — 16 October 2026

The XGBoost settings still had no recorded parameter search. This step compares
the eight planned combinations and the current settings on the same training
folds used in the RF experiment.

- **Before:** XGBoost parameters were fixed in the application training code.
- **After:** a separate nine-candidate search records every fold's scores,
  variation, timing and provenance. A cloneable estimator encodes labels and
  recomputes balanced class weights inside each fit.
- **Reason:** compare settings consistently without letting fold-held-out labels
  set training weights. The current settings are an extra singleton candidate
  because learning rate 0.09 and subsample 0.85 are outside the planned grid.
- **Result:** current settings, depth 5 / learning rate 0.09 / subsample 0.85,
  remained best at mean training CV macro-F1 0.947329. The best planned-grid
  candidate scored 0.946262. No gain over the current-settings baseline was found.
- **Checks:** all 48 Python tests passed, including 11 focused XGBoost tests.
  The checked experiment completed 27 CV fits and one in-memory refit. Source
  hashes, saved outer partitions and the RF splitter code/versions matched;
  operational model, metrics and prediction hashes remained unchanged.
- **Limit:** CV selection scores are not final-test accuracy. No outer validation
  or test scoring, frontend change or model promotion was included.

Progress notes now explain project needs and measured outcomes directly.
See the [change review](docs/IMPLEMENTATION-STEP-04.md) and
[full candidate record](research/results/xgb-gridsearch-2026-10-16-checked.json).

## Step 3 Random Forest GridSearchCV — 15 October 2026

The RF settings were previously fixed in the training code. This step adds a
separate script that tests the proposal's eight RF combinations on three folds
within the existing outer-training partition.

- **Before:** RF settings were manually chosen, with no recorded CV grid.
- **After:** all eight candidates have fold scores, macro-F1 variation, attack
  recall, benign false-alarm rate and fit timing in a reproducible JSON report.
- **Reason:** compare parameter choices through a recorded experiment. Median
  imputation and variance selection fit inside each
  fold's Pipeline.
- **Result:** the existing RF configuration, 120 trees / depth 16 / leaf minimum
  2, remained best at mean training CV macro-F1 0.926807. The gain over the same
  baseline candidate was zero. This is not final-test accuracy.
- **Checks:** eight new research tests and all 37 Python tests passed. The real
  experiment completed 24 CV fits plus one outer-training refit. Source checksums
  and exact saved partition indices matched. Model, metrics and prediction file
  hashes were unchanged.
- **Limit:** this is RF-only and uses the previously inspected Friday random-row
  benchmark. No outer holdout was scored and no model was promoted. XGBoost
  search and a declared held-out comparison remain later steps.

See the [review](docs/IMPLEMENTATION-STEP-03.md) and
[full candidate record](research/results/rf-gridsearch-2026-10-15-verified.json).

## Step 2 React CSV scans — 10 October 2026

The React overview was useful, but uploading a CSV still opened the original
dashboard. This step moves a second complete workflow into React.

- **Before:** React showed the saved model overview; CSV upload and results used
  the full dashboard.
- **After:** `/react/#scan` uploads a flow CSV, reopens saved scans, searches and
  filters predictions, pages through results and downloads CSV/PDF reports.
- **Reason:** bring the upload workflow into reusable React components with the
  shared API client.
- **Checks:** the production build, 11 frontend tests and all 29 Python tests
  passed. Edge browser checks covered a real CSV upload, paging, search, filters,
  downloads, saved results, invalid columns, expired sessions and phone width.
  The saved model's SHA256 was identical before and after the scan.
- **Limit:** scanning already existed. This change brings it into React; it
  does not add a new detection method or measured accuracy. Per-record SHAP
  remains in the full dashboard. GridSearchCV is still planned.

See the [step review and screenshots](docs/IMPLEMENTATION-STEP-02.md).

## Step 1 React overview — 3 October 2026

We started the React migration with the model overview so the new frontend could
be checked against the existing Flask data before moving more workflows.

- **Before:** the dashboard used page scripts and direct DOM updates.
- **After:** `/react/` shows the saved run through React components, a shared API
  client and a Vite build. The existing dashboard has a link to the new screen.
- **Reason:** the next screens can reuse components and the same API handling.
- **Checks:** the production build, six frontend tests and all 27 Python tests
  passed. Browser checks covered desktop, phone width, empty data, an expired
  session, a service error and retry. The displayed run and selected-model recall
  matched the API. The browser reported no page errors.
- **Limit:** this is an interface change, not a new model experiment. The current
  saved model and its scores are unchanged. The Docker build was updated but has
  not been run locally because Docker is unavailable.

See the [step review and screenshots](docs/IMPLEMENTATION-STEP-01.md). CSV upload
is the next small React step; GridSearchCV will follow as separate research work.

## Repository import ? 1 October 2026

The reviewed 49-file source snapshot was uploaded to the private repository
[Shahraizaider/CyberSentinel](https://github.com/Shahraizaider/CyberSentinel).
Commit: `5b11705dc2ffb09bafb6e522be2d93ce2f60001d`. The trained model, source,
tests, provenance and deployment configuration are included; credentials,
private scans and the local runtime are excluded. This makes the project
reviewable in GitHub; it does not change model performance. Render is pending.

## v3 — 30 September 2026

| Change | Problem and reason | Before -> after | Evidence and limits |
|---|---|---|---|
| CSV inference | A user should inspect a new flow file without fitting another model. | Labeled training upload -> separate label-optional inference, saved results, filters, explanations and exports. | Predictions match stored model outputs; labels are ignored; model remains unchanged. Uploaded traffic has no measured accuracy. |
| PDF reports | Results should be shareable for review and presentation. | CSV/JSON only -> experiment and scan PDFs with charts, SHAP and explicit limitations. | PDF content/page tests and actual HTTPS downloads passed. |
| Capture-day evaluation | Friday random-split scores do not test transfer to another capture day. | One Friday regression comparison -> separate model with fixed Mon/Tue/Fri training, Wed validation, Thu test. | 57,101 test records; 0/304 attacks detected, 130 false positives. This exposes a failure; it is not a detection improvement. |
| Split overlap correction | Dtype differences and unused columns could hide equivalent inputs between days. | Hash raw numeric representations -> canonical numeric dtypes and retained model features. | Targeted regression test passed; corrected evaluation gives the same results. Thursday has now been inspected and is not a fresh tuning holdout. |
| Hosted configuration | The laptop-bound app needs authentication and deployment configuration on a cloud host. | Local/tunnel service -> guarded hosted mode and prepared Docker/Render package. | Hosted boundary tests passed. Live Render deployment is still pending. |

Verification: 24 Python tests and frontend syntax checks passed. Public HTTPS
checks covered login, new CSV upload, history, SHAP, CSV/PDF downloads, evaluation,
private-control denial and logout. Operational model: `20260929-171353`.
Details: [V3-RESULTS.md](V3-RESULTS.md).

## v2 — 29 September 2026

- **Reason:** The dashboard should use the classifier selected on validation,
  keep its explanations consistent, and reduce unsupported extra anomaly alerts.
- **Change:** Validation-selected XGBoost and classifier-only policy; SHAP uses
  the selected model and explains its correct output unit.
- **Observed comparison:** On the same reused Friday test set, false positives
  fell from 56 to 5 and missed attacks from 12 to 2. This is a regression comparison,
  not an independent generalization result.
- **Usability/access:** shared reversible reviews, mobile navigation, dark mode,
  show-all flows and password-protected temporary phone access.
- **Evidence:** 15 tests and public HTTP/HTTPS checks passed at that stage.
  Details: [UPGRADE-RESULTS.md](UPGRADE-RESULTS.md).

## Baseline — 29 September 2026

Real CIC-IDS2017 Friday flows, four fitted models, separate train/validation/test
partitions, per-flow Tree SHAP, recorded replay and metrics. See
[EXPERIMENT-RESULTS.md](EXPERIMENT-RESULTS.md) for the baseline experiment.

## How future changes will be reviewed

1. Write the problem and expected benefit before editing.
2. State the acceptance check and which data it uses.
3. Make the smallest meaningful change; do not rename or reformat code just to
   create visible activity.
4. Record the actual result, including failures, tradeoffs and unverified claims.
5. Make a descriptive Git commit and link its ID in the next change entry.
   Never invent, backdate or split cosmetic edits to simulate progress.

Future model improvements need a declared evaluation design. Do not tune on the
already inspected Thursday results and then present them as a new independent test.
