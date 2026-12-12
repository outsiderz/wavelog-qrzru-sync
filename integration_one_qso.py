"""Explicit, bounded live test: one real QSO and one identical replay.

Run each phase separately; private artifacts and durable state go to OUTPUT_DIR.
Never runs at import time or as part of the unit-test suite.
"""
import argparse
import hashlib
import json
import os
import sqlite3
import sys
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from urllib.parse import quote
from urllib.request import Request, build_opener

import bridge
from confirmations import pull
from qrzru import NoRedirect, Transport, with_client_id
from state import DeliveryState, fingerprint
from sync import upload


def load_settings(path):
    # Do not let a file silently enable writes for this process.
    for line in Path(path).read_text().splitlines():
        if line.strip() and not line.lstrip().startswith('#') and '=' in line:
            name, value = line.split('=', 1)
            name = name.strip()
            if name != 'QRZRU_UPLOAD':
                os.environ[name] = value.strip().strip('\"\'')


def save(path, data):
    with path.open('w') as stream:
        os.chmod(path, 0o600)
        json.dump(data, stream, indent=2, ensure_ascii=False)
        stream.flush()
        os.fsync(stream.fileno())


def shape(value):
    if isinstance(value, dict):
        return {key: shape(item) for key, item in value.items()}
    if isinstance(value, list):
        return [shape(value[0])] if value else []
    return type(value).__name__


def compare_fields(source, fetched):
    """Compare ADIF values with only documented representation equivalences."""
    missing, mismatched, matched = [], [], []
    for name, value in source.items():
        if name not in fetched:
            missing.append(name)
            continue
        left, right = value, fetched[name]
        if name in ('FREQ', 'FREQ_RX'):
            left, right = Decimal(left), Decimal(right)
        elif name in ('TIME_ON', 'TIME_OFF'):
            left, right = left.ljust(6, '0'), right.ljust(6, '0')
        elif name in ('BAND', 'BAND_RX'):
            left, right = left.upper(), right.upper()
        (matched if left == right else mismatched).append(name)
    return {'matched_fields': matched, 'missing_fields': missing, 'mismatched_fields': mismatched}


def run(phase, settings, expected_callsign=None):
    load_settings(settings)
    root = Path(os.environ.get('OUTPUT_DIR', '/out')) / 'single-qso'
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    snapshot = root / 'source.json'
    station = int(os.environ['WAVELOG_STATION_ID'])
    url = os.environ['WAVELOG_URL'].rstrip('/')
    destination = hashlib.sha256((url + '\n' + os.environ['QRZRU_API_KEY']).encode()).hexdigest()

    class RecordedTransport(Transport):
        def request(self, action, params=None):
            if action == 'insert' and phase not in ('insert', 'duplicate'):
                raise RuntimeError('Writes forbidden in this phase')
            raw = super().request(action, params)
            try:
                data = json.loads(raw)
            except ValueError:
                data = {'response_bytes': len(raw)}
            save(root / (phase + '-' + action + '.json'), data)
            return raw

    api = RecordedTransport(os.environ['QRZRU_API_KEY'])
    if phase == 'prepare':
        if not expected_callsign:
            raise RuntimeError('Specify --callsign for the source station')
        expected_callsign = expected_callsign.strip().upper()
        if snapshot.exists():
            raise RuntimeError('Source already frozen; do not overwrite live-test identity')
        req = Request(url + '/index.php/api/station_info/' + quote(os.environ['WAVELOG_API_KEY'], safe=''))
        with build_opener(NoRedirect()).open(req, timeout=30) as resp:
            stations = json.load(resp)
        if not any(str(s.get('station_id')) == str(station) and s.get('station_callsign') == expected_callsign for s in stations):
            raise RuntimeError('Station does not match the expected callsign')
        items = bridge.fetch()
        if len(items) != 1:
            raise RuntimeError('Expected exactly one existing source QSO; selection required')
        source = items[0]
        if source.get('STATION_CALLSIGN') != expected_callsign:
            raise RuntimeError('QSO station mismatch')
        when = datetime.strptime(source['QSO_DATE'] + source['TIME_ON'].ljust(6, '0'), '%Y%m%d%H%M%S').replace(tzinfo=timezone.utc)
        if when > datetime.now(timezone.utc):
            raise RuntimeError('Future QSO timestamp')
        prepared = with_client_id(station, source)
        adif = list(bridge.batches([prepared]))
        if len(adif) != 1 or len(bridge.records(adif[0])) != 1:
            raise RuntimeError('Expected exactly one ADIF record')
        status = api.call('status')
        if status.get('count_total') != 0:
            raise RuntimeError('Expected empty destination before the single-QSO test')
        payload = bridge.records(adif[0])[0]
        save(snapshot, {'station': station, 'destination': destination,
                        'qso': payload, 'adif': adif[0], 'fingerprint': fingerprint(station, payload)})
        print(json.dumps({'source_qsos': 1, 'source_valid': True, 'station_id': station,
                          'source_fields': sorted(payload), 'remote_count_before': 0}))
        return

    data = json.loads(snapshot.read_text())
    if data['station'] != station or data['destination'] != destination:
        raise RuntimeError('Configuration changed since preparation')
    state = DeliveryState(root / 'delivery.sqlite3')
    try:
        fp = data['fingerprint']
        if phase in ('insert', 'duplicate'):
            if os.getenv('QRZRU_UPLOAD') != '1':
                raise RuntimeError('This phase requires explicit process-local QRZRU_UPLOAD=1')
            marker = root / (phase + '-attempted.json')
            if marker.exists():
                raise RuntimeError('Request already attempted; reconcile saved response, never blindly rerun')
            if phase == 'insert':
                if api.call('status').get('count_total') != 0:
                    raise RuntimeError('Destination is no longer empty')
                state.register(destination, fp)
                if not state.begin(destination, fp):
                    raise RuntimeError('Delivery is already in progress or sent')
            else:
                if state.status(destination, fp) != 'sent':
                    raise RuntimeError('Original insert must be confirmed before replay')
                if not (root / 'verified-fetch.json').exists():
                    raise RuntimeError('Fetch comparison must pass before replay')
            save(marker, {'attempted': True, 'payload_sha256': hashlib.sha256(data['adif'].encode()).hexdigest()})
            result = api.insert(data['adif'], 1)[0]
            if phase == 'insert':
                if result['status'] != 'inserted':
                    raise RuntimeError('First request did not insert exactly one QSO')
                state.confirm(destination, fp, str(result['logid']))
            else:
                original_id = state.db.execute('SELECT remote_id FROM deliveries WHERE destination=? AND fingerprint=?', (destination, fp)).fetchone()[0]
                if result['status'] != 'duplicate' or str(result['logid']) != original_id:
                    raise RuntimeError('Replay did not return duplicate with the original logid')
            print(json.dumps({'phase': phase, 'status': result['status'], 'logid': result['logid']}))
        elif phase == 'inspect':
            fetched = api.call('fetch', {'format': 'json', 'status': 'all', 'limit': 500, 'after_logid': 0})
            print(json.dumps({'count': fetched.get('count'), 'shape': shape(fetched),
                              'delivery_status': state.status(destination, fp)}))
        elif phase == 'compare':
            fetched = api.call('fetch', {'format': 'json', 'status': 'all', 'limit': 500, 'after_logid': 0})
            original_id = state.db.execute('SELECT remote_id FROM deliveries WHERE destination=? AND fingerprint=?', (destination, fp)).fetchone()[0]
            if fetched.get('count') != 1 or len(fetched.get('items', [])) != 1:
                raise RuntimeError('Expected exactly one destination record')
            item = fetched['items'][0]
            if str(item.get('APP_QRZRU_LOGID')) != original_id:
                raise RuntimeError('Fetch logid mismatch')
            comparison = compare_fields(data['qso'], item)
            result = {'logid': int(original_id), **comparison,
                      'confirmation_status': item.get('APP_QRZRU_STATUS')}
            print(json.dumps(result))
            if comparison['mismatched_fields'] or set(comparison['missing_fields']) - {'TIME_OFF', 'QSO_DATE_OFF'}:
                raise RuntimeError('Unexpected field differences')
            save(root / 'verified-fetch.json', result)
        elif phase == 'cache':
            count = pull(api, state.db, destination)
            rows = state.db.execute('SELECT logid, data FROM qrzru_cache WHERE destination=?', (destination,)).fetchall()
            print(json.dumps({'cache_count': count, 'cached': [{'logid': r[0], 'status': json.loads(r[1]).get('status')} for r in rows]}))
        elif phase == 'state':
            rows = state.db.execute('SELECT status, remote_id FROM deliveries WHERE destination=?', (destination,)).fetchall()
            class NoNetwork:
                def insert(self, *args):
                    raise AssertionError('Already-sent record attempted network upload')
            skipped = upload([data['qso']], station, destination, state, NoNetwork())
            print(json.dumps({'persisted_deliveries': rows, 'subsequent_sync': skipped,
                              'integrity_check': state.db.execute('PRAGMA integrity_check').fetchone()[0]}))
        elif phase == 'audit':
            status = api.call('status')
            fetched = api.call('fetch', {'format': 'json', 'status': 'all', 'limit': 500, 'after_logid': 0})
            rows = state.db.execute('SELECT status, remote_id FROM deliveries WHERE destination=?', (destination,)).fetchall()
            cache = state.db.execute('SELECT logid, data FROM qrzru_cache WHERE destination=?', (destination,)).fetchall()
            markers = [json.loads((root / (p + '-attempted.json')).read_text()) for p in ('insert', 'duplicate')]
            source = bridge.fetch()
            current = bridge.records(next(bridge.batches([with_client_id(station, source[0])]))) if len(source) == 1 else []
            result = {'remote_count': status.get('count_total'), 'fetch_count': fetched.get('count'),
                      'deliveries': rows, 'cache_logids': [r[0] for r in cache],
                      'cached_statuses': [json.loads(r[1])['status'] for r in cache],
                      'identical_replay_payload': markers[0]['payload_sha256'] == markers[1]['payload_sha256'],
                      'source_unchanged': current == [data['qso']],
                      'process_upload_disabled': os.getenv('QRZRU_UPLOAD') == '0',
                      'sqlite_integrity': state.db.execute('PRAGMA integrity_check').fetchone()[0]}
            save(root / 'audit-summary.json', result)
            print(json.dumps(result))
            if (result['remote_count'] != 1 or result['fetch_count'] != 1 or len(rows) != 1
                    or rows[0][0] != 'sent' or not result['identical_replay_payload']
                    or not result['source_unchanged'] or not result['process_upload_disabled']
                    or result['sqlite_integrity'] != 'ok'):
                raise RuntimeError('Final audit failed')
        else:
            raise RuntimeError('Unknown phase')
    finally:
        state.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('phase', choices=['prepare', 'insert', 'inspect', 'compare', 'duplicate', 'cache', 'state', 'audit'])
    parser.add_argument('--settings', default='/tests/.env')
    parser.add_argument('--callsign', help='Expected station callsign; required for prepare')
    args = parser.parse_args()
    try:
        run(args.phase, args.settings, args.callsign)
    except Exception as exc:
        # Never print urllib exceptions: they may contain an API key in the URL.
        print(json.dumps({'failed_phase': args.phase, 'error_type': type(exc).__name__}))
        sys.exit(1)
    finally:
        os.environ['QRZRU_UPLOAD'] = '0'
