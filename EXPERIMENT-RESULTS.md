# First verified CyberSentinel experiment

Run: **20260929-110122**. These are measured results, not projected accuracy.

## Data

- Source: CIC-IDS2017 Friday morning, Friday afternoon DDoS and PortScan captures,
  downloaded from a pinned public Parquet mirror. Full subset: **703,245 rows**.
- Uniform random sample: **30,000** rows; seed 42.
- Removed duplicate or conflicting feature records: **453**.
- Retained: **29,547** rows, including BENIGN, DDoS, PortScan and Bot.
- Train: **17,728**; validation: **5,909**; test: **5,910**.
- Model input: **68 varying numeric features** after training-only constant removal.
- Training time measured by the pipeline: **16.7 seconds** on this laptop,
  excluding initial dependency downloads and Python imports.

## Held-out test results

| Model | Multiclass macro F1 | Binary attack recall | Benign false-alarm rate |
| --- | ---: | ---: | ---: |
| Random Forest | 91.00% | 99.51% | 0.14% |
| XGBoost | 96.75% | 99.92% | 0.14% |
| Isolation Forest | Not applicable | 0.00% | 1.24% |
| Neural autoencoder | Not applicable | 0.00% | 0.89% |
| Combined RF + anomaly alerts | Not applicable | 99.51% | 1.61% |

XGBoost also won the **validation** macro-F1 comparison. The current dashboard
consistently uses Random Forest for operational predictions and Tree SHAP, and
shows XGBoost as the comparison classifier.

The current anomaly thresholds add **0 additional attack detections** and **51
additional false alarms** compared with RF alone. This experiment therefore
does **not** demonstrate that combining these anomaly signals improves detection.
The dashboard exposes this result rather than presenting every unusual record
as a confirmed attack. Threshold/feature experiments should use validation data
and a separately reserved new test set before making stronger claims.

These results concern a sampled historical Friday subset with a stratified
random row split. Similar capture conditions can appear in train and test.
This is not an unseen-day or external-network evaluation, and it does not
establish production or zero-day detection performance.

## Verification completed

- All **8** pipeline/service tests passed, including disjoint splits,
  duplicate/conflict handling, correct false-alarm denominator, stored metrics
  matching predictions, host/token restrictions, and Tree SHAP additivity.
- A live service check passed after reloading the saved model: all **5,910**
  flows, per-record Tree SHAP, CSV and JSON exports, and dataset manifest.
- The training form was used to launch the successful run in the browser.
- The training page was inspected at desktop and 390 px mobile width.
- Final automated checks of replay/search after training were limited by the
  browser automation runtime becoming unavailable. The service/API checks passed;
  do not interpret them as a complete end-to-end UI test.

Full metrics, confusion matrices and per-class results: `artifacts/metrics.json`.
All held-out predictions: `artifacts/predictions.csv`.
