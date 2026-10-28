# CyberSentinel — tumhara project

Current detailed guides: [poora project](docs/PROJECT-EXPLAINED-ROMAN-URDU.md),
[apne PC ka traffic](docs/PC-TRAFFIC-GUIDE-ROMAN-URDU.md),
[presentation aur viva](docs/PRESENTATION-GUIDE-ROMAN-URDU.md), aur
[verified cross-check](docs/PROJECT-CROSSCHECK-2026-10-28.md).

## Kaise chalana hai

`START-CYBERSENTINEL.cmd` par double-click karo. Dashboard browser mein khulega.
Overview par **Start replay** dabao. Yeh saved test data hai, tumhare laptop ka
live internet traffic nahi. Kisi flow par click karo: model ka result, anomaly
scores aur SHAP ki explanation nazar aayegi.

**Training lab** se models dobara train kar sakte ho. Pehle 30,000 rows ka option
theek hai. CSV upload optional hai: dataset pehle se D drive par hai.

## Core samjho

**Scan CSV** naya tab hai. Is mein Label ke baghair flow-features CSV upload karo;
model dobara train nahi hota. Schema download se required columns mil jayenge.
"Try a recorded example" sirf purane test records ki chhoti example hai. Upload
ke baad history se file kholo, predictions dekho aur Explain se SHAP dekho.
CSV results aur PDF report dono download kar sakte ho.

Upar **PDF report** poore experiment ki report deta hai. **Models** ke neeche
Thursday stress test hai: 304 attacks mein se 0 detect hue. Iska matlab Friday
ka high score unseen attack types ke liye guarantee nahi hai. Yeh limitation
presentation mein bhi saaf batao.

Permanent Render hosting abhi deploy nahi hui. Filhal Phone access ke liye
laptop on aur internet connected rehna zaroori hai. Prepared deployment ZIP
`D:\CyberSentinel-support\deployment\cybersentinel-render.zip` mein hai.

Network flow related packets ka summarized record hota hai. Duration, packet
counts, packet sizes aur timing jaisi numerical features model ko milti hain.

- **Random Forest:** kai decision trees mil kar normal ya known attack ka label dete hain.
- **XGBoost:** Random Forest ke saath compare hota hai; validation macro F1 ka winner dashboard chalata hai.
- **Isolation Forest:** normal examples se mukhtalif records ko anomaly score deta hai.
- **Autoencoder:** normal flow ko compress karke reconstruct karta hai. Bara reconstruction
  error unusual behavior ka signal ho sakta hai.
- **SHAP:** batata hai selected model ke is specific prediction ko kaun se features upar ya neeche le gaye.

Selected classifier attack predict kare to alert banta hai. Anomaly se extra alert
tab enable hota hai jab validation mein F1 behtar ho aur false alarms 0.5% tak rahen.
Abhi XGBoost aur classifier-only policy select hue hain. Anomaly scores phir bhi
inspect kar sakte ho; anomaly ka matlab confirmed attack nahi.

## Sir ko ek minute mein

Sir, CyberSentinel recorded network-flow features par known attack categories
classify karta hai aur unusual records flag karta hai. Main Random Forest aur
XGBoost ka same data split par comparison karta hoon. Isolation Forest aur neural
autoencoder normal training traffic par learn karte hain. Validation data se
thresholds set hote hain. Separate test data par recall, F1 aur false alarms
measure karta hoon. Selected classifier ke predictions SHAP se explain hote hain.
Is version ka test split pehle bhi dekha gaya tha; yeh regression comparison hai.
Dashboard recorded traffic replay aur alerts dikhata hai.

## Metrics ka matlab

- Precision: jo attacks flag hue, un mein kitne asal attacks thay?
- Recall: asal attacks mein se kitne pakray gaye?
- F1: precision aur recall ka combined measure.
- Macro F1: har class ko barabar weight deta hai, rare class ko chhupata nahi.
- False-alarm rate: benign test flows mein se kitne galti se flag hue?
- Confusion matrix: actual label aur predicted label ka comparison.

**Accuracy ko akela mat quote karna.** Model comparison page par actual measured
results dekho. Dataset subset aur random split ki limitation bhi batao.

## Agle research experiments

Active model Friday ke limited dataset par hai. Full-week sampled day-held-out
evaluation already hui hai; uska negative Thursday result upar diya hai.
Untouched external-network evaluation aur declared threshold trade-offs abhi
research follow-ups hain. Is build ko production firewall ya zero-day detector
mat kehna.

## Phone se kahin se bhi kholo

1. D drive ke project folder mein **START-PHONE-ACCESS.cmd** double-click karo.
2. Laptop dashboard ke **Phone** tab mein link aur password nazar aayenge.
3. Phone camera se QR scan karo ya link browser mein kholo. Mobile data bhi chalega.
4. Laptop par dikhaya gaya password enter karo.
5. Phone ke neeche navigation hai. Alerts review karo; laptop par bhi sync honge.

Laptop ON, awake aur internet se connected rehna chahiye. Yeh temporary HTTPS
link hai; connector restart par link badal sakta hai. Browser tab band karne se
server band nahi hota. Phone tab mein **Stop phone access** se link band karo.
Password kisi aur ko mat dena. Permanent 24/7 hosting abhi setup nahi hai.

Dark mode ke liye header ka gol theme button dabao. **Show all** se replay ka
intezar kiye baghair tamam test flows search kar sakte ho. **Reviewed** tab se
purana review undo kar sakte ho.

XGBoost ki SHAP bars raw model score ke units mein hain, percentage points nahi.
Model probability alag dikhai jati hai.
