# CyberSentinel

**Latest in Step 11:** [Binary confusion matrix and precision/recall](docs/IMPLEMENTATION-STEP-11.md).
Step 10 added [JSON scans and Gemini report review](docs/IMPLEMENTATION-STEP-10.md).
The React workspace accepts CSV/JSON flows and offers opt-in explanations of
selected results. AI report review previews text PDFs locally before sending the
reviewed text to Gemini. Enter your API key on that local page; never put it in
GitHub or the frontend. PDF review summarizes documents rather than classifying
them as network flows. Check AI explanations against the source; see Step 10 for
the PDF table handling and live-verification status.

**Hosting update:** [Step 9](docs/IMPLEMENTATION-STEP-09.md) prepares the app for
Vercel Hobby with private shared scan storage and consistent hosted sessions.
The code is locally tested; cloud deployment is still pending. See
[deployment status](DEPLOYMENT.md).

**Start here:** [Project explained in Roman Urdu](docs/PROJECT-EXPLAINED-ROMAN-URDU.md)
· [PC traffic guide](docs/PC-TRAFFIC-GUIDE-ROMAN-URDU.md)
· [Presentation and viva](docs/PRESENTATION-GUIDE-ROMAN-URDU.md)
· [Cross-check evidence](docs/PROJECT-CROSSCHECK-2026-10-28.md).

**Latest implementation: Step 8 local laptop traffic capture.** A timed Windows PktMon capture can now be converted into the existing CSV scan format using pinned CICFlowMeter calculations. Capture data stays local. This is a verified workflow on the current laptop; setup on other computers still needs work. See the [change review](docs/IMPLEMENTATION-STEP-08.md) and [capture instructions](tools/laptop_capture/README.md).

[Step 7](docs/IMPLEMENTATION-STEP-07.md) adds saved-record inspection in React. Open `http://127.0.0.1:8765/react/#scan`, choose a saved scan and select a record ID. The inspector shows its saved predictions and Tree SHAP contributions, including their units and how they add up. It verifies the scan, record and model identity before displaying an explanation.

[Step 6](docs/IMPLEMENTATION-STEP-06.md) adds recorded CV and validation results at `/react/#experiments`: model switching, per-class errors, confusion matrices, all candidate scores and checked JSON downloads. Neither screen introduces new accuracy measurements or replaces a model.

The React workspace is at `http://127.0.0.1:8765/react/#scan` after building the frontend. [Step 2](docs/IMPLEMENTATION-STEP-02.md) covers CSV scanning and [Step 1](docs/IMPLEMENTATION-STEP-01.md) covers the model overview.

For the reason, before/after behavior, test evidence and limitations of each
meaningful change, read [CHANGELOG.md](CHANGELOG.md).

The refined project plan is in [PROPOSAL-REFINED.md](docs/PROPOSAL-REFINED.md) and [PROJECT-MAP.md](docs/PROJECT-MAP.md). The React + Vite workspace has the model overview, CSV upload/results, saved-scan SHAP inspection and recorded experiment results. Recorded test-flow replay, its richer inspector and other dashboard screens still use the original frontend. Separate training-only RF and XGBoost GridSearchCV experiments and a frozen validation comparison are implemented. These use the previously inspected benchmark, not a fresh independent evaluation, and no model has been promoted by these experiments.

A working local network-flow research application with Random Forest, XGBoost,
Isolation Forest, a neural autoencoder, and per-record Tree SHAP explanations.
The source project was imported from the user's **AI Project Ideas** ChatGPT chat.

The original baseline is documented in **EXPERIMENT-RESULTS.md**; the current
validation-selected model, mobile access and comparison are in **UPGRADE-RESULTS.md**.
Version 3 adds unlabeled CSV scans, downloadable PDF reports and a fixed
capture-day stress test; see **V3-RESULTS.md**. Render packaging is prepared but
permanent hosting has not been deployed; see **DEPLOYMENT.md**.

## Start

Double-click **START-CYBERSENTINEL.cmd** in this folder. The launcher starts a
background service and opens http://127.0.0.1:8765 after it is ready.

All project files, Python runtime, caches, models, uploads and datasets are under
`D:\CyberSentinel-support`. Training runs locally and needs no GPU or API key. Optional phone access forwards
HTTPS requests through Cloudflare to this laptop; it is not always-on cloud hosting.

## Use the dashboard

The React workspace supports the overview, recorded experiment results and CSV
workflow, including saved scans, search, filters, paging, per-record SHAP and CSV/PDF downloads. Open the full dashboard for
the other features listed below, including the recorded test-flow inspector.

1. **Overview:** start/pause/restart recorded test-flow replay, change replay speed,
   filter/search flows, page through records, and export the full test predictions.
2. **Inspect a flow:** see RF/XGBoost predictions, its held-out label, raw anomaly
   scores and validation thresholds, and a real Tree SHAP explanation for the
   selected classifier. XGBoost SHAP adds to raw model scores, not probabilities.
   Displayed probabilities are uncalibrated model outputs.
3. **Alert inbox:** inspect findings and mark them reviewed. Review marks sync
   across laptop and phone, stored in a local SQLite database per training run.
   The Reviewed tab lets you undo a review.
4. **Model comparison:** multiclass F1, binary precision/recall/F1, false alarms,
   confusion matrix, per-class results, global feature importance and AE loss.
5. **Training lab:** train all four models on the downloaded data or an uploaded
   labeled CSV. Training runs in the background; an existing model remains usable.
6. **Dataset & method:** source URLs, revision, sampling, row counts and caveats.
7. **Scan CSV:** upload up to 10 MB / 10,000 flow records using the downloaded
   schema. No Label is required and no training occurs. Review predictions,
   search/filter saved results, inspect per-record SHAP and export CSV/PDF.
   The downloadable example is 12 existing recorded test rows, not new traffic.
8. **PDF report:** the header exports the experiment, model comparisons, a
   representative SHAP chart, limitations and the day-held-out stress test.
9. **Models / Full-week stress test:** review a separately fitted model evaluated
   on Thursday captures. The selected policy missed all 304 sampled attacks;
   Friday benchmark performance must not be presented as unseen-day reliability.

## Data and reproducibility

Data: Friday morning, Friday afternoon DDoS, and Friday afternoon PortScan files
from a public Parquet conversion of CIC-IDS2017. See `..\data\source.json` for
the exact pinned revision and download URLs. These are real research flow
records, not synthetic data. The conversion is third-party and has not been
independently compared byte-for-byte with the original archive.

Original: https://www.unb.ca/cic/datasets/ids-2017.html
Mirror: https://huggingface.co/datasets/bvsam/cic-ids-2017

Citation: I. Sharafaldin, A. H. Lashkari, A. A. Ghorbani, "Toward Generating a New
Intrusion Detection Dataset and Intrusion Traffic Characterization", ICISSP 2018.

The memory-bounded pipeline reads every chunk and uniformly samples up to 30,000
rows by random priority, seed 42. It removes exact feature duplicates and all
feature-identical records with conflicting labels. Classes with fewer than 15
remaining sampled records are excluded and listed in metrics. It splits 60/20/20
by stratified random sampling. Identifiers, IPs, source ports and timestamps are
excluded. Destination port remains a numeric feature.

Missing-value medians and varying-feature selection fit training data only.
All features use a signed-log transform. RF uses balanced subsamples; XGBoost
uses balanced sample weights. Both use the same train/validation/test splits.

Isolation Forest and the 32→8→32 MLP autoencoder train only on BENIGN training
records, scaled using benign training statistics. Each threshold is the 99th
percentile of its benign validation scores. The autoencoder uses an additional
internal benign training split for early stopping. Test labels never set
thresholds or fit preprocessing. The AE is a neural encoder/decoder implemented
with scikit-learn's multi-output MLPRegressor, reconstructing its own input.

The operational classifier is the validation macro-F1 winner. Predictions,
probabilities, feature importance and Tree SHAP all use that same classifier.

Four alert policies are evaluated on validation: classifier alone, +IF, +AE,
and +both. Added anomaly alerts are enabled only if validation binary F1 strictly
improves and validation false-alarm rate stays at or below 0.5%. Otherwise the
classifier-only policy is retained; this budget cannot guarantee deployment FPR.
Raw anomaly scores remain visible even when they do not trigger an alert.

The current Friday split was inspected in the original baseline. This update is
a regression comparison on the same split, not a new independent test.

## Important experimental limits

- Historical Friday subset, not the full CIC-IDS2017 dataset. It does not include
  every proposed attack class. Inspect `artifacts/metrics.json` for the actual labels.
- A random row split shares capture conditions. Scores may be optimistic compared
  with day-held-out or external-network evaluation. This is a baseline experiment.
- Sampling and deduplication change class proportions. Low false-alarm counts in
  this test do not establish production performance.
- No claim of zero-day detection. Anomaly flags can reflect legitimate traffic.
- Recorded replay is in sample order, not original packet timing or live capture.
- There is no packet sniffer, traffic blocking, or firewall control.
- SHAP is a model explanation, not causal evidence.

## Files

- `engine.py`: cleaning, splits, four-model training, metrics, SHAP.
- `app.py`: Flask + Waitress service, CSV upload, background training, exports.
- `access.py`: remote session login, CSRF checks and shared reviews.
- `phone.py`: start/stop the optional HTTPS demo tunnel.
- `.private/`: generated access credentials and reviews database; excluded from Git.
- `templates/` and `static/`: responsive browser dashboard without a CDN.
- `artifacts/model.joblib`: locally generated trained bundle. Never load untrusted joblib files.
- `artifacts/metrics.json`: exact experiment results and limitations.
- `artifacts/predictions.csv`: all held-out predictions.
- `tests/test_pipeline.py`: leakage, metrics, anomaly thresholds and explanation checks.
- `GUIDE-ROMAN-URDU.md`: how to use and explain the project.
- `EXPERIMENT-RESULTS.md`: measured baseline results and verification limits.

## Command line

From PowerShell in this folder:

```powershell
.\.venv\Scripts\python.exe app.py --train --limit 30000
.\.venv\Scripts\python.exe app.py
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

For the separate research experiment, run this from the project root after the
three declared Friday Parquet files are available in `..\data`:

```powershell
.\.venv\Scripts\python.exe -m research.rf_search --output research/results/rf-gridsearch-local.json
.\.venv\Scripts\python.exe -m research.xgb_search --output research/results/xgb-gridsearch-local.json
```

Choose a new output filename for each run. The script verifies source checksums
and the saved split, fits only outer-training rows and writes JSON under
`research/results`. It does not score the outer validation/test partitions or
save a replacement application model. The XGBoost run also checks the saved RF
protocol's code and library versions before reusing its folds. See
[Step 3](docs/IMPLEMENTATION-STEP-03.md) and [Step 4](docs/IMPLEMENTATION-STEP-04.md)
for the protocols, results and limits.

To compare the frozen CV winners on the existing validation partition:

```powershell
.\.venv\Scripts\python.exe -m research.validation_compare --output research/results/validation-local.json
```

This separate command checks the [frozen plan](research/validation-plan.json),
refits only on outer training and scores validation. It records per-class errors,
compares predictions with the saved classifiers and applies the declared review
rule. It does not score test rows or replace application models. See
[Step 5](docs/IMPLEMENTATION-STEP-05.md) for the result and interpretation.

To rebuild the environment, use the local uv runtime (do not overwrite a running
environment). Set caches and temporary paths to D first:

```powershell
$env:UV_CACHE_DIR = 'D:\CyberSentinel-support\runtime\cache'
$env:UV_PYTHON_INSTALL_DIR = 'D:\CyberSentinel-support\runtime\python'
$env:TEMP = 'D:\CyberSentinel-support\temp'
$env:TMP = $env:TEMP
..\runtime\uv\uv.exe venv .venv --python 3.12
..\runtime\uv\uv.exe pip install --python .venv\Scripts\python.exe -r requirements.lock.txt
```

The local service binds to loopback only. POST requests require a per-process
session token. Labeled training CSV uploads are capped at 200 MB and stored under
`..\data\uploads`; inference scans are capped at 10 MB / 10,000 rows and their
saved results are private under `.private/scans`.
This is a local research server, not a hardened multi-user production deployment.

Primary implementation references:
- https://scikit-learn.org/stable/modules/generated/sklearn.neural_network.MLPRegressor.html
- https://shap.readthedocs.io/en/latest/generated/shap.TreeExplainer.html
- https://docs.astral.sh/uv/guides/install-python/

## Phone access from anywhere

Double-click **START-PHONE-ACCESS.cmd** or open **Phone** in the laptop dashboard
and select **Start phone access**. When connected, copy the HTTPS link or scan the
QR code, then enter the access password shown on the laptop. It works with mobile
data or another Wi-Fi network while the laptop is awake and online.

This is a temporary demo URL and can change when the connector restarts. It has
no uptime guarantee. Use **Stop phone access** to disconnect; closing a browser
tab does not stop the server. A permanent address and operation while this laptop
is off require a separately hosted Python service or named tunnel/account setup.

The laptop service binds only to 127.0.0.1:8765. A separate loopback listener on
8766 always requires remote sign-in and is the only tunnel target. Proxy headers
cannot bypass login. Sessions last 12 hours with Secure/HttpOnly/SameSite cookies;
login attempts are rate-limited, and mutations require a session token. Phone
connection settings and its password are available only on the local listener.
Do not share `.private/access.json`, which holds the generated password/signing key.

Cloudflared is pinned in `../runtime/cloudflared-source.json`; its GitHub release
SHA256 and Windows Authenticode signature were checked. The app uses Waitress for
both listeners. This is a personal research demo, not a multi-user security service.

References:
- https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/do-more-with-tunnels/trycloudflare/
- https://flask.palletsprojects.com/en/stable/deploying/waitress/
