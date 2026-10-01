# CyberSentinel

Imported from the user's ChatGPT conversation **AI Project Ideas** on 2026-09-29.

## Intended project

Analyze numerical network-flow records, classify benign traffic and known attack
categories, and flag unusual activity for review. Compare Random Forest and
XGBoost, train Isolation Forest and a neural autoencoder on normal traffic, and
explain a Random Forest prediction with SHAP. Include a recorded-flow replay,
alerts, model comparisons, precision/recall/F1 and false-alarm measurements.

Initial deployment is local on a Lenovo ThinkBook with an Intel i7-1355U and
8 GB RAM. The user clarified that the CIC-IDS2017 dataset was suggested in the
earlier chat but had not yet been downloaded.

## Boundaries

This is an offline research prototype. Replay is recorded data, not packet
capture. An anomaly is a review signal, not proof of an attack. The application
does not block network traffic. No claimed accuracy before actual evaluation.
The first experiment uses a bounded data sample and CPU-only training.

## Dataset citation

Iman Sharafaldin, Arash Habibi Lashkari, and Ali A. Ghorbani, "Toward Generating
a New Intrusion Detection Dataset and Intrusion Traffic Characterization",
ICISSP, 2018.

Original: https://www.unb.ca/cic/datasets/ids-2017.html
Public converted mirror: https://huggingface.co/datasets/bvsam/cic-ids-2017
The mirror is third-party; its files are not claimed to be independently
verified byte-for-byte against the original CSV archive.
