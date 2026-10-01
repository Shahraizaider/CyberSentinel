# CyberSentinel mobile and detection update

Current run: 20260929-171353. Baseline preserved in artifacts/baseline-20260929-110122.

## Measured regression comparison

Both versions use the SAME previously inspected Friday test split (5910 rows).
Changes select classifiers/policies on validation, but this is not fresh independent evidence.

| Metric | Previous RF + anomalies | Current XGBoost / Classifier only |
|---|---:|---:|
| Attack recall | 99.508197% | 99.918033% |
| Attack precision | 97.745572% | 99.795334% |
| Benign false-alarm rate | 1.613833% | 0.144092% |
| False-positive records | 56 | 5 |
| Missed attack records | 12 | 2 |

Validation policy selection requires improved F1 and <=0.5% benign false alarms for
added anomaly alerts. Classifier-only remains selected. No new zero-day benefit is claimed.

## Changes

- Validation-selected operational classifier with matching probabilities and Tree SHAP.
- XGBoost SHAP contributions explicitly use raw class scores, not probability units.
- Shared, reversible alert review marks per training run in SQLite.
- Mobile bottom navigation, dark mode, Show all flows and active-model summary.
- Password-protected HTTPS demo access, local QR code, start/stop controls.
- Separate loopback local and authenticated remote listeners; Waitress replaces dev server.

## Verification

- 15 automated tests passed: splits, selection, policy, metrics, SHAP additivity,
  login/CSRF/cookies, spoofed-header rejection, remote settings isolation, shared reviews,
  connector shutdown when its owner exits, and expired-link handling.
- Live HTTP smoke check passed for 5910 flows, live SHAP and exports.
- Node syntax check and Python compilation passed. All 30 installed packages compatible.
- Browser automation failed to initialize: kernel-assets path missing (os error 3).
  Updated desktop/mobile rendering and physical-phone behavior are not visually verified.
- Public HTTPS verification passed on the final link: login, dashboard, 5,910 flows,
  live Tree SHAP, phone-to-laptop reviews, QR SVG and remote settings isolation.
  Exact details are in artifacts/phone-verification.json.

## Access limits

Laptop must remain awake and online. The temporary Cloudflare link can change on
restart and has no uptime guarantee. This is not an always-on hosted Python service.

The connector closes when the dashboard process ends. Expired temporary tunnels
stop with a clear restart message. Provisioning uses verified HTTPS with a longer
timeout and a single-request loopback handoff to cloudflared, addressing its fixed
15-second provisioning timeout. QR codes contain only the URL, never the password.
