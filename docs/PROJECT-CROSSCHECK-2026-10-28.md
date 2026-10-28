# Project cross-check: 28 October 2026

The current local implementation was reviewed against its code, saved model,
checked experiment reports, automated tests and live local HTTP behavior. This
is a bounded functional/reproducibility review, not a penetration test or a new
independent detection-accuracy evaluation.

## Checks completed

| Area | Evidence | Result |
|---|---|---|
| Python application/research | `python -m unittest discover -s tests -p 'test_*.py' -v` | 70 passed; 18.701 seconds |
| React API/identity/formatting | `node --test tests/api.test.js` in frontend | 19 passed |
| Production frontend | Existing Vite build with locked installed dependencies | Passed; 20 modules transformed |
| Capture/conversion | `tools/laptop_capture/test_conversion.py` | 7 passed after the Java runtime fix |
| Converter dependencies | Setup verifies source/JAR SHA256 and compiles adapters | 7 source files, 4 JARs; Scapy 2.6.1; matching JDK 24 tools |
| Repeat conversion | Existing completed laptop recording through the new finish command | Output byte-identical to the earlier verified CSV |
| Local web application | React page, original page, status, summary, dataset, evaluation, experiments | Successful responses; expected model run loaded |
| Saved scan | Existing real capture scan, alert filtering, record-identity checks | Matched original row and saved model |
| Exports | Complete saved-scan CSV and PDF | Record count correct; valid PDF returned |
| Remote boundary | Unauthenticated remote listener API request | HTTP 401 |
| Model integrity | SHA256 before/after checks | Unchanged |

96 automated tests passed in total. Tests using constructed packets are isolated
unit fixtures; they are not represented as actual laptop traffic. No new packet
capture, attack traffic, production-model training or test-score tuning was
performed during this cross-check.

The operational bundle remains run `20260929-171353`, XGBoost with classifier-only
alerts. Model SHA256:
`d7002e99a03dee544df13b4e4f22e65a45952ff4a45fa0e6fafa6a90a1d09487`.

## Gaps found and addressed

1. The first capture workflow needed manual export/conversion commands. The
   launcher now converts after a successful stop; a separate finish command
   retries conversion without recording again.
2. The dependency-lock file referenced by packaging was missing. The checked
   lock and setup utility now exist. External binaries remain outside the repo.
3. An older Java 8 JRE appeared before the compiler's JDK on PATH. The new resolver
   selects java and javac from the same JDK; the complete flow test then passed.
4. Native Wi-Fi normalization needed a minimum IP-header length check. Truncated
   input is rejected and covered by the conversion test.
5. The short Roman Urdu guide still called completed day-held-out work “future”.
   It now links to current explanation, PC workflow and presentation guides.
6. The original proposal map could be mistaken for current implementation.
   It now points to the implemented architecture while preserving its date.

## Research claims checked

RF search has eight candidates; XGBoost has eight proposed candidates plus the
recorded baseline. Both use three training-only CV folds and fold-fitted
preprocessing. Both best settings equal their baselines. The frozen validation
comparison retains the active model; no tuning gain is claimed.

Main Friday metrics and the separate Thursday stress test are distinct. Friday
uses 5,910 test rows; the separate Thursday evaluation has 57,101 test rows and
its selected policy missed all 304 sampled attacks. The displayed main model
was not replaced by that separately fitted experiment. Previously inspected
partitions are not described as fresh independent evidence.

## Remaining boundaries

- The app is usable locally. Several screens remain on the original dashboard;
  overview, CSV/SHAP and experiments are in React. This is partial migration.
- Packet capture is timed and local to Windows, followed by batch conversion
  and manual CSV upload. Continuous live monitoring and traffic blocking are
  outside this implemented workflow.
- IPv6, fragmented/unsupported packets and single-packet flows are not supported
  by this extraction path. New-PC installation and other network adapters have
  not been independently tested.
- Current Java feature extraction is not proven identical to the 2017 dataset
  extractor. A real unlabeled capture cannot establish detection accuracy.
- No Docker executable is available locally. A local Linux image build has not
  been performed. Render deployment/HTTPS checks are tracked in DEPLOYMENT.md;
  preparing source or signing in alone is not deployment evidence.
- Independent external-network evaluation, calibrated probabilities and wider
  attack coverage remain research work. They cannot honestly be marked complete
  by passing software tests.

Private captures, scan data, packet metadata, access credentials and real-data
screenshots are excluded from GitHub publication. Public documentation contains
implementation evidence and benchmark metrics only.
