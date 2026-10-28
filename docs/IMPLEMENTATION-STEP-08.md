# Step 8: scan a short capture from the laptop

First capture verified 24 October; repeatable setup/conversion completed and
cross-checked 28 October 2026.

The CSV screen already accepted flow features. What was missing was a way to
produce those features from traffic on the laptop itself. This step connects a
short Windows packet capture to the existing saved-model scanner.

## What changed

`START-LAPTOP-CAPTURE.cmd` runs a timed PktMon capture with administrator access.
It records adapter and filter information, refuses to take over an existing
PktMon session, and stops its own capture after 60 seconds. The session lookup
now names `PktMon` explicitly; the earlier missing name caused an interactive
PowerShell prompt instead of starting capture.

The offline converter reads a PCAPNG exported for one physical adapter. Scapy
extracts timestamps, addresses, ports, payload/header lengths and TCP metadata.
An adapter passes that metadata to seven unchanged Java source files from the
official CICFlowMeter repository at a pinned commit. Its flow output is mapped
to the active model's required feature names and checked by the existing CSV
validator. Missing feature columns fail conversion; values are not fabricated.

The verified Wi-Fi export contained native 802.11 data despite its Ethernet
link-type marker. An explicit conversion option checks the expected data and
LLC/SNAP headers before decoding IP. Ordinary Ethernet input uses the default
reader. The conversion preserves skipped-packet counts and source/output hashes
in a private provenance file.

The capture launcher now calls the converter after a successful timed stop.
`FINISH-LAPTOP-CAPTURE.cmd` retries conversion without recording again. Saved
adapter metadata and packet framing select the physical capture component and
Wi-Fi handling; ambiguous active adapters require a choice. A failed latest
capture cannot silently reuse an older recording. `SETUP-LAPTOP-TOOLS.cmd`
verifies pinned dependencies and compiles with a matching Java runtime/compiler.

## Evidence

- Seven conversion/workflow tests passed: transport lengths and TCP metadata; unsupported,
  fragmented and truncated input; a known bidirectional UDP flow through the
  original Java statistics and feature mapping; Wi-Fi normalization; adapter
  selection/ambiguity; mixed-frame rejection; and incomplete-capture rejection.
- A real 60-second laptop capture completed and stopped. Its CSV was accepted
  by the unchanged local scanner and persisted as a saved scan.
- The saved explanation matched the scan ID, original row, record ID and model
  run. The operational model SHA256 stayed unchanged.
- Repeating conversion of the saved recording produced a byte-identical CSV.
- All 70 Python tests, 19 React tests and the production build passed during the
  project cross-check. Live local API checks covered saved explanations, CSV/PDF
  exports, research reports and unauthenticated remote denial.

The real capture, addresses, packet metadata, CSV, saved predictions and their
screenshots are excluded from this source publication. This note documents the
workflow checks without publishing the user's traffic.

## What this result means

This verifies that local packet data can travel through extraction, schema
validation, saved-model prediction and record inspection. It does not measure
accuracy on real laptop traffic. The capture has no ground-truth labels, and a
model alert requires investigation before it can be called an attack.

Only complete IPv4 TCP/UDP records are processed. Fragments and unsupported
frames are skipped; the upstream writer omits single-packet flows. Connections
can be cut by the timed capture boundaries. The pinned current Java extractor
has not been proven identical to the extractor used for CIC-IDS2017.

This version uses isolated converter dependencies and the existing Windows
runtime. Fresh-computer installation remains unverified. Capture-to-CSV is
automatic after a successful stop, with manual app upload. The current app
remains usable without any capture dependencies.

See [capture instructions and dependency details](../tools/laptop_capture/README.md).
