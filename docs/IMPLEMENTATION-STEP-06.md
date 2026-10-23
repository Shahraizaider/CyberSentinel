# Step 6 Experiment results in React

23 October 2026

The RF, XGBoost and validation experiments had recorded results, but reviewing
them meant opening JSON files or reading separate notes. The React workspace
now has an **Experiment results** screen at `/react/#experiments`.

It presents those existing records with their dates and reference run, lets a
reviewer switch between model families, and makes the remaining class errors
visible. This step changes how results are inspected; it does not train a model
or produce new accuracy measurements.

## Before and after

| Before | After | Why |
|---|---|---|
| Research results were stored in separate JSON files. | A React screen reads the three reviewed reports through a dedicated API. | Review the experiments without manually finding fields in JSON. |
| CV, validation and test numbers were easy to confuse when moving between notes. | CV and validation have separate views; saved test metrics stay on the overview. | Keep each score attached to the evaluation stage that produced it. |
| Minority-class errors required reading the report's nested metrics. | A model selector updates per-class precision, recall, F1 and a labelled confusion matrix. | See why high overall accuracy does not tell the whole story. |
| A later model run could make the old reports look current. | Reports retain their reference run and show a notice when it differs from the active run. | Historical evidence must not be presented as the current model's performance. |

## What is visible

**Validation comparison** opens first. It shows the recorded decision, RF and
XGBoost macro-F1, false alarms, missed attacks and prediction differences from
the saved model in the same family. The decision rule is available in an
expandable explanation. Switching the class-detail selector changes the metric
cards, per-class table and confusion matrix together.

For XGBoost, the matrix shows eight benign records labelled as Bot. The class
table shows 68% Bot precision and support of only 17 true Bot records. Switching
to RF shows its different errors, including four Bot records predicted as
benign. These are the Step 5 measurements, not newly generated scores.

**Training cross-validation** shows the RF and XGBoost searches separately:
selected settings, mean macro-F1, candidate/fold/fit counts, and whether there
was a gain over the baseline. Each expandable table contains every recorded
candidate, its rank, mean macro-F1, standard deviation, attack recall and benign
false-alarm rate. The RF table has eight rows; XGBoost has nine, including its
separate baseline candidate.

Each available report can be downloaded as its original JSON. Mobile layouts
keep tables inside horizontal scroll regions instead of widening the page.
Those regions can also receive keyboard focus.

## Data and access

`GET /api/experiments` supplies a single response containing the active run ID
and the three recorded experiments. It reads an explicit file list and verifies
each report's SHA256 before presenting its scores. It does not import training
code, inspect arbitrary files or create new reports. A missing or changed file
gets an unavailable state; other verified reports still appear. An unloaded
model does not prevent reviewing historical results.

`GET /api/experiments/<id>/report` downloads the same verified record. Only the
three known IDs are accepted. The routes use the application's existing remote
login boundary and no-store headers. There is no new write or training endpoint.
An expired browser session shows a sign-in action and clears the displayed
results; network errors can be retried with **Refresh reports**.

Deployment file lists and Docker inputs now include the API module, React
component and exactly these three report JSON files. This prepares the existing
hosting configuration to serve the screen, but a Docker image and Render
deployment were not verified in this step; Docker is unavailable locally.

## Checks performed

- Production React build and all 14 frontend API tests passed.
- All 67 Python tests passed, including seven new tests for report projection,
  integrity, partial availability, historical runs, downloads, remote login and
  read-only behavior.
- Edge browser checks passed at 1440 × 1100 and 390 × 844: model switching,
  per-class metrics, confusion matrix, both CV tables, downloads and navigation.
- Browser simulations checked absent/different active models, one missing
  report, all missing reports, an empty catalogue, expired login and a failed
  network request followed by a successful refresh. No stale scores remained
  on the expired-session screen.
- No page-wide overflow or browser exceptions were found. The RF download
  matched the original JSON hash. The browser flow made zero non-GET requests,
  and the operational model hash stayed unchanged.
- The in-app browser also displayed the new screen and its recorded scores.

The checked model remains run `20260929-171353`. Both CV searches found no gain
over their existing settings, and the validation refits matched their saved
counterparts. This screen keeps those conclusions and the previously inspected
benchmark limitation visible.

## Review screenshots

Validation on desktop:

![Validation comparison and per-class errors](evidence/step-06-experiments-validation-desktop.png)

Validation at phone width:

![Experiment results at 390 pixels](evidence/step-06-experiments-validation-phone.png)

Both CV candidate tables:

![RF and XGBoost recorded CV results](evidence/step-06-experiments-cv-desktop.png)

## Reproduce

Build the frontend with the existing dependencies, then start the application:

```powershell
cd frontend
pnpm test
pnpm build
cd ..
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe app.py
```

Open `http://127.0.0.1:8765/react/#experiments`. Use the stage buttons and model
selector to compare the recorded results. Original research commands and their
limits remain documented in Steps 3–5.

The following [Step 7](IMPLEMENTATION-STEP-07.md) adds individual saved CSV
record inspection with the existing SHAP explanation. Its behavior and checks
are recorded separately from this experiment screen.
