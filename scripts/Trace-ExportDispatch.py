"""Static registration trace and evidence-gap inventory; never execute vendor code."""

from argparse import ArgumentParser
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
SHA256 = '7b639c578ccc9695feefb16c0540faff39f412c96d4e71e8725f48bfb079cdbf'
MVID = 'ee4aea41-8278-420f-aafc-64505f150e09'
TYPE = 'Configurator.frmMainConfigurator'
METHODS = {'0x06000419': 'CaricaListaScheduler',
           '0x06000422': 'cBoxScheduler_SelectedValueChanged',
           '0x060003af': 'ButtonSalvaProcesso_Click'}
MARKERS = ('ServicesProcessMatch', 'SchedulerProcessMatch', 'Schedulers', 'Services',
           'Servers', 'SCHEDULER_EX', 'IDService', 'IDScheduler', 'IDProcess',
           'Scheduled', 'EndCor', 'EndErr', 'EndFai')
ASSOCIATIONS = MARKERS[:2]


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def trace(reuse=None, fixture=False):
    core = ROOT / '.local/input/4s core/Core'
    target = core / 'Configurator.exe'
    if digest(target) != SHA256:
        raise ValueError('Configurator differs from the recorded build; do not reuse tokens.')
    evidence = ROOT / '.local/evidence'
    evidence.mkdir(exist_ok=True)
    raw = Path(reuse) if reuse else evidence / f'export-registration-rea-{uuid4().hex}.json'
    if not reuse:
        with raw.open('xb') as stream:
            subprocess.run([str(ROOT / '.local/tools/node-v24.22.3-win-x64/node.exe'),
                            str(ROOT / '.local/tools/package/scripts/rea.mjs'), 'inspect-managed-members',
                            str(target), '--type', TYPE, '--json'], stdout=stream, check=True, timeout=180)
    record = json.loads(raw.read_bytes())
    members = record['normalized_result']
    if (record['subject']['identity']['sha256'] != SHA256 or digest(target) != SHA256
            or members['module']['mvid'] != MVID or members['coverage']['state'] != 'complete'
            or members['selection']['unmatched_type_names']):
        raise ValueError('REA identity or selected-type coverage did not match.')
    literals = {row['token']: row['value'] for row in members['user_strings']['literals']}
    anchors = []
    for token, name in METHODS.items():
        method = next(row for row in members['methods'] if row['token'] == token)
        if (method['name'], method['declaring_type']) != (name, TYPE):
            raise ValueError(f'The expected declaring method changed: {token}.')
        found = []
        for anchor in method['body']['anchors']:
            if anchor['opcode'] == 'ldstr':
                text = literals[anchor['operand']]
                # Publish marker names and offsets, never raw SQL, paths, or configured hosts.
                matches = [marker for marker in MARKERS if marker.casefold() in text.casefold()]
                if matches:
                    found.append({'il_offset': anchor['il_offset'], 'markers': matches})
        anchors.append({'token': token, 'method': name, 'strings': found})
    observed = {marker for method in anchors for anchor in method['strings'] for marker in anchor['markers']}
    if not set(ASSOCIATIONS) <= observed:
        raise ValueError('The expected dual registration paths were not observed.')

    binaries = sorted([*core.rglob('*.exe'), *core.rglob('*.dll')])
    binary_markers = []
    for path in binaries:
        contents = path.read_bytes()
        hits = [marker for marker in ASSOCIATIONS
                if marker.encode() in contents or marker.encode('utf-16-le') in contents]
        if hits:
            binary_markers.append({'sha256': hashlib.sha256(contents).hexdigest(), 'markers': hits,
                                   'is_configurator': path == target})
    profiles = sorted(core.rglob('*.json'))
    profile_hits = {marker: 0 for marker in ASSOCIATIONS}
    for path in profiles:
        contents = path.read_text(encoding='utf-8-sig', errors='replace').casefold()
        for marker in ASSOCIATIONS:
            profile_hits[marker] += int(marker.casefold() in contents)
    report = {'observed_at_utc': datetime.now(timezone.utc).isoformat(),
              'evidence_id': record['evidence_id'], 'sha256': SHA256, 'mvid': MVID,
              'declaring_type': TYPE, 'anchors': anchors,
              'supplied_inventory': {'binary_count': len(binaries), 'association_marker_hits': binary_markers,
                                     'json_file_count': len(profiles), 'json_association_marker_hits': profile_hits,
                                     'exporter_named_executable_count': sum('exporter' in p.stem.casefold()
                                                                          for p in binaries if p.suffix == '.exe')},
              'vendor_runtime_executed': False, 'vendor_outcomes_captured_by_this_script': False,
              'vendor_outcome_evidence': 'Not captured or validated; matching external runtime traces are required.',
              'missing_evidence': ['Same-process scheduler/service association row and linked registration',
                                   'Matched dispatcher and exporter executable identities',
                                   'Success and unexpected-exit traces with launch/result/SQL state changes'],
              'scope': 'Static Configurator registration and supplied-file marker inventory. '
                       'Marker absence does not rule out indirect registration or an unrecognized dispatcher.'}
    if fixture:
        from datavalidation_app.test_monitor_explorer_legacy import run_script
        snapshot = json.loads(run_script('Read-MonitorFingerprint.ps1'))
        report['isolated_fixture_registration_tables'] = {
            name: {'present': f'dbo.{name}' in snapshot,
                   'rows': len(json.loads(snapshot[f'dbo.{name}'] or '[]')) if f'dbo.{name}' in snapshot else None}
            for name in ('SchedulerProcessMatch', 'ServicesProcessMatch', 'Schedulers', 'Services', 'Servers')}
    destination = evidence / f'export-dispatch-review-{uuid4().hex}.json'
    destination.write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps(report, indent=2))
    print(f'Report: {destination.relative_to(ROOT)}')


if __name__ == '__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--reuse', type=Path, help='Revalidate a retained complete REA record.')
    parser.add_argument('--fixture', action='store_true', help='Read registration table presence in the marked fixture.')
    args = parser.parse_args()
    # Make repository imports available when invoked as python scripts/Trace-ExportDispatch.py.
    import sys
    sys.path.insert(0, str(ROOT))
    trace(args.reuse, args.fixture)
