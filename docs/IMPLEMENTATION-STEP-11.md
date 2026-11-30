# Step 11: Binary attack confusion matrix

The project evaluates both the four retained traffic classes and the simpler
question “attack or BENIGN?”. The existing class matrix used actual classes as
rows and predictions as columns, but it did not directly match the standard
binary matrix used to explain precision and recall. This update adds that view
where students inspect model performance.

## Matrix meaning

For binary attack detection, **Attack** is positive and **BENIGN** is negative.
Bot, DDoS and PortScan are grouped as attacks. Rows are actual values and
columns are predicted values:

| Actual \ Predicted | Attack (+) | BENIGN (−) |
| --- | ---: | ---: |
| Attack (+) | True Positive (TP) | False Negative (FN) |
| BENIGN (−) | False Positive (FP) | True Negative (TN) |

The positive class definition matters. If an actual DDoS flow is predicted as
PortScan, it is wrong in the four-class matrix, but it is still an attack alert
in the binary matrix. The per-class matrix remains available to show that
difference.

## Precision and recall

- **Precision = TP / (TP + FP).** Among records predicted as attacks, this is
  the share that were actually attacks. Higher precision means fewer benign
  records are incorrectly flagged.
- **Recall = TP / (TP + FN).** Among actual attacks, this is the share detected
  by the model. Higher recall means fewer attacks were missed.

For the saved XGBoost Friday test split, TP=2,438, FN=2, FP=5 and TN=3,465.
Precision is 2,438 / (2,438 + 5) = **99.80%**. Recall is 2,438 / (2,438 + 2) =
**99.92%**. These figures describe the previously inspected benchmark split;
they are not a new run or a guarantee for laptop traffic.

## What changed

- The React validation page now shows binary and four-class matrices separately.
- The full dashboard shows an Attack/BENIGN matrix beside the per-class matrix.
- The experiment PDF includes the same binary matrix and formula labels.
- Regression checks verify TP/FN/FP/TN row and column orientation against known
  labels and the validation comparison calculations.

No classifier, threshold, saved metric or trained artifact changed. See
[CHANGELOG.md](../CHANGELOG.md) for the test evidence attached to this update.
