# CyberSentinel ko kaise present karna hai

Shahraiz Haider — Roll 23 · Ayan bin Tipu — Roll 45 · AI Lab  
Suggested duration: 8–10 minutes, phir questions.

Yeh bolne aur demo ka guide hai. Actual work division wahi batao jo tum dono ne
kiya; neeche speaking roles suggestion hain, contribution history ka claim nahi.

## Demo se pehle

App start karke React overview, Scan CSV aur Experiment results check karo.
Saved real laptop scan ready rakho. Fresh capture dikhani ho to setup pehle verify
karo; 60-second recording ke dauran architecture explain kar sakte ho. Model
retrain ya GridSearchCV presentation ke beech rerun karna zaroori nahi; recorded
checked reports dikhana repeatable hai. CSV/PDF report local backup rakho.
Password, raw packet contents aur personal capture files screen-share mein expose
mat karo. Internet na chale to local dashboard aur saved results use karo.

## 0:00–0:45 — opening

“Assalam-o-Alaikum. Hamara project CyberSentinel hai. Iska purpose network-flow
features se suspicious traffic ki predictions lena aur unki wajah inspect karna
hai. Humne supervised models compare kiye, anomaly scores evaluate kiye, aur
results ko web application mein inspect karne ka workflow banaya hai.”

Iske baad ek sentence: “Yeh research prototype hai. Is version mein traffic
automatically block nahi hoti.”

## 0:45–1:45 — problem aur system map

“Network par bohat se packets hote hain. Hum related packets ko flow summary
mein convert karte hain: duration, packet lengths, packet count aur timing.
Python backend in features par saved model chalata hai. React interface result,
history aur explanation dikhata hai.”

[Project explanation ka current diagram](PROJECT-EXPLAINED-ROMAN-URDU.md) dikhao.
Capture → features → CSV → model → explanation ko trace karo. Training aur normal
CSV scan ko alag explain karo. Frontend React + Vite hai, Next.js nahi.

## 1:45–3:00 — dataset aur model choices

“Main run Friday CIC-IDS2017 subset par hai. 30,000 sampled rows clean hone ke
baad 29,547 reh gayin. Train/validation/test roughly 60/20/20 hain. Model 68
numerical features use karta hai aur BENIGN, Bot, DDoS, PortScan labels predict
karta hai. Missing-value medians training data se learn hote hain.”

RF aur XGBoost ko supervised comparison batao. Isolation Forest aur autoencoder
normal traffic se anomaly scores learn karte hain. “Current selected model
XGBoost hai. Validation par extra anomaly alerts se false alarms barhe, is liye
classifier-only policy retain hui.”

## 3:00–4:15 — GridSearchCV aur visible changes

**Experiment results** kholo. RF ke 8 aur XGBoost ke 9 candidates dikhao.

“Humne manual settings ko bounded GridSearchCV experiments se compare kiya.
Har candidate three-fold CV se guzra. Preprocessing har fold ke training portion
par fit hui. RF mein 24 CV fits aur XGBoost mein 27 hue, plus har search ka refit.
Selection macro-F1 par hui. Existing baseline settings hi best rahin, is liye
improvement claim karke model replace nahi kiya.”

CV aur validation tabs ka difference dikhao. Best CV macro-F1 RF 0.926807,
XGBoost 0.947329 hai. “Tuning ka result zero gain bhi ho sakta hai; yahan uski
evidence recorded hai.” GitHub par Step 1–8 change notes ka before/after example
dikhao: plain record ID se clickable SHAP inspector; external flow preparation
se laptop capture converter tak. Commit history ko cosmetic line changes ka
substitute mat banao; actual behavior aur checks dikhao.

## 4:15–6:45 — practical demo

**Scan CSV** → apni prepared CSV select → **Run scan** → saved result select.
Pehle counts aur model run dikhao. Phir Alerts filter, record ID, aur SHAP kholo.

“Yeh mere laptop ki captured traffic se nikle flow features hain. Is input mein
attack labels nahi hain, is liye hum prediction show kar rahe hain, measured
accuracy nahi. Probability model ka output hai. SHAP batata hai kaun se features
is prediction mein contribute karte hain; yeh attack ka proof nahi.”

Jo actual count screen par aaye wahi bolo; har capture mein same prediction
expect mat karo. Alerts na hon to Benign record ki explanation bhi valid demo
hai. PDF report download dikhao, phir Recent scans se same result reopen karo.

## 6:45–8:00 — results aur limitation

“Saved Friday test par active XGBoost ki accuracy 99.8816% aur macro-F1 0.967488
thi. Binary level par 2,440 attacks mein 2 miss hue aur 3,470 benign flows mein
5 false alarms thay. Yeh limited lab sample aur previously inspected split ka
result hai.”

“Alag day-held-out experiment mein selected policy ne Thursday ke 304 attacks
mein se koi detect nahi kiya. Is se pata chalta hai ke high random-split score
new attack classes ki guarantee nahi. Is limitation ko report mein explicitly
rakha hai.”

Rare Bot class, historical data aur laptop extractor differences ko briefly
mention karo. Accuracy slide par limitation bolne ke liye last second ka wait
mat karo. Anomaly models ke main Friday test attack recall zero tha; unhein
successful zero-day detection keh kar present nahi karna.

## 8:00–9:00 — implementation aur closing

“React se overview, scans, saved explanations aur experiment reports inspect
hote hain. Flask validation/inference handle karta hai. Saved scans local
CSV/JSON mein aur replay review marks SQLite mein hain. Capture data private
rehti hai. Automated checks cover data boundaries, prediction identity, errors,
authentication aur conversion.”

“Agla research challenge untouched external-network evaluation aur false-alarm
trade-offs hain. Product side par continuous capture aur remaining dashboard
screens ki React migration further work ho sakti hai. Hum current evidence se
jitna prove hota hai utna hi claim karte hain.”

## Do presenters ka suggested handoff

Shahraiz opening, problem, architecture aur data samjha sakta hai. Ayan model
comparison, GridSearchCV aur limitations samjha sakta hai. Live demo dono mein
se jo workflow confidently chala sake woh kare. Har member ko whole pipeline,
active classifier, source of results aur limitations samajhni chahiye.

## Likely viva questions

| Question | Seedha jawab |
|---|---|
| ML use kyon ki? | Numerical flow patterns se categories compare karne aur errors measure karne ke liye; universal reliability assume nahi ki. |
| React kyon? | Component-based pages, shared request state aur saved-result interaction maintain karne ke liye. Browser mein HTML/CSS phir bhi render hoti hai. |
| Next.js kahan hai? | Use nahi kiya. React + Vite choose kiya, existing Flask backend retain kiya. |
| GridSearchCV kya hai? | Declared hyperparameter combinations ko CV folds par compare karke chosen scoring metric se best select karta hai. |
| Train, validation, test mein farq? | Train learning; validation selection/thresholds; test locked setup ki evaluation. Current test pehle inspect hua hai, is liye fresh claim nahi. |
| Data leakage se kaise bache? | Duplicate handling, separate indices, train/fold-local fitted preprocessing; tests ensure reserved outer rows search fitting mein nahi jate. |
| XGBoost active kyon? | Recorded validation macro-F1 RF se behtar thi; later experiments ne replacement justify nahi kiya. |
| Tuning se kitna improvement? | Declared grids mein baseline se gain zero. Current model unchanged. |
| Chaar models ko vote karwate ho? | Nahi. One selected classifier; anomaly scores evaluated separately, active policy classifier-only. |
| Autoencoder ka framework? | Scikit-learn MLPRegressor, input ko hi reconstruction target banaya; 68-32-8-32-68 architecture. |
| 99% model probability matlab 99% real accuracy? | Nahi. Uncalibrated per-record output hai; accuracy labeled evaluation se measure hoti hai. |
| SHAP kya prove karta hai? | Model output ki feature contribution, real-world cause ya attack confirmation nahi. |
| Naya attack label detect hoga? | Classifier trained label set ke bahar naya naam invent nahi karta. Unknown-class reliability prove nahi hui. |
| Live packets hain? | Replay recorded test data hai. Laptop workflow real timed capture hai jo stop ke baad batch scan hoti hai. |
| PC safe hai agar sab Benign aaye? | Is sample par model ka result hai; complete PC security assessment nahi. |
| Raw PCAP direct upload ho sakti hai? | App flow-feature CSV leti hai. Capture converter packet data se woh CSV banata hai. |
| Label column kyon nahi chahiye? | Inference mein model predict karta hai. Label evaluation/training ke liye hota hai; scan route usay ignore karta hai. |
| Phone/cloud PC traffic capture karega? | Nahi. Capture local Windows PC par hoti hai; phone/cloud result-view/upload interface hai. |
| Sab screens React mein hain? | Overview, scan/SHAP aur experiments React mein hain; kuch operational screens original dashboard par hain. |
| 96 passing tests ka matlab production secure hai? | Nahi. Yeh documented behavior ki automated checks hain; full security audit ya unseen-network accuracy proof nahi. |

## Ek minute ka version

“CyberSentinel ek network-flow research application hai. Hum CIC-IDS2017 data
par Random Forest aur XGBoost compare karte hain, Isolation Forest aur autoencoder
ke anomaly scores evaluate karte hain, aur selected prediction SHAP se explain
karte hain. React frontend se CSV scans aur experiment results inspect hote
hain. RF/XGBoost GridSearchCV implement hui, magar baseline settings best rahin.
Apne laptop ki short capture ko model-compatible CSV mein convert karne ka
workflow bhi hai. Friday benchmark strong hai, lekin separate Thursday test
unseen attacks par fail hua; is liye hum production ya zero-day detection ka
claim nahi karte.”
