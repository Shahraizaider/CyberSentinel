import csv
from decimal import Decimal
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import convert_capture as converter
import finish_capture as workflow
from scapy.layers.inet import IP, TCP, UDP
from scapy.layers.inet6 import IPv6
from scapy.layers.l2 import Ether
from scapy.packet import Raw
from scapy.utils import wrpcap


def decoded(payload, timestamp='100.000123'):
    packet = Ether(bytes(Ether(src='02:00:00:00:00:01', dst='02:00:00:00:00:02') / payload))
    packet.time = Decimal(timestamp)
    return packet


class CaptureConversionTests(unittest.TestCase):
    def test_adapter_selection_uses_saved_physical_interfaces_and_rejects_ambiguity(self):
        wifi = {'Type': 'Miniport', 'Name': 'Test Wi-Fi adapter', 'Id': 3}
        other = {'Type': 'Miniport', 'Name': 'Test Ethernet', 'Id': 7}
        inventory = [{'Children': [wifi, other, {'Type': 'Protocol', 'Name': wifi['Name'], 'Id': 9}]}]
        adapters = [{'InterfaceDescription': wifi['Name']}]
        self.assertEqual(workflow.select_component(inventory, adapters), wifi)
        adapters.append({'InterfaceDescription': other['Name']})
        with self.assertRaises(ValueError):
            workflow.select_component(inventory, adapters)
        self.assertEqual(workflow.select_component(inventory, adapters, 7), other)
        with self.assertRaises(ValueError):
            workflow.select_component(inventory, adapters, 9)

    def test_detect_wifi_uses_packet_framing_and_saved_adapter_together(self):
        packet = decoded(IP(src='192.0.2.1', dst='192.0.2.2')/UDP()/Raw(b'hello'))
        native = Ether(b'\x08\x42' + bytes(22) + b'\xaa\xaa\x03\x00\x00\x00\x08\x00' + bytes(packet[IP]))
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)/'sample.pcap'
            wrpcap(str(path), [packet])
            self.assertFalse(workflow.detect_wifi(path, {'Name': 'Wi-Fi adapter'}))
            wrpcap(str(path), [native])
            self.assertTrue(workflow.detect_wifi(path, {'Name': 'Wi-Fi adapter'}))
            with self.assertRaises(ValueError):
                workflow.detect_wifi(path, {'Name': 'Ethernet adapter'})
            wrpcap(str(path), [packet, native])
            with self.assertRaises(ValueError):
                workflow.detect_wifi(path, {'Name': 'Wi-Fi adapter'})

    def test_incomplete_capture_does_not_export_an_old_recording(self):
        with tempfile.TemporaryDirectory() as temp:
            project = Path(temp)
            folder = project/'.private/laptop-traffic'
            folder.mkdir(parents=True)
            (folder/'latest-status.json').write_text(json.dumps({'state': 'error', 'directory': str(folder)}))
            with patch.object(workflow, 'PROJECT', project), patch.object(workflow.subprocess, 'run') as run:
                with self.assertRaises(ValueError):
                    workflow.finish()
                run.assert_not_called()

    def test_pktmon_wifi_requires_exact_data_and_snap_headers(self):
        original = decoded(IP(src='192.0.2.1', dst='192.0.2.2')/UDP(sport=1234,dport=53)/Raw(b'hello'))
        wifi = b'\x08\x42' + bytes(22) + b'\xaa\xaa\x03\x00\x00\x00\x08\x00' + bytes(original[IP])
        captured = Ether(wifi)
        captured.time = original.time
        normalized = converter.normalize_pktmon_wifi(captured)
        self.assertEqual(converter.packet_metadata(normalized)[0], converter.packet_metadata(original)[0])
        bad = Ether(wifi[:24] + bytes(8) + bytes(original[IP]))
        self.assertIsNone(converter.normalize_pktmon_wifi(bad))
        self.assertIsNone(converter.normalize_pktmon_wifi(Ether(wifi[:35])))

    def test_transport_lengths_flags_and_precise_microseconds(self):
        packet = decoded(IP(src='192.0.2.1', dst='192.0.2.2') /
                         TCP(sport=1234, dport=443, flags='PA', window=512, options=[('MSS', 1460)]) /
                         Raw(b'0123456789'))
        row, reason = converter.packet_metadata(packet)
        self.assertIsNone(reason)
        self.assertEqual(row, [100000123, '192.0.2.1', '192.0.2.2', 1234, 443, 6, 24, 10, 512, 24])

    def test_unsupported_fragmented_and_truncated_packets_are_excluded(self):
        self.assertEqual(converter.packet_metadata(decoded(IPv6()/UDP()/Raw(b'hello')))[1], 'not_ipv4')
        self.assertEqual(converter.packet_metadata(decoded(IP(flags='MF')/UDP()/Raw(b'hello')))[1], 'fragmented_ipv4')
        packet = decoded(IP()/TCP()/Raw(b'hello'))
        packet[IP].len = 1000
        self.assertEqual(converter.packet_metadata(packet)[1], 'truncated_or_invalid')

    def test_pcap_to_java_to_exact_model_schema(self):
        packets = [
            decoded(IP(src='192.0.2.1', dst='192.0.2.2')/UDP(sport=1234, dport=53)/Raw(b'a'*10), '100.000001'),
            decoded(IP(src='192.0.2.2', dst='192.0.2.1')/UDP(sport=53, dport=1234)/Raw(b'b'*20), '101.000001'),
        ]
        features = json.loads((converter.PROJECT/'artifacts/metrics.json').read_text())['features']
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            source, metadata, raw, final = [folder/name for name in ['packets.pcap','packets.tsv','raw.csv','scan.csv']]
            wrpcap(str(source), packets[::-1])
            count = converter.decode_capture(source, metadata)
            self.assertEqual(count['accepted_packets'], 2)
            self.assertEqual(count['timestamp_reordering_needed'], 1)
            cp = str(converter.TOOLS/'java-classes')+';'+str(converter.TOOLS/'java-lib'/'*')
            result = subprocess.run([str(converter.JAVA),'-cp',cp,'OfflineFlows',str(metadata),str(raw)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            summary = converter.map_features(raw, final, features)
            self.assertEqual(summary['flows'], 1)
            with final.open(newline='') as file:
                reader = csv.DictReader(file)
                self.assertEqual(reader.fieldnames, features)
                row = next(reader)
            values = {name: float(value) for name,value in row.items()}
            for name, expected in {
                'Destination Port': 53, 'Flow Duration': 1000000,
                'Total Fwd Packets': 1, 'Total Backward Packets': 1,
                'Total Length of Fwd Packets': 10, 'Total Length of Bwd Packets': 20,
                'Fwd Header Length': 8, 'Bwd Header Length': 8,
                'Fwd Header Length_duplicated_0': 8, 'min_seg_size_forward': 8,
                'Flow Bytes/s': 30, 'Flow Packets/s': 2,
            }.items():
                self.assertEqual(values[name], expected, name)
            self.assertNotIn('Label', row)
            self.assertNotIn('Src IP', row)
            with self.assertRaises(ValueError):
                converter.map_features(raw, folder/'invalid.csv', ['Missing feature'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
