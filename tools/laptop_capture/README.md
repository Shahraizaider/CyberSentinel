# Local laptop capture

This local workflow records a short sample of the laptop's network traffic,
then converts IPv4 TCP/UDP packets into flow features for the existing CSV scan.
Capture files and IP metadata belong under `.private/laptop-traffic`, which is
excluded from GitHub. Do not upload that directory or its contents.

## Capture

Run `SETUP-LAPTOP-TOOLS.cmd` once to verify pinned source/JAR hashes, install
missing Scapy into the isolated tools folder and compile the offline Java bridge.
After capture, the launcher now runs `finish_capture.py` automatically. It uses
the saved physical-adapter inventory, exports one component and checks packet
framing before conversion. It never uploads the CSV. `FINISH-LAPTOP-CAPTURE.cmd`
retries conversion of the latest completed capture without recording again.
Multiple active physical adapters require an explicit `--component-id` choice.
The latest successful CSV path is saved in `.private/laptop-traffic/latest-csv.txt`.

Right-click `START-LAPTOP-CAPTURE.cmd` and choose **Run as administrator**. The
Windows packet monitor driver requires elevation. The script uses the network
adapter capture points, full packet sizes and a 128 MB circular file. It stops
after 60 seconds. The capture contains ordinary traffic during that interval,
including background applications. No attack traffic is generated.

The script keeps existing packet filters, records their state and refuses to
take over an existing PktMon ETW session. `latest-status.json` identifies the
capture folder and whether capture completed. A failed start must not be
reported as a completed capture. Check the stop counters and filters before
interpreting completeness; the size cap can discard older packets on busy links.

## Conversion

The converter uses an isolated Scapy 2.6.1 packet reader and seven unmodified
calculation/source files from the official Java CICFlowMeter repository, pinned
to commit `98a5ebad0df579cc8b43eedd3421b3ae87699901`. The source, license, four
Java dependency JARs and their checksums are in `D:\CyberSentinel-support\capture-tools`.
Java 24 is already installed on this laptop. No packet-capture driver was installed.

Local adapters supply IPv4 address formatting and the line separator used by
the upstream writer. They do not change flow statistics. The metadata reader
uses TCP/UDP payload lengths and transport header lengths, with microsecond
timestamps, following the upstream PacketReader's IPv4 calculation.

Convert the ETL with Windows `pktmon etl2pcap`, selecting the active physical
adapter's component ID from the saved `interfaces.json`. This prevents copies
from multiple capture points being treated as separate packets. Check the
saved active adapter and filter metadata before selecting the ID. Then run:

```powershell
.\.venv\Scripts\python.exe tools/laptop_capture/convert_capture.py '<private capture path>.pcapng'
```

For the verified Wi-Fi capture on this laptop, append `--pktmon-native-wifi`.
PktMon marked the PCAPNG link type as Ethernet, although its records contained
native 802.11 data. This explicit option validates the data header and the
LLC/SNAP header at the calculated offset before decoding IP. It does not decrypt
traffic or search arbitrary payload bytes. Use it only after checking the saved
adapter metadata and packet structure; ordinary Ethernet captures omit it.

Outputs are created in a new `converted-<timestamp>` directory next to that capture:

- `CyberSentinel-Laptop-Traffic.csv` contains exactly the active model's feature
  columns, without addresses, timestamps or labels.
- `provenance.json` records source/output hashes, skipped packet counts, feature
  mapping checks and extraction limits.
- Intermediate packet metadata and original flow output remain private.

The CSV still contains potentially identifying traffic characteristics. Keep it
local unless the user explicitly requests sharing it. The converter does not
upload, train a model or create a saved application scan.

## Checks and limits

Run the seven isolated conversion/workflow checks with:

```powershell
.\.venv\Scripts\python.exe tools/laptop_capture/test_conversion.py
```

These checks cover transport versus frame lengths, TCP options/flags, timestamp
precision, skipped IPv6/fragments/truncation, timestamp ordering, a known
bidirectional UDP flow passed through the original Java calculations, duplicate
header handling, required feature names, missing-column rejection and explicit
Wi-Fi normalization with invalid-header rejection, adapter ambiguity, mixed-frame
rejection and refusal to export an incomplete latest capture. The
controlled packets are unit-test inputs, not delivered as laptop traffic.

Only IPv4 TCP/UDP is processed. The upstream writer omits one-packet flows.
Connections can be partial at the boundaries of a timed capture. Nonfinite
calculated values remain blank for the existing scanner's saved imputer.

Current pinned Java calculations are not proven identical to the extractor that
produced CIC-IDS2017. Matching columns does not establish equal feature
distributions or real-world detection accuracy. The laptop capture has no
ground-truth attack labels. A model alert needs investigation; it does not
establish that the laptop was attacked.

## Local setup boundary

This first version is verified on the existing Windows laptop. The launcher
uses bundled PowerShell 7 or `pwsh` on PATH. Java and javac come from one JDK:
JAVA_HOME, the verified JDK 24 installation, or the resolved javac installation.
This avoids selecting an old Java 8 JRE earlier on PATH. A fresh clone needs a
base Python environment, a JDK and PowerShell 7; setup on a second computer is
not independently tested. Capture-to-CSV is automatic; upload remains manual.

`dependencies.lock.json` records the seven upstream source hashes, four JAR
hashes and Scapy version used here. Upstream sources are under
`src/main/java/cic/cs/unb/ca/jnetpcap/` at the pinned commit: `BasicFlow.java`,
`BasicPacketInfo.java`, `DateFormatter.java`, `FlowFeature.java`,
`FlowGenerator.java`, `IdGenerator.java` and `worker/FlowGenListener.java`.
The isolated layout is `../capture-tools/java-src`, `java-lib`, `java-classes`
and `python-libs`. Keep upstream licensing with those downloaded sources.

The JARs are Maven Central releases of `org.apache.commons:commons-math3:3.6.1`,
`org.apache.commons:commons-lang3:3.17.0`, `org.slf4j:slf4j-api:1.7.36` and
`org.slf4j:slf4j-nop:1.7.36`. Install `scapy==2.6.1` in the isolated `python-libs`
directory, verify the source/JAR hashes against the lock file, then compile the
seven sources and the three Java adapters in this directory into `java-classes`,
using `java-lib/*` as the classpath. No downloaded libraries or compiled classes
are included in the project upload.

`setup_capture.py` performs these dependency checks/downloads and compilation.
It uses the existing local uv installer for missing Scapy; if uv is absent it
prints the required isolated install path instead of modifying another Python
environment. Existing mismatched source/JAR checksums stop setup.

After conversion, open `/react/#scan`, choose `CyberSentinel-Laptop-Traffic.csv`
from the new private output folder and select **Run scan**. Reopen it later from
Recent scans. Select a record ID to inspect its saved model explanation.

Sources: [Microsoft Packet Monitor](https://learn.microsoft.com/en-us/windows-server/networking/technologies/pktmon/pktmon),
[official CICFlowMeter source](https://github.com/ahlashkari/CICFlowMeter/tree/98a5ebad0df579cc8b43eedd3421b3ae87699901).
