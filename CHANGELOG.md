# CyberSentinel: changes and evidence

This record distinguishes implemented behavior, measured results and work that is
still pending. It describes real changes; it is not reconstructed Git history.
The initial repository import contains the application as a current snapshot;
it does not reconstruct earlier Git history.

## Step 3 Random Forest GridSearchCV — 15 October 2026

The RF settings were previously fixed in the training code. This step adds a
separate script that tests the proposal's eight RF combinations on three folds
within the existing outer-training partition.

- **Before:** RF settings were manually chosen, with no recorded CV grid.
- **After:** all eight candidates have fold scores, macro-F1 variation, attack
  recall, benign false-alarm rate and fit timing in a reproducible JSON report.
- **Reason:** follow the instructor's GridSearchCV suggestion and make parameter
  selection reviewable. Median imputation and variance selection fit inside each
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
- **Reason:** continue the instructor's React suggestion with a workflow that
  uses reusable components and the shared API client.
- **Checks:** the production build, 11 frontend tests and all 29 Python tests
  passed. Edge browser checks covered a real CSV upload, paging, search, filters,
  downloads, saved results, invalid columns, expired sessions and phone width.
  The saved model's SHA256 was identical before and after the scan.
- **Limit:** scanning already existed. This change brings it into React; it
  does not add a new detection method or measured accuracy. Per-record SHAP
  remains in the full dashboard. GridSearchCV is still planned.

See the [step review and screenshots](docs/IMPLEMENTATION-STEP-02.md).

## Step 1 React overview — 3 October 2026

The instructor asked us to explore React or Next.js. We started with the model
overview so the new frontend can be checked against the existing Flask data.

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
