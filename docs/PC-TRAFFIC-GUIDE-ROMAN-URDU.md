# Apne Windows PC ka traffic kaise check karna hai

Yeh guide is laptop ke `D:\CyberSentinel-support\project` setup ke liye hai.
Recording tumhare PC ki hoti hai; poore ghar/router ya kisi aur device ki nahi.
Ordinary browsing ka short sample lo. Results model predictions hain, malware
infection ya attack ka confirmed certificate nahi.

## Pehli baar: tools ready karo

1. Project folder kholo.
2. `SETUP-LAPTOP-TOOLS.cmd` double-click karo. Yeh isolated Scapy dependency,
   pinned Java sources/JAR hashes aur compiled converter verify karta hai.
3. `compiled: true` aaye to setup ready hai. Is laptop par Scapy 2.6.1 aur JDK 24
   verify kiye gaye hain. Java compiler aur runtime ek hi JDK se liye jate hain.
4. `START-CYBERSENTINEL.cmd` double-click karo. Browser mein
   [React scan page](http://127.0.0.1:8765/react/#scan) kholo.

Wireshark/Npcap ki is workflow ke liye zarurat nahi. Scapy ka
`No libpcap provider available` warning offline reader ke saath aa sakta hai;
successful CSV conversion ko is warning ki wajah se failed na samjho.

## Naya capture aur CSV

1. `START-LAPTOP-CAPTURE.cmd` par right-click → **Run as administrator** → Windows
   prompt mein **Yes** karo. PktMon capture ke liye administrator access chahiye.
2. Agle 60 seconds normal browsing karo. Background apps ka traffic bhi capture
   ho sakta hai. Terminal window ko waqt se pehle band mat karo.
3. Capture khud stop hoga. Ab launcher saved physical adapter choose karke ETL
   export aur CSV conversion chalayega.
4. Terminal mein **CSV ready:** aur file ka full path aayega. Feature count active
   model se match hoga; present model ke liye 68 hai. Flow count har run mein
   different ho sakta hai.
5. Latest successful CSV ka path hamesha
   `.private\laptop-traffic\latest-csv.txt` mein milta hai. Timestamp check karo:
   failed nayi conversion ke baad yeh purani successful file ka path ho sakta hai.

Har run apna folder banata hai. Purani recordings/results overwrite nahi hote.
This version mein capture ke baad conversion automatic hai; app mein CSV upload
tum khud select karte ho. Continuous monitoring background mein start nahi hoti.

## App mein result dekho

1. **Scan CSV** page mein **CSV file** choose karo.
2. `CSV ready` wala `CyberSentinel-Laptop-Traffic.csv` select karo.
3. **Run scan** dabao. Model dobara train nahi hoga.
4. **Recent scans** mein file select karke results reopen kar sakte ho.
5. **Show → Alerts** se flagged flows dekho. **Benign** se normal predictions.
6. Record ID, misal `SCAN-00001`, select karo: saved prediction, RF/XGBoost outputs,
   original feature values aur SHAP contributions nazar aayenge.
7. **Download CSV** se complete prediction table aur **PDF report** se report lo.

`BENIGN` ka matlab model ne is flow ko normal classify kiya. Is se PC malware-free
prove nahi hota. `Attack predicted` ka matlab model ki selected class attack hai.
`Review required` anomaly-based policy mein aa sakta hai; current main run ki
policy classifier-only hai. Model probability ko measured accuracy mat samjho.

## Capture ho gaya tha, conversion ruk gayi?

Dobara traffic record karna zaroori nahi. `FINISH-LAPTOP-CAPTURE.cmd` double-click
karo. Yeh latest **completed** capture convert karega. Failed/in-progress capture
ko chupke se purani recording se replace nahi karega.

Agar Wi-Fi aur Ethernet dono active hon, converter ek adapter guess nahi karega.
Message candidate IDs dega. Project folder mein terminal se chalao:

```powershell
.\FINISH-LAPTOP-CAPTURE.cmd --component-id 3
```

`3` sirf example hai; apne saved capture ke message wala ID use karo. Adapter ID
har PC ya session mein same hona zaroori nahi. One-adapter export duplicate
capture-point copies ko extra packets samajhne se bachata hai.

## Common errors

| Message/problem | Kya karo |
|---|---|
| Administrator access is required | Capture launcher ko right-click → Run as administrator se chalao. |
| `Name[0]:` prompt | Purani capture script chal rahi hai. Current launcher/script use karo; session name ab explicitly `PktMon` hai. |
| PktMon session already exists | Kisi aur active recording ko stop mat karo. Uske owner se check karo aur complete hone do. |
| Java/runtime/class version error | `SETUP-LAPTOP-TOOLS.cmd` rerun karo; valid JDK/`JAVA_HOME` use karo, old Java 8 JRE nahi. |
| Missing Scapy/source/JAR | Setup command rerun karo. Missing downloads ke liye internet chahiye; checksum mismatch ko ignore mat karo. |
| PowerShell 7 not found | PowerShell 7 install/PATH configure karo. Windows execution-policy protection ko disable mat karo. |
| No complete IPv4 TCP/UDP packets or no flows | Capture interval mein activity check karo; adapter/filter metadata dekho. Unsupported/IPv6-only traffic is converter se output nahi dega. |
| Missing required features | Original converter output upload karo; Excel mein columns rename/delete mat karo. |
| Site cannot be reached | `START-CYBERSENTINEL.cmd` chalao; `127.0.0.1:8765` isi PC ka address hai. |
| Old model explanation error | Saved scan aur current model run different hain; CSV current model se rescan karo. |

## Limitations aur file privacy

Sirf complete IPv4 TCP/UDP packets process hote hain. IPv6/fragments/unsupported
frames skip hote hain. Original Java writer single-packet flows omit karta hai.
60-second boundaries connections ko adhoora capture kar sakti hain. Full packets
capture hote hain lekin 128 MB circular cap busy network par older packets hata
sakti hai; stop counters aur existing capture filters inspect karne chahiye.

Raw `.etl`, `.pcapng`, packet metadata aur original flow output
`.private\laptop-traffic` mein rehte hain. Inhein GitHub par upload mat karo. Final
model CSV mein IP/source timestamps nahi, phir bhi traffic characteristics
private ho sakti hain. Dataset aur laptop extractor ka distribution equal prove
nahi hua; packet-to-CSV workflow chalna detection accuracy ka proof nahi.

Phone browser se local laptop capture start nahi hoti. Phone access app results
dekhne ka separate feature hai. Cloud-hosted app bhi tumhare PC ka network
automatically read nahi kar sakti; capture PC par hi karna hota hai.

## Doosre PC par

Fresh clone ke saath base Python environment, trained model, React build,
PowerShell 7 aur Java JDK bhi chahiye. Capture setup missing pinned sources/JARs
download kar sakta hai; Scapy installer ko local uv utility ya documented pip
setup chahiye. Clean-machine installation abhi independently tested nahi hai.
Sirf repository clone karke complete portability ka claim mat karo.

Packet export behavior ka reference:
[Microsoft PktMon ETL-to-PCAPNG](https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/pktmon-etl2pcap).
