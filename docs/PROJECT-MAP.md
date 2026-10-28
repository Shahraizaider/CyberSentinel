# CyberSentinel Basic Project Map

**Prepared by:** Shahraiz Haider (23) and Ayan bin Tipu (45)  
**Course:** AI Lab  
**Instructor:** Mr Mehmood ul Haq  
**Date:** 3 October 2026

This map describes the proposed system design. It is a planning document, not evidence that the React migration or GridSearchCV experiments have been completed. See the [refined proposal](PROPOSAL-REFINED.md) for scope, evaluation and references.

For the implemented system, read the [current architecture and explanation](PROJECT-EXPLAINED-ROMAN-URDU.md)
and [cross-check report](PROJECT-CROSSCHECK-2026-10-28.md). This original proposal
map is retained as a dated design record; its future-tense sections are not a
current completion checklist.

## 1 System map

```mermaid
flowchart TB
  User["Student or reviewer on laptop or phone"]
  subgraph Frontend["React frontend built with Vite"]
    UI["Navigation and page components"]
    Views["Dashboard · CSV upload · Results"]
    Detail["Model comparison · SHAP detail · Reports"]
    Client["Shared API client and request state"]
    UI --> Views
    UI --> Detail
    Views --> Client
    Detail --> Client
  end
  subgraph Backend["Python Flask API"]
    Access["Session authentication and request checks"]
    Validate["CSV schema and numerical validation"]
    Predict["Inference with the saved model"]
    Explain["SHAP and report generation"]
    Access --> Validate --> Predict --> Explain
  end
  subgraph Storage["Private application storage"]
    Model["Trusted versioned model bundle"]
    DB["SQLite scan and review metadata"]
    Files["Private scan results and exports"]
  end
  User --> UI
  Client -->|"HTTPS requests"| Access
  Explain -->|"JSON results or report download"| Client
  Model -->|"Load fitted preprocessing and models"| Predict
  Model -->|"Matching model version"| Explain
  Predict -->|"Store scan identity and status"| DB
  Predict -->|"Save results"| Files
  Explain -->|"Read scan metadata"| DB
  Explain -->|"Read saved results"| Files
```

**Deployment boundary:** React's production assets and Flask's API are planned to share one origin. The browser will not load Python models or database credentials. Development will use a Vite server with API forwarding to Flask. Model training will remain a local research operation, separate from public uploads.

## 2 Model development map

```mermaid
flowchart TD
  Data["CIC-IDS2017 source files"]
  Audit["Audit labels, capture groups, missing values and duplicate inputs"]
  Split["Declare outer training, validation and test partitions"]
  Train["Outer training data only"]
  CV["GridSearchCV for RF and XGBoost"]
  Fold["Within each fold: fit preprocessing on fold-training rows"]
  Score["Evaluate candidates on fold-validation rows"]
  Refit["Choose by CV macro-F1 and refit on outer training"]
  Anomaly["Fit Isolation Forest and autoencoder on benign training data"]
  Validate["Outer validation: classifier choice, anomaly thresholds and alert policy"]
  Lock["Lock configuration"]
  Test["Final outer test: metrics, confusion matrix and error analysis"]
  Bundle["Versioned bundle and experiment record"]
  Data --> Audit --> Split
  Split --> Train
  Train --> CV --> Fold --> Score --> Refit
  Train --> Anomaly
  Refit --> Validate
  Anomaly --> Validate
  Split -->|"Validation partition"| Validate
  Validate --> Lock --> Test --> Bundle
  Split -->|"Test partition"| Test
```

No test scores will be fed back into the tuning loop. Changes informed by test results will be labelled exploratory and require another untouched evaluation before a new generalisation claim.

The first proposed grid has eight RF candidates and eight XGBoost candidates. With three CV folds, this means **48 candidate fits**, plus refits and baseline runs. Search will start with one worker, not unrestricted parallel execution. Fold feasibility and class support must be checked first. Group-aware CV will be considered for suitable capture groups; it will not silently replace a declared grouped protocol with shuffled folds.

## 3 Screen and component map

| Screen | Main components | Intended action |
|---|---|---|
| Sign in | LoginForm, ErrorMessage | Start an authenticated session. |
| Overview | SummaryCards, MetricsPanel, Navigation | Inspect the selected model and recorded research context. |
| Scan CSV | ScanUpload, SchemaHelp, UploadStatus | Validate and submit a file without retraining. |
| Results | ResultsTable, SearchFilter, Pagination | Inspect, filter and page through a saved scan. |
| Flow detail | PredictionSummary, ExplanationPanel | Show classifier output and matching SHAP contributions. |
| Model comparison | ModelMetrics, SearchResults, ConfusionMatrix | Compare baselines, tuning settings and evaluation results. |
| History and reports | ScanHistory, ReviewControl, ExportActions | Revisit scans and download evidence. |

Every data-driven screen will have loading, empty, success and error states. Search and pagination will be shared components where behaviour matches. Login state and request handling will be kept in a common API layer instead of copied into each page.

## 4 Proposed API and storage responsibilities

These are interface design targets. Existing routes will be reviewed for compatibility before implementation; the table does not claim that all routes already exist.

| API area | Proposed contract | Owner |
|---|---|---|
| Session | Sign in, session status and sign out; consistent unauthorised responses. | Flask access layer |
| Scan creation | Accept a bounded CSV; return a scan identifier or structured validation errors. | Validation and inference services |
| Results | Return scan metadata plus paged records, filters and model identity. | Scan service |
| Explanation | Accept scan and row identifiers; check model version; return feature contributions. | Explanation service |
| Models | Return declared metrics, model settings and CV search summaries. | Read-only model metadata service |
| Review | Save or reverse review state without changing the predicted label. | Review service |
| Export | Return CSV or PDF tied to the requested scan/model. | Reporting service |

Proposed data relationships:

```mermaid
erDiagram
  MODEL_RUN ||--o{ SCAN : produces
  SCAN ||--o{ FLOW_RESULT : contains
  FLOW_RESULT ||--o| REVIEW : may_have
  MODEL_RUN {
    string model_id PK
    string artifact_hash
    string feature_schema
    string search_summary_path
    string evaluation_protocol
  }
  SCAN {
    string scan_id PK
    string model_id FK
    datetime created_at
    int row_count
    string results_path
  }
  FLOW_RESULT {
    string scan_id FK
    int row_index
    string predicted_label
    boolean alert
    float model_score
  }
  REVIEW {
    string scan_id FK
    int row_index
    boolean reviewed
    datetime updated_at
  }
```

A flow is identified by the pair **(scan_id, row_index)**. A review will be unique to that pair. The diagram represents logical relationships; large row-level results may live in private files rather than SQLite. Model files, private uploads and secrets will not be sent to the frontend or committed as user scan data.

## 5 First implementation milestone

The first milestone will be one working path:

1. Build a React page containing navigation and a CSV upload component.
2. Connect it to an authenticated Flask scan endpoint.
3. Display validated predictions in a reusable results table.
4. Verify clear invalid-file errors, consistent model identity and unchanged model artifacts after inference.

This small end-to-end workflow will be reviewed before adding the remaining screens. In parallel, a separate development script will run the bounded GridSearchCV experiment and save candidate scores, selected settings, timing and the dataset protocol. It will not replace the operational model automatically.

## 6 Suggested source organisation

```text
frontend/
  src/
    pages/
    components/
    api/
    hooks/
    styles/
backend/
  routes/
  services/
    validation/
    inference/
    explanations/
    reporting/
research/
  data_audit/
  pipelines/
  search/
  evaluation/
tests/
  frontend/
  api/
  research/
docs/
  PROPOSAL-REFINED.md
  PROJECT-MAP.md
```

This is a proposed organisation, not an instruction to move all existing files immediately. The migration will preserve working behaviour and extract modules only when the change has a clear purpose.

## 7 Review checklist

- The frontend decision explains why React + Vite is sufficient and when Next.js would merit reconsideration.
- GridSearchCV fits preprocessing within each fold and leaves outer validation/test data outside its search.
- Baseline and tuned classifiers use comparable partitions; search results include failed or slower candidates.
- The map shows both training and inference, with model identity carried into scans and explanations.
- Progress records distinguish measured detection changes from interface improvements.
- The proposal and map remain plans; no achieved accuracy or completed migration is claimed.

