# Version 3 changes and verification

## What changed from v2

- v2's upload trained models from a labeled dataset. v3's **Scan CSV** route runs
  the existing four models on a new numeric CSV, ignores any supplied Label,
  and never retrains or replaces the model. Limits: 10 MB and 10,000 records.
  Header/schema, row width, numeric values and empty records are validated.
- Results are saved privately with the model run ID, shared between devices,
  searchable, filtered and paged. Per-record Tree SHAP, CSV and PDF downloads
  are available. Old scans refuse explanations from a different model run.
- v2 exported CSV and JSON. v3 adds experiment and scan **PDF reports**, with
  model/class metrics, charts, a representative explanation and limitations.
  Unlabeled scans never display an invented accuracy score.
- All eight full-week files (2,830,743 source rows) were SHA256-verified against
  the pinned third-party Parquet mirror. The separate evaluation uses fixed
  capture-day partitions, not the dashboard's Friday random split.
- Hosted startup requires secrets and an exact allowed hostname, always uses
  the authenticated gateway, and disables training and tunnel controls.
  A credential-free Docker/Render source archive is prepared. It is not yet a
  deployed Render service.

## Separate-day result

Train: Monday / Tuesday / Friday; validation: Wednesday; test: Thursday.
This is day-disjoint but not chronological. Bounded uniform samples use up to
40,000 / 20,000 / 60,000 rows. Preprocessing fits training only. Numeric dtypes
are canonicalized and feature-identical overlaps are excluded using retained
model features, including when unused features differ between capture days.

The selected Random Forest / classifier-only policy on 57,101 Thursday test
records produced **TP 0, FP 130, FN 304, TN 56,667**. Attack recall is **0%**;
benign false-alarm rate is **0.229%**. Infiltration and the three web-attack
categories in this test were absent from training. This is evidence of a
generalization failure, not production readiness. Thresholds/model settings
were not tuned to improve the observed Thursday result.

The first result is preserved in `artifacts/evaluation-initial.json`. A rerun
corrected overlap detection across numeric dtypes/retained features and left
the result unchanged. The test has now been inspected and is no longer fresh
for future tuning. The operational Friday model remains run `20260929-171353`.

## Verification

24 Python tests pass, covering existing model metrics/auth, connector lifetime,
CSV validation and prediction equivalence, immutable inference, SHAP additivity,
history/paging/exports, PDF content, stale model handling, split overlap removal,
and hosted gateway login/host/secret/training boundaries. JavaScript syntax checks
pass for both frontend scripts.

Actual public HTTPS checks also pass: unauthenticated API denial, password login,
CSV upload and history, SHAP, both PDFs, CSV export, evaluation, private-control
denial and logout. Results: `artifacts/v3-phone-verification.json`.

PDFs were rendered with PDFium and all five experiment pages and two scan pages
were visually inspected for readable content, charts and tables. Browser
automation now initializes after resetting its session, but no visual
dashboard/device test has yet been completed. Docker is absent
locally; no Linux image build or live Render verification is claimed.

The Render connector's service tools are not exposed in this session. Although
the user signed in and granted access, account-operation tools remain unavailable
in this chat. Both Render and GitHub plugins are now confirmed installed. The
browser fallback is waiting at GitHub sign-in. No service, repository upload or
paid resource has been created.
