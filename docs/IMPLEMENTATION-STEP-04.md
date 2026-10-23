# Step 4 XGBoost GridSearchCV

16 October 2026

XGBoost still used parameters selected directly in the training code. This step
adds a recorded comparison of eight planned configurations and the current
settings, using the same outer training data and CV folds as the RF experiment.

The current settings remained best in this limited search. We therefore have
more evidence about the parameter choice, with no measured CV gain over that
baseline. The application's fitted model and saved predictions are unchanged.

## What changed

| Before | After | Reason |
|---|---|---|
| XGBoost settings were fixed without a candidate-level search record. | A separate GridSearchCV script records nine candidates and all fold scores. | Parameter choices can be compared under one declared protocol. |
| Application training encoded labels and passed weights into one full-training fit. | A research estimator creates a label encoder and balanced weights inside each fit. | Each CV model must use only its own training labels to calculate weights. |
| Only the RF search had a CV report. | XGBoost verifies the same data fingerprint, splitter code, library versions and regenerated fold metadata. | The two experiments use the same training protocol. |

The existing application training path is preserved. The new script is a local
research command; it does not add a web training endpoint or change the frontend.

## Search design

The planned grid contains maximum depth 3 or 5, learning rate 0.05 or 0.10, and
row subsampling 0.80 or 1.00: eight combinations. The current settings use depth
5, learning rate 0.09 and subsample 0.85, which are outside that grid. They were
declared as a separate ninth candidate before running the experiment. Expanding
the Cartesian grid with those extra values would have changed the workload and
the original comparison.

All candidates use 100 boosting rounds, column sampling 0.85, histogram training,
seed 42 and one worker. With multiclass XGBoost, a boosting round can contain
multiple class trees; 100 rounds should not be described as 100 total trees.
The current-settings candidate is freshly trained on each CV fold. It is not
the already fitted model from the application's bundle.

The script verifies the three pinned Friday Parquet checksums and reproduces the
existing sample, cleanup and exact saved outer partition indices. Of 29,547
usable records, only the 17,728 outer-training rows enter the search and refit.
The 5,909 outer validation and 5,910 test rows are not scored. Historical cohort
cleanup preceded the outer split; this remains the previously inspected Friday
random-row benchmark, not a new independent evaluation.

The Pipeline fits median imputation and zero-variance removal within each fold,
then applies the signed-log transform. Raw 78 numeric columns enter this
Pipeline; the winning full-training refit retains 68 features. A fresh label
encoder maps strings to contiguous integers inside every estimator fit, and
predictions map back to the original strings. For a class with `count` rows in
that fit, each row's balanced weight is `n_rows / (n_classes * count)`.

Three shuffled stratified folds use seed 42. Every fold contains all retained
classes; the Bot class has only 17 or 18 validation rows per fold. Macro-F1 alone
selects the winner across all nine candidates. Attack recall and benign
false-alarm rate are reported alongside it. An exact score tie selects the first
candidate in ParameterGrid order, with the planned grid before the baseline.

There is no early stopping or external evaluation set. Search, estimator and
native thread pools are limited to one worker/thread. The workload is 27 CV fits
plus one in-memory outer-training refit, for 28 fits total.

## Checked results

Scores are mean **training CV** values on a 0–1 scale. They are not final-test
accuracy. Fit seconds are the mean Pipeline fit time per fold.

| Learning rate | Depth | Subsample | Macro-F1 | Fold SD | Attack recall | Benign FPR | Fit seconds |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 0.05 | 3 | 0.80 | 0.877171 | 0.015370 | 0.998497 | 0.010279 | 2.185 |
| 0.05 | 3 | 1.00 | 0.879841 | 0.030677 | 0.998633 | 0.010567 | 2.022 |
| 0.05 | 5 | 0.80 | 0.927778 | 0.002331 | 0.998633 | 0.003746 | 2.951 |
| 0.05 | 5 | 1.00 | 0.925198 | 0.003900 | 0.998633 | 0.004227 | 2.694 |
| 0.10 | 3 | 0.80 | 0.930589 | 0.003603 | 0.998633 | 0.003362 | 2.289 |
| 0.10 | 3 | 1.00 | 0.926943 | 0.005636 | 0.998633 | 0.003650 | 2.055 |
| 0.10 | 5 | 0.80 | 0.946262 | 0.005171 | 0.998497 | 0.001921 | 2.903 |
| 0.10 | 5 | 1.00 | 0.946031 | 0.004388 | 0.998224 | 0.001921 | 2.528 |
| **0.09** | **5** | **0.85** | **0.947329** | **0.008617** | **0.998497** | **0.002017** | **2.822** |

The last row is the separate current-settings baseline. Its mean CV macro-F1 is
0.9473288191. The best candidate within the original eight scores 0.9462624742,
a difference of -0.0010663449 from that baseline. Because the baseline is also
eligible for selection, the overall winner's gain over baseline is exactly zero.
These small differences are descriptive; no significance or generalisation gain
is claimed. Fold standard deviation is not a confidence interval.

The checked run took 80.035 seconds on this laptop, including preparation, search
and refit. All nine candidates succeeded and no warnings were recorded. The
[full JSON record](../research/results/xgb-gridsearch-2026-10-16-checked.json)
contains unrounded fold scores, candidate roles, both comparison deltas, timing,
class support, settings, software versions and source/code hashes.

## Verification

All 48 Python tests passed, including 11 focused XGBoost tests. They cover cloned
estimators, fresh weights for each fit, exact CV/refit row boundaries, one-class
rejection, and binary/multiclass probability columns even when an attack label
sorts before BENIGN. They also check changed RF-protocol versions/code, candidate
roles, failed-candidate `null` scores, strict JSON and restricted output paths.
The failed-candidate case uses a synthetic invalid configuration; no candidate
failed in the actual nine-candidate run.

The experiment checks the unchanged RF source and its recorded library versions
before fitting. It also checks the ordered training-data fingerprint,
fold class counts and saved run identity. Exact outer split indices are compared
against the trusted application bundle. This prevents a later changed splitter
from silently being described as the same protocol.

Before and after the real run, `model.joblib`, `metrics.json` and `predictions.csv`
had identical SHA256 hashes. The operational model hash is still
`d7002e99a03dee544df13b4e4f22e65a45952ff4a45fa0e6fafa6a90a1d09487`.
Only JSON is written; the refitted research model stays in memory. Frontend
build/browser checks were not repeated because no frontend source changed.

## Run it

From the project root with the existing environment, declared Friday files in
`..\data` and the published RF protocol record:

```powershell
.\.venv\Scripts\python.exe -m research.xgb_search --output research/results/xgb-gridsearch-local.json
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Choose a new JSON filename each time; existing reports cannot be overwritten.
The checked run used Python 3.12.14, scikit-learn 1.9.1 and XGBoost 3.4.1. Data
and version mismatches stop the run rather than silently changing the comparison.

## Next step

Update, 23 October: the separately declared validation comparison is complete.
See [Step 5](IMPLEMENTATION-STEP-05.md) for the frozen plan, per-class results and
the decision to retain the current model. The paragraph below records the next
step as it stood when this search was completed.

Prepare a separate validation comparison with declared decisions before scoring.
No application model promotion is implied by these CV results. The existing
Friday benchmark and previously inspected capture-day results must not be
presented as untouched tests. Shared capture conditions and low minority-class
support still limit what these experiments establish about new network traffic.

References: [XGBoost sklearn interface](https://xgboost.readthedocs.io/en/stable/python/sklearn_estimator.html),
[sample weights](https://scikit-learn.org/stable/modules/generated/sklearn.utils.class_weight.compute_sample_weight.html),
and [sklearn estimator conventions](https://scikit-learn.org/stable/developers/develop.html).
