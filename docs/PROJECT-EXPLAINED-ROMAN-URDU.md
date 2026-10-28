# CyberSentinel: poora project samjho

Shahraiz Haider (23) aur Ayan bin Tipu (45) · AI Lab  
Current implementation review: 28 October 2026

## 1. Project asal mein karta kya hai?

CyberSentinel network flows ki numerical features ko trained machine-learning
models se analyse karta hai. Har flow ke liye normal ya known attack category ki
prediction deta hai. Phir result, model probability aur SHAP explanation dikhata
hai, taake hum prediction ki wajah inspect kar saken.

Isay **network-flow intrusion-detection research prototype** kehna theek hai.
Yeh antivirus, automatic firewall ya guaranteed zero-day detector nahi. Is
version mein traffic block karne ka feature nahi hai.

Ek packet network par data ka chhota hissa hota hai. Ek flow related packets ka
summary hota hai: misal ke taur par ek connection ki duration, forward/backward
packet counts, payload lengths, timing aur TCP flags. Model ko ye numerical
summary milti hai; browser history, chat messages ya website ka readable text
model input nahi hota. Raw capture file mein sensitive data ho sakta hai, is
liye use private rakha jata hai.

## 2. Teen alag cheezein samajhna zaroori hain

| Mode | Input | Kya hota hai? |
|---|---|---|
| Recorded replay | Saved benchmark test flows | Dashboard purane records dikhata hai. Yeh live laptop capture nahi. |
| Scan CSV | Model ke required columns wali unlabeled CSV | Saved model prediction deta hai; training nahi hoti. |
| Laptop capture | Apne Windows PC ki short recording | Packets ko flows mein convert karke CSV scanner mein upload karte hain. |

Laptop capture ab timed batch workflow hai: capture rukne ke baad CSV banti hai.
Continuous live detection abhi is implementation ka hissa nahi.

## 3. System ka current map

```mermaid
flowchart LR
  A[Windows laptop traffic] --> B[PktMon: 60-second capture]
  B --> C[One physical adapter export]
  C --> D[Scapy metadata reader]
  D --> E[Pinned Java CICFlowMeter calculations]
  E --> F[68-column CSV]
  F --> G[React CSV upload]
  G --> H[Flask validation and saved-model inference]
  H --> I[Prediction and anomaly scores]
  I --> J[Saved results, SHAP and CSV/PDF]
  K[Research training and GridSearchCV] --> L[Recorded experiments]
  M[Trusted saved model bundle] --> H
```

React + Vite browser interface banate hain. Flask Python backend requests handle
karta hai. Main overview, CSV scans, saved-flow explanation aur experiment
results React mein hain. Replay, training lab, alert-review inbox aur detailed
comparison ki kuch screens original dashboard mein hain, jo navigation se
khulti hain. Next.js use nahi hua; React migration abhi partial hai.

## 4. Data kahan se aaya?

Main model CIC-IDS2017 ke Friday morning, DDoS aur PortScan captures ke public
Parquet conversion par trained hai. Source revision/hashes record kiye gaye
hain. Mirror ko original CSV archive se byte-for-byte independently compare
nahi kiya gaya.

| Main run ka item | Recorded value |
|---|---:|
| Source rows read | 703,245 |
| Uniform sample | 30,000 |
| Duplicate/conflicting inputs removed | 453 |
| Usable rows | 29,547 |
| Training | 17,728 |
| Validation | 5,909 |
| Test | 5,910 |
| Retained numerical features | 68 |

Main model ke labels **BENIGN, Bot, DDoS aur PortScan** hain. Isay har possible
attack ki pehchan ka system nahi keh sakte. Bot class mein total sirf 86 sampled
records hain; rare-class results ko ehtiyat se explain karna chahiye.

## 5. Training pipeline

Headers/labels normalize hote hain; identifiers, duplicate aur conflicting
inputs remove hote hain. Fixed seed 42 se approximately 60/20/20 stratified
train/validation/test split banta hai. Varying features training rows se select
hoti hain. Missing values ke medians training rows se learn hote hain. Signed-log
transform large values ka scale compress karta hai aur negative sign bachata hai.

Supervised models training partition par fit hote hain. Normal training flows se
scaler aur anomaly models fit hote hain. Validation par classifier, anomaly
thresholds aur alert policy choose hoti hai. Test par locked configuration ka
recorded result nikala jata hai. Is Friday test split ko earlier iterations mein
bhi inspect kiya gaya tha; ab isay fresh independent evaluation nahi kehte.

## 6. Chaar models ka role

| Model | Aasaan matlab | Current role |
|---|---|---|
| Random Forest | Kai trees ka combined decision | Supervised comparison model; 120 trees, depth 16, minimum leaf 2. |
| XGBoost | Successive trees prediction errors ko reduce karte hain | Active classifier; 100 trees, depth 5, learning rate 0.09. |
| Isolation Forest | Normal training flows se unusual points ka score | Score available; active policy mein extra anomaly alerts disabled. |
| Autoencoder | Normal inputs reconstruct karna seekhta hai | 68→32→8→32→68 network; reconstruction-error score available. |

Autoencoder `MLPRegressor` ko input=target de kar implement hua hai. Yeh OpenAI
API ya LLM nahi. Model inference local CPU par hota hai; API key required nahi.

Current policy **Classifier only** hai. Validation par anomaly alerts add karne
se false alarms barhe aur required improvement rule satisfy nahi hua. Is liye
four models hone ka matlab four-model voting ya har anomaly par alert nahi.

## 7. GridSearchCV ne kya change kiya?

Pehle models fixed settings par train hote thay. Research scripts ab selected
hyperparameters ki combinations ko three-fold cross-validation se compare karti
hain. Har fold mein preprocessing us fold ki training rows se fit hoti hai.
Validation/test rows search mein nahi jati. Selection metric macro-F1 hai.

| Search | Candidates | CV fits + refit | Best mean CV macro-F1 |
|---|---:|---:|---:|
| Random Forest | 8 | 24 + 1 | 0.926807 |
| XGBoost | 8 proposed + 1 baseline | 27 + 1 | 0.947329 |

Dono searches mein existing baseline settings best rahin. Baad ke frozen
validation comparison ne bhi current model retain kiya. Tuning implement hui,
lekin measured accuracy gain nahi mila. Yeh useful research result hai: model
replace karne ke liye evidence nahi tha. CV, validation aur test scores ko ek
hi score samajh kar mix nahi karna.

## 8. Results ko sahi tarah explain karna

Main saved run `20260929-171353` ke Friday test results:

| Metric | Random Forest | Active XGBoost |
|---|---:|---:|
| Multiclass accuracy | 99.7124% | 99.8816% |
| Macro-F1 | 0.910017 | 0.967488 |
| Binary attack recall | 99.5082% | 99.9180% |
| Benign flows par false alarms | 5 / 3,470 | 5 / 3,470 |
| Missed attacks | 12 / 2,440 | 2 / 2,440 |

Accuracy overall correct labels ka ratio hai. Precision batati hai flagged
attacks mein kitne asal attacks thay. Recall actual attacks mein se kitne detect
hue. Macro-F1 har class ko equal importance deti hai. False-alarm rate ka
denominator benign flows hota hai, tamam flows nahi.

Ek alag day-held-out experiment bhi already run hua: Monday/Tuesday/Friday se
training, Wednesday validation aur Thursday testing. Is separately fitted model
ki selected policy ne **304 mein se 0 attacks detect kiye**, aur 130 benign flows
flag kiye. Yeh active Friday model ka same test result nahi hai. Days disjoint
thay, magar chronological split nahi tha. Thursday result pehle inspect ho chuka
tha, is liye corrected rerun bhi fresh independent test nahi hai.

Is failure ko hide nahi karna: lab benchmark ka high score naye days, networks
aur unseen attack classes ke liye guarantee nahi bana.

## 9. SHAP aur probability

SHAP selected prediction mein har feature ka contribution explain karta hai.
Positive/negative contribution ko displayed class ke context mein samjho.
Baseline + tamam contributions = explained model output. Top 10 ke ilawa
remaining features ka residual bhi include hota hai.

XGBoost SHAP raw model-score units mein hai; Random Forest explanation probability
units mein display hoti hai. SHAP cause ya attack confirmation prove nahi karta.
Displayed model probability calibrated real-world accuracy nahi hai. Multiclass
prediction mein highest probability 50% se kam ho kar bhi selected class ho
sakti hai; app mein automatic 50% attack threshold nahi lagaya gaya.

## 10. Code kahan dekhna hai?

| Path | Responsibility |
|---|---|
| `frontend/src/main.jsx` | React overview/navigation |
| `frontend/src/ScanPage.jsx`, `FlowDetail.jsx` | Upload, saved results, explanation |
| `frontend/src/ExperimentsPage.jsx` | CV and validation evidence |
| `app.py`, `access.py` | Flask routes, sessions, request guards, review database |
| `engine.py` | Training, saved metrics and Tree SHAP |
| `scanner.py`, `scan_api.py` | Strict CSV validation, inference, private saved scans |
| `research/rf_search.py`, `xgb_search.py` | Isolated GridSearchCV experiments |
| `research/validation_compare.py` | Declared validation comparison |
| `tools/laptop_capture/` | Local packet-to-flow conversion and setup |
| `reports.py` | PDF reports |

Saved scans CSV/JSON files mein hain; replay alert-review marks SQLite mein hain.
Model bundle `artifacts/model.joblib` hai. Browser ko model file ya private access
credentials nahi bheje jate. Uploaded CSV training trigger nahi karti.

## 11. Ab kya present kar sakte ho?

Working local app, React pages, recorded research comparisons, saved scan/SHAP,
CSV/PDF export aur apne PC ki timed capture conversion demonstrate kar sakte ho.
User-facing steps [PC traffic guide](PC-TRAFFIC-GUIDE-ROMAN-URDU.md) mein hain.
Bolne ka sequence [presentation guide](PRESENTATION-GUIDE-ROMAN-URDU.md) mein hai.
Verified checks aur remaining boundaries [cross-check report](PROJECT-CROSSCHECK-2026-10-28.md)
mein hain. Permanent hosting ko live tab kehna jab deployment aur HTTPS checks
complete hon; local success uska substitute nahi.

## References

Implementation numbers `artifacts/metrics.json`, `artifacts/evaluation.json` aur
checked `research/results/` reports se liye gaye hain.
[Original dataset](https://www.unb.ca/cic/datasets/ids-2017.html) flow labels aur
capture context describe karta hai. [GridSearchCV documentation](https://scikit-learn.org/stable/modules/generated/sklearn.model_selection.GridSearchCV.html)
parameter-grid search aur cross-validation ka official reference hai.
