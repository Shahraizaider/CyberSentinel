# Step 5 Frozen validation comparison

23 October 2026

The parameter searches recorded how each configuration performed inside the
training folds. We also needed a separate way to check their selected settings
against the saved classifiers on the same validation rows, with enough detail
to see which classes were still causing errors.

This step adds that comparison. Both refitted classifiers reproduced their
saved counterpart's predictions exactly. XGBoost remains the stronger of these
two configurations on this split, but there is no improvement over the active
model. The new work is the reproducible comparison and error record.

## What changed

| Before | After | Reason |
|---|---|---|
| Separate RF and XGBoost CV reports, with no comparison command for their frozen winners. | `research.validation_compare` refits those two configurations and scores the saved validation partition. | Check the selected configurations under one declared comparison. |
| No explicit rule for reviewing a candidate after CV. | A checked-in plan requires higher macro-F1 without extra false alarms or missed attacks. | Make the decision rule visible before inspecting the new comparison. |
| Existing validation summaries mainly supported the original model selection. | JSON now records per-class precision, recall, F1, support, confusion matrices and prediction differences from saved models. | A high overall accuracy can hide a weak minority class. |

## Declared plan

The [plan](../research/validation-plan.json) was written before this run. It pins
the two CV report hashes, selected and fixed parameters, dependency code hashes,
library versions and the existing model/metrics/predictions hashes. It freezes:

- Random Forest: 120 trees, maximum depth 16, minimum leaf size 2.
- XGBoost: 100 boosting rounds, maximum depth 5, learning rate 0.09, subsample
  0.85 and column sampling 0.85.
- Seed 42 and one worker/thread. There are two fits, with no further grid search.

Each candidate must improve macro-F1 by more than `1e-12` over the saved active
XGBoost classifier, with no increase in false-positive or false-negative counts
on the same validation rows. Among eligible candidates, higher macro-F1 wins.
Scores within `1e-12` tie; the active family is preferred, then the declared
candidate order. Passing would only identify a candidate for later review.
This command cannot save or promote an application model.

The comparison covers classifier predictions only. Isolation Forest and the
autoencoder are not fitted or scored here, and the saved alert policy and
thresholds stay fixed. The current saved policy is `Classifier only`.

## Data and fit boundary

The command verifies the same three Friday source checksums, reconstructs the
historical sample and checks all saved outer indices in their exact order.
The training fingerprint, regenerated CV fold metadata and run identity must
match both recorded searches. A changed source, model, dependency or library
version stops the comparison.

Each fresh Pipeline receives only the 17,728 outer-training rows. Median
imputation and variance removal fit there; the signed-log transform and fitted
preprocessing then transform the 5,909 validation rows. Both refits retained
68 of the 78 raw numeric columns. Saved classifiers reuse their own fitted
imputer and feature order. The 5,910 test rows are not scored by this command.

Validation support is 3,470 BENIGN, 17 Bot, 1,104 DDoS and 1,318 PortScan records.
These are previously inspected Friday partitions. Historical cohort cleanup
preceded the outer split, and validation already informed the original model
and alert-policy choice. This is a regression comparison, not a fresh
independent evaluation or evidence of reliability on unseen networks.

## Recorded result

The [checked JSON](../research/results/validation-2026-10-23-checked.json) contains
the complete comparison, provenance and decision. The run finished in 25.336
seconds with no captured warnings; timing is an observation from this machine.

| Validation measure | Random Forest | XGBoost |
|---|---:|---:|
| Macro-F1 | 0.920060 | 0.952092 |
| Accuracy | 99.7292% | 99.8646% |
| Attack recall | 99.7130% | 100.0000% |
| Benign false-alarm rate | 0.2594% | 0.2305% |
| False alarms / 3,470 benign records | 9 | 8 |
| Missed attacks / 2,439 attack records | 7 | 0 |
| Bot precision | 0.619048 | 0.680000 |
| Bot recall | 0.764706 | 1.000000 |
| Bot F1 | 0.684211 | 0.809524 |
| Prediction differences from saved same-family model | 0 | 0 |

XGBoost correctly labelled all 17 Bot records, but also labelled eight benign
records as Bot. Its Bot precision is therefore 17 / 25 = 68%, despite overall
accuracy above 99%. The small support of 17 limits conclusions about this class.
Random Forest missed four Bot records, one DDoS record and two PortScan records.

Neither candidate passed the improvement rule: refitted XGBoost exactly matched
the active classifier, while RF had lower macro-F1 and more false alarms and
missed attacks. The decision is `retain_current_model`. No new detection gain
is claimed. Model, metrics and saved prediction SHA256 hashes matched before
and after the run; active run `20260929-171353` remains in use.

## Verification and reproduction

All 60 Python tests passed, including 12 new checks for frozen settings and
dependency drift, exact validation order, training-only preprocessing, prediction
row boundaries, string-label decoding, metric definitions, eligibility and tie
rules, fingerprints and invalid output paths. The real run also reproduced both
saved classifiers' predictions on every validation row. Frontend source did not
change, so no new frontend build or browser verification was needed.

From the project root, with the pinned sources and existing environment:

```powershell
.\.venv\Scripts\python.exe -m research.validation_compare --output research/results/validation-local.json
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Choose a new output filename. The command writes strict JSON only under
`research/results` and refuses to overwrite an existing file. Plan and source
hashes are recorded in the result. The run uses Python 3.12.14, scikit-learn 1.9.1
and XGBoost 3.4.1, matching the earlier searches.

## Next small step

Update, 23 October: the read-only React results screen is now implemented in
[Step 6](IMPLEMENTATION-STEP-06.md), with desktop and phone screenshots. The
following paragraph records the planned follow-up when this comparison ended.

Show these recorded experiments in a read-only React results screen, with CV
and validation results clearly labelled. That will make the comparison easier
to inspect without opening JSON. Any future model or alert-policy change needs
its own declared experiment; the previously inspected test and capture-day
results must remain identified as such.

References: scikit-learn's [preprocessing and leakage guidance](https://scikit-learn.org/stable/common_pitfalls.html)
and [per-class metric definitions](https://scikit-learn.org/stable/modules/generated/sklearn.metrics.classification_report.html).
