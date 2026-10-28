"""Decode a local capture and feed packet metadata to pinned CICFlowMeter Java code.

Only IPv4 TCP/UDP is processed. No online capture, network requests, training or
app upload takes place here. All outputs stay beside the private capture.
"""
import argparse
from collections import Counter
import csv
from decimal import Decimal
from datetime import datetime
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys

from runtime import PROJECT, TOOLS, java_executable
JAVA = java_executable()
sys.path.insert(0, str(TOOLS / 'python-libs'))
from scapy.layers.inet import IP, TCP, UDP
from scapy.layers.inet6 import IPv6
from scapy.utils import PcapReader

ALIASES = {
    'Destination Port': 'Dst Port',
    'Total Fwd Packets': 'Total Fwd Packet',
    'Total Backward Packets': 'Total Bwd packets',
    'Total Length of Fwd Packets': 'Total Length of Fwd Packet',
    'Total Length of Bwd Packets': 'Total Length of Bwd Packet',
    'Min Packet Length': 'Packet Length Min',
    'Max Packet Length': 'Packet Length Max',
    'Avg Fwd Segment Size': 'Fwd Segment Size Avg',
    'Avg Bwd Segment Size': 'Bwd Segment Size Avg',
    'Fwd Header Length_duplicated_0': 'Fwd Header Length',
    'Init_Win_bytes_forward': 'FWD Init Win Bytes',
    'Init_Win_bytes_backward': 'Bwd Init Win Bytes',
    'act_data_pkt_fwd': 'Fwd Act Data Pkts',
    'min_seg_size_forward': 'Fwd Seg Size Min',
}


def packet_metadata(packet):
    if IPv6 in packet or IP not in packet:
        return None, 'not_ipv4'
    ip = packet[IP]
    if int(ip.frag) or int(ip.flags) & 1:
        return None, 'fragmented_ipv4'
    if ip.proto not in (6, 17):
        return None, 'not_tcp_udp'
    ip_header = int(ip.ihl or 0) * 4
    total = int(ip.len or 0)
    if ip_header < 20 or total < ip_header or len(bytes(ip)) < total:
        return None, 'truncated_or_invalid'
    if ip.proto == 6 and isinstance(ip.payload, TCP):
        transport = ip.payload
        header = int(transport.dataofs or 0) * 4
        if header < 20 or ip_header + header > total:
            return None, 'truncated_or_invalid'
        payload = total - ip_header - header
        window, flags = int(transport.window), int(transport.flags)
    elif ip.proto == 17 and isinstance(ip.payload, UDP):
        transport = ip.payload
        header = 8
        udp_length = int(transport.len or 0)
        if udp_length < header or udp_length > total - ip_header:
            return None, 'truncated_or_invalid'
        payload = udp_length - header
        window, flags = 0, 0
    else:
        return None, 'truncated_or_invalid'
    timestamp = int(Decimal(str(packet.time)) * 1_000_000)
    return [timestamp, str(ip.src), str(ip.dst), int(transport.sport),
            int(transport.dport), int(ip.proto), header, payload, window, flags], None


def normalize_pktmon_wifi(packet):
    """Decode PktMon native Wi-Fi data explicitly, even when PCAPNG says Ethernet.

    The NIC capture point can retain the Protected bit after decryption. Accept
    only a complete LLC/SNAP header at the calculated 802.11 data-header offset.
    Never search arbitrary payload bytes for an IPv4 marker or decrypt payloads.
    """
    raw = bytes(packet)
    if len(raw) < 24 or raw[0] & 3 or raw[0] & 12 != 8:
        return None
    header = 24 + (6 if raw[1] & 3 == 3 else 0)
    if raw[0] & 128:
        header += 2
        if raw[1] & 128:
            header += 4
    if raw[header:header+6] != b'\xaa\xaa\x03\x00\x00\x00':
        return None
    ether_type = raw[header+6:header+8]
    if ether_type == b'\x08\x00' and len(raw) >= header + 8 + 20:
        decoded = IP(raw[header+8:])
    elif ether_type == b'\x86\xdd' and len(raw) >= header + 8 + 40:
        decoded = IPv6(raw[header+8:])
    else:
        return None
    decoded.time = packet.time
    return decoded


def decode_capture(source, destination, native_wifi=False):
    counts = Counter()
    rows = []
    with PcapReader(str(source)) as packets:
        for packet in packets:
            counts['captured_packets'] += 1
            if counts['captured_packets'] > 250_000:
                raise ValueError('Capture exceeds 250,000 packets. Use a shorter capture.')
            if native_wifi:
                packet = normalize_pktmon_wifi(packet)
                if packet is None:
                    counts['unsupported_wifi_frame'] += 1
                    continue
                counts['normalized_wifi_frames'] += 1
            row, reason = packet_metadata(packet)
            if reason:
                counts[reason] += 1
            else:
                rows.append(row)
                counts['accepted_packets'] += 1
    if not rows:
        raise ValueError('No complete IPv4 TCP/UDP packets were found in this capture.')
    counts['timestamp_reordering_needed'] = int(any(a[0] > b[0] for a, b in zip(rows, rows[1:])))
    rows.sort(key=lambda row: row[0])
    with destination.open('x', newline='', encoding='utf-8') as output:
        csv.writer(output, delimiter='\t', lineterminator='\n').writerows(rows)
    return dict(counts)


def map_features(source, destination, features):
    with source.open(newline='', encoding='utf-8-sig') as file:
        reader = csv.DictReader(file)
        required = [ALIASES.get(name, name) for name in features]
        missing = sorted(set(required) - set(reader.fieldnames or []))
        if missing:
            raise ValueError('Extractor columns are missing: ' + ', '.join(missing))
        rows, nonfinite = [], 0
        for record in reader:
            # The upstream writer repeats its header before its current-flow section.
            if record.get('Flow ID') == 'Flow ID':
                continue
            if None in record:
                raise ValueError('Malformed extractor row')
            values = []
            for name in required:
                value = float(record[name])
                if not math.isfinite(value):
                    values.append('')
                    nonfinite += 1
                else:
                    values.append(value)
            rows.append(values)
    if not rows:
        raise ValueError('No flows with at least two packets were emitted. Capture more traffic.')
    if len(rows) > 10_000:
        raise ValueError('More than 10,000 flows were emitted. Use a shorter capture.')
    with destination.open('x', newline='', encoding='utf-8') as output:
        writer = csv.writer(output, lineterminator='\n')
        writer.writerow(features)
        writer.writerows(rows)
    return {'flows': len(rows), 'features': len(features), 'nonfinite_cells_left_blank': nonfinite}


def convert(source, native_wifi=False):
    source = source.resolve(strict=True)
    private_root = (PROJECT / '.private' / 'laptop-traffic').resolve()
    if not source.is_relative_to(private_root):
        raise ValueError('Keep laptop captures inside the project private laptop-traffic folder.')
    if source.suffix.lower() not in ('.pcap', '.pcapng'):
        raise ValueError('Convert the ETL to PCAPNG first.')
    if source.stat().st_size > 160 * 1024 * 1024:
        raise ValueError('Use a capture smaller than 160 MB.')
    output_dir = source.parent / ('converted-' + datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
    output_dir.mkdir(exist_ok=False)
    packet_file = output_dir / 'packets.tsv'
    raw_flow_file = output_dir / 'cicflowmeter-flows.csv'
    final_file = output_dir / 'CyberSentinel-Laptop-Traffic.csv'
    model_metadata = json.loads((PROJECT / 'artifacts' / 'metrics.json').read_text())
    packet_counts = decode_capture(source, packet_file, native_wifi=native_wifi)
    classpath = str(TOOLS / 'java-classes') + ';' + str(TOOLS / 'java-lib' / '*')
    process = subprocess.run([str(JAVA), '-cp', classpath, 'OfflineFlows', str(packet_file), str(raw_flow_file)],
                             text=True, capture_output=True, timeout=120)
    (output_dir / 'converter-log.txt').write_text(process.stdout + process.stderr, encoding='utf-8')
    if process.returncode:
        raise ValueError('Flow conversion failed. See converter-log.txt.')
    summary = map_features(raw_flow_file, final_file, model_metadata['features'])
    sys.path.insert(0, str(PROJECT))
    import scanner
    _, check = scanner.read_csv(final_file.read_bytes(), model_metadata['features'])
    provenance = {
        'source': 'Local laptop packet capture, no manual labels',
        'pktmon_native_wifi_normalization': native_wifi,
        'capture_sha256': hashlib.sha256(source.read_bytes()).hexdigest(),
        'csv_sha256': hashlib.sha256(final_file.read_bytes()).hexdigest(),
        'cicflowmeter_commit': (TOOLS / 'CICFLOWMETER-COMMIT.txt').read_text(encoding='utf-8-sig').strip(),
        'run_id_for_schema': model_metadata['run_id'], 'packet_counts': packet_counts,
        'flow_timeout_microseconds': 120_000_000, 'activity_timeout_microseconds': 5_000_000,
        'summary': summary, 'scanner_validation': check,
        'limits': [
            'IPv4 TCP/UDP only. Other traffic and fragments are counted and skipped.',
            'The upstream writer emits only flows containing at least two packets.',
            'Connections can be partial at the beginning or end of a timed capture.',
            'Pinned current Java calculations are not proven identical to the CIC-IDS2017 extractor.',
            'No ground-truth labels or measured detection accuracy are available for this capture.',
        ],
    }
    (output_dir / 'provenance.json').write_text(json.dumps(provenance, indent=2), encoding='utf-8')
    return {'csv': str(final_file), **summary, 'packet_counts': packet_counts}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture', type=Path)
    parser.add_argument('--pktmon-native-wifi', action='store_true',
                        help='Use only for a verified Wi-Fi adapter capture containing native 802.11 data with LLC/SNAP headers.')
    args = parser.parse_args()
    print(json.dumps(convert(args.capture, native_wifi=args.pktmon_native_wifi), indent=2))
