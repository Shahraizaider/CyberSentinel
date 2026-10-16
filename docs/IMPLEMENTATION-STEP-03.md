# Step 3 Random Forest GridSearchCV

15 October 2026

Random Forest used settings chosen directly in `engine.py`. This step adds a separate experiment
that compares the proposal's eight RF configurations and records how each one
performs on the same training folds.

The old RF settings remained best in this limited grid. That is a useful result:
we now have a recorded comparison, but no measured gain over that RF baseline.
The application's selected XGBoost model and saved predictions remain unchanged.

## Before and after

| Before | After | Why |
|---|---|---|
| RF settings were fixed at 120 trees, depth 16 and minimum leaf size 2. | GridSearchCV compares eight declared combinations, including those settings. | Parameter choices can be reviewed against a consistent experiment. |
| There was no candidate-level CV record. | JSON retains each fold's scores, averages, variation, timing and selected settings. | A reviewer can see slower or weaker candidates as well as the winner. |
| The existing imputer was fitted once on outer training before fitting models. | The research Pipeline fits a new imputer and variance selector inside every CV fold. | A fold's validation rows must not set its learned preprocessing. |

The application training path is preserved. This research script does not call
`engine.train`, expose training through the web interface or save a new model.

## Declared experiment

The script verifies the three Friday Parquet files against the pinned source
checksums. It reconstructs the existing 30,000-row sample and historical cleanup:
29,547 usable rows, with 453 duplicate/conflicting rows removed. It reproduces
the exact saved 60/20/20 split indices, including training order:

| Outer partition | Rows | Used in this search? |
|---|---:|---|
| Training | 17,728 | Yes, for three-fold CV and the final in-memory refit |
| Validation | 5,909 | Reserved; no scoring |
| Test | 5,910 | Reserved; no scoring |

This preserves the historical cohort. Duplicate/conflict cleanup, rare-class
filtering and all-missing-column removal happened before the original outer
split. We do not claim that every cohort decision was training-only. Learned
imputation and variance selection in this search are fold-local.

The raw 78 numeric columns enter the Pipeline. It applies median imputation,
zero-variance removal, the existing signed-log transform and Random Forest.
The outer-training feature list is checked against the saved run for identity,
but is not used to preselect columns before CV. The winning full-training refit
retained 68 features.

The search uses `StratifiedKFold(3, shuffle=True, random_state=42)`. Each fold was
checked for every retained class, including BENIGN. The outer training set has
52 Bot rows, leaving only 17 or 18 in each fold's validation subset; this limits
how much confidence to place in minority-class estimates.

The grid is the RF portion already proposed:

- Trees: 80 or 120.
- Maximum depth: 8 or 16.
- Minimum samples per leaf: 2 or 4.

There are 24 CV fits plus one refit on all outer-training rows. The search and
classifier each use one worker, with native thread pools limited to one thread.
Macro-F1 alone selects the winner. Attack recall and benign false-alarm rate are
companion metrics; they do not change selection. An exact tie uses the first
candidate in scikit-learn's declared ParameterGrid order.

## Recorded result

These are mean **training CV** scores on a 0–1 scale. They are not final-test
accuracy. Fit time is the mean Pipeline fit time per fold in seconds.

| Trees | Depth | Leaf minimum | Macro-F1 | Fold SD | Attack recall | Benign FPR | Fit seconds |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 80 | 8 | 2 | 0.864952 | 0.009497 | 0.997267 | 0.009894 | 1.832 |
| 120 | 8 | 2 | 0.863240 | 0.008437 | 0.997130 | 0.009798 | 2.691 |
| 80 | 8 | 4 | 0.858544 | 0.006429 | 0.997130 | 0.010567 | 1.887 |
| 120 | 8 | 4 | 0.862510 | 0.010939 | 0.997130 | 0.009990 | 2.604 |
| 80 | 16 | 2 | 0.914214 | 0.005802 | 0.996037 | 0.002209 | 1.702 |
| **120** | **16** | **2** | **0.926807** | **0.010345** | **0.996174** | **0.001633** | **2.608** |
| 80 | 16 | 4 | 0.906741 | 0.011702 | 0.996584 | 0.003746 | 1.973 |
| 120 | 16 | 4 | 0.910674 | 0.015352 | 0.996584 | 0.003458 | 2.971 |

The winner is the same candidate as the original RF settings, so the CV macro-F1
difference from that baseline is **0.000000**. This does not show that RF is better
than the application's XGBoost classifier. The experiment took 69.889 seconds
on this laptop, including source checks, data preparation, search and refit.
All eight candidates succeeded and the verified run recorded no warnings.

The [full JSON report](../research/results/rf-gridsearch-2026-10-15-verified.json)
contains unrounded scores, all three fold results, class support, fixed RF
parameters, library versions, source/code hashes and artifact hashes. Fold
standard deviation describes these three folds; it is not a confidence interval.

## Verification

All 37 Python tests passed, including eight new research tests. They check exact
split reconstruction, training-only search/refit inputs, fold-local medians and
variance masks, insufficient class support, the declared grid, failed-candidate
JSON and restricted report output paths.

A tiny two-class regression test found that scikit-learn's scorer could infer
an invalid positive label for string labels. A macro-F1 wrapper fixed this, and
the final script was rerun to produce the linked verified report. A synthetic
invalid candidate also checks that failed scores become JSON `null` and cannot
be presented as successful results. This synthetic test is separate from the
real eight-candidate experiment, where no candidate failed.

The real run verified that `model.joblib`, `metrics.json` and `predictions.csv`
had identical SHA256 hashes before and after. The model hash remains
`d7002e99a03dee544df13b4e4f22e65a45952ff4a45fa0e6fafa6a90a1d09487`.
The best estimator exists only in memory during the script; only JSON is saved.

## Run it locally

From the project root with the existing Python environment and declared Friday
files in `..\data`:

```powershell
.\.venv\Scripts\python.exe -m research.rf_search --output research/results/rf-gridsearch-local.json
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Use a new output filename each time. Existing reports cannot be overwritten,
and outputs outside `research/results` are rejected. The linked record was run
with Python 3.12.14 and scikit-learn 1.9.1; dependency versions and data hashes
are recorded so later results can be compared honestly.

## What remains

This is the first RF experiment, not the whole tuning plan. Next comes a separate
bounded XGBoost search, followed by a declared validation comparison. Any model
promotion must be reviewed separately. The Friday random-row benchmark has
already been inspected, and its shared capture conditions do not establish
unseen-day or live-network reliability. No outer holdout was scored here, and
there is no new deployment accuracy claim.

Update, 16 October 2026: the XGBoost search is recorded in [Step 4](IMPLEMENTATION-STEP-04.md). Validation comparison and model promotion remain later work.

References checked for this implementation: [GridSearchCV](https://scikit-learn.org/stable/modules/generated/sklearn.model_selection.GridSearchCV.html),
[Pipeline and data leakage](https://scikit-learn.org/stable/common_pitfalls.html),
and [VarianceThreshold](https://scikit-learn.org/stable/modules/generated/sklearn.feature_selection.VarianceThreshold.html).
