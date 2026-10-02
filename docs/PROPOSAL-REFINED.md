# CyberSentinel Project Proposal

## Explainable Network Intrusion Detection Using Machine Learning

**Submitted by:** Shahraiz Haider — Roll No. 23; Ayan bin Tipu — Roll No. 45  
**Course:** AI Lab  
**Submitted to:** Mr Mehmood ul Haq  
**Revision date:** 3 October 2026

## 1 Overview and problem statement

CyberSentinel is proposed as a web application for studying network intrusion detection through machine learning. We plan to use CIC-IDS2017 flow records to compare Random Forest and XGBoost classifiers with Isolation Forest and a compact neural autoencoder. Users will be able to submit compatible CSV files, inspect predictions and explanations, and download results for review.

The proposal now includes GridSearchCV for systematic hyperparameter tuning and React with Vite for the frontend. These choices address two practical needs: selecting model settings through recorded experiments and organising the interface into reusable components. Flask will provide the Python API for inference and reporting.

A prediction such as “attack” is difficult to assess without knowing how it was produced and how often similar decisions are wrong. A high overall accuracy can conceal missed attacks or excessive false alarms. Results can also depend on capture conditions shared between training and test records. The project will therefore examine error counts, class coverage and performance across evaluation protocols, rather than rely on one headline score.

Our intended outcome is an understandable AI Lab prototype, supported by reproducible experiments. This proposal describes planned work and expected outputs. It does not claim an achieved accuracy, a successful deployment or guaranteed protection against unfamiliar attacks.

## 2 Objectives and proposed scope

We will work towards four objectives:

1. Prepare a documented dataset, preprocessing pipeline and evaluation protocol.
2. Compare baseline and tuned classifiers, including whether anomaly signals justify additional alerts.
3. Explain individual classifier predictions using the model that produced them.
4. Build a responsive React interface for uploads, results, model comparisons and exports.

| Candidate | Planned role |
|---|---|
| Random Forest | Supervised reference model for numerical flow features. |
| XGBoost | Boosting-based alternative evaluated under the same conditions. |
| Isolation Forest | Benign-trained anomaly scoring for unusual flow patterns. |
| Neural autoencoder | Reconstruction-based anomaly scoring with a small CPU-friendly network. |

The core workflow will accept numerical flow records with a declared schema. An analysis upload will not require a label and will not retrain the model. Users will be able to search and filter results, inspect a flow, mark it reviewed and download CSV or PDF reports. A review mark will indicate human inspection, not a confirmed attack.

The scope will include a local research application and an optional authenticated online demonstration. Live packet capture, automatic blocking, malware removal and enterprise administration will remain outside scope. Unlabeled uploads will show predictions, not unsupported accuracy figures.

### Frontend choice

We propose React with Vite rather than a manually managed collection of page scripts. React will organise the interface into components such as Navigation, ScanUpload, ResultsTable, ModelComparison and ExplanationPanel. Vite will provide the development and production build workflow [3, 4].

Next.js was also considered. It offers a React framework with server and client components [5]. For this proposal, a browser dashboard communicating with a Python API appears sufficient. React with Vite will let us keep the first implementation focused; Next.js can be reconsidered if server-rendered pages or other framework capabilities become a defined requirement. React will still use JavaScript and CSS, with component-based organisation rather than direct DOM updates spread across scripts.

## 3 Methodology and system design

### Data preparation

CIC-IDS2017 will be the main research dataset [6]. We will record file origins, revisions where available, checksums, labels and capture-day information. A converted mirror, if used, will be distinguished from the original dataset.

Cleaning will document missing values, non-finite values, duplicates and conflicting labels. Identifiers and direct labels will be excluded from the model inputs. Feature-equivalent overlap between partitions will be checked. Sampling may be bounded to suit the available laptop, with retained class counts reported.

### GridSearchCV plan

GridSearchCV evaluates specified parameter combinations using cross-validation [1]. We will apply a small, declared search to the supervised classifiers, using only the outer training partition. Imputation and other learned preprocessing will sit inside a scikit-learn Pipeline so each fold fits them using its own training rows [2].

The starting proposal is three-fold stratified cross-validation for the random-split baseline, subject to class support. In experiments with suitable capture groups, group-aware folds will be used where feasible. The class distribution of every fold will be checked before running a search. Infeasible groups will be documented and the protocol revised explicitly, rather than silently mixing records.

| Model | Proposed development grid | Candidate count |
|---|---|---:|
| Random Forest | n_estimators: 80, 120; max_depth: 8, 16; min_samples_leaf: 2, 4 | 8 |
| XGBoost | max_depth: 3, 5; learning_rate: 0.05, 0.10; subsample: 0.80, 1.00; n_estimators fixed at 100 | 8 |

Three folds would require 24 candidate fits per classifier, or 48 in total, plus final refits and baseline runs. These are proposed settings and workload estimates, not completed experiments. Search concurrency will start at one worker to control memory. Macro-F1 will guide classifier tuning, while recall, false-alarm rate and runtime will support the wider comparison. Candidate scores, score variation, selected parameters and fit times will be retained.

After the search, each chosen pipeline will be refitted on the permitted outer training data. A separate validation partition will support classifier and alert-policy selection. The final test will assess the locked configuration. Isolation Forest and the autoencoder will be trained on benign training data, with thresholds chosen from validation data; they will not be forced into a supervised GridSearchCV scoring setup without a justified objective.

### Architecture

The basic map separates model development from user analysis:

- **Model development:** dataset audit → fixed partitions → pipeline and GridSearchCV → validation and policy selection → locked test evaluation → versioned model bundle.
- **User analysis:** React interface → authenticated Flask API → schema validation → saved-model inference and SHAP → private results and exports.

SQLite will hold scan and review metadata; private files will hold larger result data and trusted model artifacts. Scans will retain a model identifier so explanations cannot silently use a different model. The production plan will serve the built React assets and API from one origin. The proposed modules and data flow are expanded in [the basic project map](PROJECT-MAP.md).

## 4 Evaluation and acceptance criteria

A stratified 60/20/20 train, validation and test split will provide the baseline where class counts permit. A separate capture-day protocol will investigate transfer between collection conditions, preferably chronologically. Exact assignments will follow the dataset audit and be fixed before tuning. Families absent from training will be distinguished from known-family classification.

Baseline and tuned models will use the same declared partitions. We will report precision, attack recall, F1, macro-F1, confusion matrices, class support, benign false-alarm rate, inference time and memory use. Accuracy will be supplementary. Anomaly combinations will be compared with classifier-only operation to establish whether additional detections justify additional false alarms.

GridSearchCV will not guarantee better final-test performance. The evaluation will record improvements, regressions and tradeoffs. Test-informed changes will be labelled exploratory until assessed on an untouched holdout. SHAP explanations will describe model output rather than establish causal evidence of an intrusion [7].

Acceptance checks will verify that valid CSVs produce consistent results, invalid schemas produce clear errors and inference leaves model artifacts unchanged. API results will be compared with direct model predictions. Tests will check authentication, saved history, model-version consistency and readable exports. React components will include loading, empty and error states and will be reviewed at phone width.

Remote access will use HTTPS and authenticated sessions. Secrets and private uploads will stay outside source control. File size, row count and numerical values will be validated. Hosted training and administrative connection controls will be disabled. CPU and storage limits will be measured before choosing a demonstration host.

## 5 Work plan and expected outcomes

| Weeks | Planned work | Reviewable evidence |
|---|---|---|
| 1–2 | Research methods, refine scope, create project map, audit data and freeze partitions. | Proposal, architecture and data audit. |
| 3–4 | Implement baseline models, Pipeline and GridSearchCV; investigate anomaly scoring. | Search results and baseline comparison. |
| 5–6 | Implement Flask inference and the first React upload/results workflow. | One working end-to-end analysis path. |
| 7–8 | Add model comparisons, explanations, history and exports. | Component, API and usability checks. |
| 9–10 | Run locked evaluation, assess hosting and prepare the report. | Error analysis and demonstration. |

The first implementation milestone will be a small vertical slice: a React upload screen submitting a schema-valid CSV to Flask and displaying results from a trusted model. This will establish the API contract before the remaining screens are expanded.

Expected deliverables will include the application, reproducible model artifacts, GridSearchCV experiment records, the basic map and an evaluation report. Each meaningful change will record the problem, expected benefit, acceptance check and actual result in GitHub. Interface improvements will be described as usability work; detection improvements will require measured evidence.

### References

1. Scikit-learn, [GridSearchCV](https://scikit-learn.org/stable/modules/generated/sklearn.model_selection.GridSearchCV.html).
2. Scikit-learn, [Common pitfalls and recommended practices](https://scikit-learn.org/stable/common_pitfalls.html).
3. React, [Add React to an existing project](https://react.dev/learn/add-react-to-an-existing-project).
4. Vite, [Getting started](https://vite.dev/guide/).
5. Next.js, [Server and client components](https://nextjs.org/docs/app/getting-started/server-and-client-components).
6. I. Sharafaldin, A. H. Lashkari and A. A. Ghorbani, “Toward Generating a New Intrusion Detection Dataset and Intrusion Traffic Characterization,” ICISSP, 2018. [CIC-IDS2017 dataset](https://www.unb.ca/cic/datasets/ids-2017.html).
7. S. M. Lundberg and S.-I. Lee, “A Unified Approach to Interpreting Model Predictions,” NeurIPS, 2017. [Paper](https://arxiv.org/abs/1705.07874).

Method and framework documentation reviewed on 3 October 2026.
