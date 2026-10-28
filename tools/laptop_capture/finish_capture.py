"""Convert one completed private PktMon capture; never start capture or upload."""
import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import subprocess
import sys

from runtime import PROJECT


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def objects(value):
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from objects(child)
    elif isinstance(value, list):
        for child in value:
            yield from objects(child)


def select_component(inventory, adapters, component_id=None):
    if isinstance(adapters, dict):
        adapters = [adapters]
    descriptions = {a['InterfaceDescription'] for a in adapters}
    matches = [c for c in objects(inventory) if c.get('Type') == 'Miniport' and c.get('Name') in descriptions and isinstance(c.get('Id'), int)]
    if component_id is not None:
        matches = [c for c in matches if c['Id'] == component_id]
    if len(matches) != 1:
        choices = ', '.join(str(c['Id']) + ': ' + c['Name'] for c in matches)
        raise ValueError('Choose one saved active physical adapter with --component-id. Candidates: ' + (choices or 'none'))
    return matches[0]


def detect_wifi(source, component):
    import convert_capture as converter
    # Require saved Wi-Fi metadata as well as complete native data/SNAP headers.
    wifi_adapter = any('wi-fi' in str(v).lower() or '802.11' in str(v).lower() or 'wireless' in str(v).lower()
                       for obj in objects(component) for v in obj.values() if isinstance(v, str))
    native, ethernet = 0, 0
    with converter.PcapReader(str(source)) as packets:
        for i, packet in enumerate(packets):
            if i >= 500:
                break
            raw = bytes(packet)
            if len(raw) >= 14 and raw[12:14] in (b'\x08\x00', b'\x86\xdd'):
                ethernet += 1
            if converter.normalize_pktmon_wifi(packet) is not None:
                native += 1
    if native and ethernet:
        raise ValueError('Ambiguous capture framing. Inspect this adapter export before conversion.')
    if native and not wifi_adapter:
        raise ValueError('Native Wi-Fi frames do not match saved adapter metadata.')
    return bool(native)


def finish(directory=None, component_id=None):
    root = (PROJECT / '.private/laptop-traffic').resolve()
    if directory is None:
        status = read_json(root / 'latest-status.json')
        if status.get('state') != 'captured':
            raise ValueError('The latest capture did not complete. Check latest-status.json or run START-LAPTOP-CAPTURE.cmd as administrator.')
        directory = Path(status['directory'])
    directory = Path(directory).resolve(strict=True)
    if not directory.is_relative_to(root) or not directory.is_dir():
        raise ValueError('Choose a capture directory inside .private/laptop-traffic.')
    if not (directory / 'stop.txt').is_file():
        raise ValueError('This capture has no successful stop record.')
    component = select_component(read_json(directory / 'interfaces.json'), read_json(directory / 'active-adapters.json'), component_id)
    etl = directory / 'laptop-traffic.etl'
    if not etl.is_file():
        raise ValueError('The capture ETL is missing.')
    source = directory / ('adapter-' + str(component['Id']) + '-' + datetime.now().strftime('%Y%m%d-%H%M%S-%f') + '.pcapng')
    pktmon = Path(os.environ.get('SystemRoot', r'C:\Windows')) / 'System32/pktmon.exe'
    result = subprocess.run([str(pktmon), 'etl2pcap', str(etl), '--out', str(source), '--component-id', str(component['Id'])], capture_output=True, text=True, timeout=120)
    source.with_suffix('.log').write_text(result.stdout + result.stderr, encoding='utf-8')
    if result.returncode or not source.is_file():
        raise ValueError('PktMon export failed. Check the private adapter export log.')
    import convert_capture as converter
    result = converter.convert(source, native_wifi=detect_wifi(source, component))
    result['component_id'] = component['Id']
    (directory / 'latest-conversion.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
    (root / 'latest-csv.txt').write_text(result['csv'], encoding='utf-8')
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--capture-directory', type=Path)
    parser.add_argument('--component-id', type=int)
    args = parser.parse_args()
    try:
        result = finish(args.capture_directory, args.component_id)
        print('CSV ready: ' + result['csv'])
        print(str(result['flows']) + ' flows, ' + str(result['features']) + ' model features.')
        print('Open http://127.0.0.1:8765/react/#scan and upload this CSV. Model alerts are not confirmed attacks.')
    except Exception as error:
        print('Conversion failed: ' + str(error), file=sys.stderr)
        print('If dependencies are missing, run SETUP-LAPTOP-TOOLS.cmd first.', file=sys.stderr)
        sys.exit(1)
