# Step 7 Inspect a saved scan record in React

23 October 2026

A prediction alone leaves a useful question unanswered: which inputs pushed
the model toward that class? The React CSV screen could upload files and reopen
saved results, but answering that question required the original dashboard.
Selecting a record ID now opens its prediction details and Tree SHAP explanation
in the same workflow.

## Before and after

| Before | After | Reason |
|---|---|---|
| Record IDs were plain text. | Each ID opens an inspector for that saved record. | Follow a result through to its explanation. |
| The table showed only the selected classifier's prediction. | The inspector also shows saved RF and XGBoost predictions. | Make model agreement or disagreement visible. |
| SHAP was only available in the original dashboard. | React displays signed feature contributions, original input values and the full contribution total. | Explain the calculation where the result is being reviewed. |
| The explanation response had no explicit scan identity. | It includes scan ID, original record index, record ID and model run. React checks these against the selected result. | Avoid attaching an explanation to the wrong row after paging or switching scans. |

## What the inspector shows

The header identifies the record, classifier and saved model run. Its facts show
the saved prediction, alert status, uncalibrated model probability and the two
classifier predictions. These are uploaded-flow predictions without an actual
label; the probability is not an accuracy measurement.

The chart explains the selected classifier's predicted class. Positive values
raise that class output and negative values lower it. It displays the strongest
ten contributions and an **All remaining features** entry. The calculation
below the chart includes every feature, so the truncated chart does not silently
drop part of the total.

XGBoost contributions add to a **raw class score**. They are not percentages.
Random Forest contributions use **percentage points**, with the baseline and
explained output shown as percentages. Raw CSV values appear beside the feature
names; SHAP still uses the existing signed-log preprocessing and saved training
imputer. Missing inputs are labelled as imputed.

SHAP describes the model's calculation. It does not establish the cause of an
attack or prove that the predicted attack occurred.

## Selection and failure behavior

- Paging, submitting a search, changing the filter or opening another saved
  scan clears the previous inspector.
- Selecting another record or closing the panel cancels its pending request.
  An aborted response cannot populate the new selection.
- Opening focuses the inspector heading. Closing returns focus to its record
  button, so keyboard users can continue through the results.
- React checks scan ID, original index, record ID, run ID, classifier and
  predicted class before displaying the returned explanation.
- A missing or different active model retains the existing HTTP 409 behavior;
  the application does not explain old results using the new model. Errors have
  a retry action, while an expired remote login offers a sign-in link.
- Remote login and no-store response headers remain in force. This adds no
  training endpoint or new persistent scan data.

## Implementation

`FlowDetail.jsx` handles the selected record and explanation request.
`explanation.js` keeps units and input formatting consistent. `ScanPage.jsx`
passes the original saved row index, including after filtering and paging.
`api.js` validates the returned identity before the component displays it.

The existing `GET /api/scans/<id>/explain/<index>` route now adds identity fields
to its response. Existing consumers can ignore the extra fields. SHAP and model
calculation code in `engine.py` and `scanner.py` did not change. The deployment
source list includes the two new frontend files; the existing Docker frontend
copy already includes them. Hosted deployment was not performed in this step.

## Checks performed

- The production frontend build and all **19 frontend tests** passed. The five
  added tests cover original row indices, identity mismatches, invalid indices,
  response/error handling and raw-score versus probability formatting.
- All **70 Python tests** passed. Three added tests check response identity,
  full SHAP additivity, stale or unloaded models, missing records, remote login
  and no-store headers. Their temporary scan files are isolated from user scans.
- The in-app browser opened `SCAN-00001` as PortScan and `SCAN-00027` as BENIGN.
  Record 27 was first opened on page 2, confirming that its original index was
  used rather than its position on the current page. Searching for that record
  cleared the old panel, and reopening produced the same explanation.
- Closing returned focus to the record button. The loaded BENIGN explanation
  included positive and negative contributions and the remaining-feature total.
- At the browser's actual **461 × 604** viewport, the inspector stacked its
  facts and chart labels. No page-wide horizontal overflow or browser errors
  were observed. This was a narrow browser check, not a physical-phone test or
  a new desktop-width test.
- Operational model, metrics and prediction files retain their recorded hashes.

The browser checks used the existing demo scan with 36 rows, made by repeating
12 previously recorded test rows. This exercised paging; it is not new traffic
or an independent evaluation. The browser exercised XGBoost. RF units were
checked by formatter tests without replacing the active model.

## Review screenshots

Record identity and saved predictions at the checked narrow width:

![Saved scan record inspector](evidence/step-07-scan-detail-phone.png)

The explanation and signed contribution chart from the same record:

![SHAP contributions in React](evidence/step-07-shap-phone.png)

## Try it

Build the frontend and start the existing application:

```powershell
cd frontend
pnpm test
pnpm build
cd ..
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe app.py
```

Open `http://127.0.0.1:8765/react/#scan`, choose a saved scan and select a record
ID. On a workspace without scans, the provided recorded example can create a
demo scan. Inspect another record, close the panel, or search to check that the
selection follows the current results.

The original dashboard still contains recorded test-flow replay, its richer
inspector and the alert-review inbox. Independent evaluation and permanent
hosting also remain separate work. This step completes saved CSV inspection
without changing the trained model or claiming better detection.
