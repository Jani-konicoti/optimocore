"""Reproduce the indexed Monitor statistics trace without executing vendor code."""

import hashlib
import json
from pathlib import Path
import subprocess
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
METHODS = {
    '0x0600040e': 'VisualizzaProfilo',
    '0x0600045a': 'StatisticToolStripMenuItem_Click',
    '0x0600045b': 'AbilitaFunzioni',
    '0x0600097d': 'InitializeComponent',
    '0x0600099e': 'frmStatistiche_Shown',
    '0x0600099f': 'Button1_Click',
    '0x060000c6': 'get_NumeroDocumenti',
    '0x060000c7': 'get_NumeroDocumentiErrati',
    '0x060000c8': 'get_NumeroDocumentiCancellati',
    '0x060000c9': 'get_NumeroFile',
    '0x060000cc': 'get_NumeroImmaginiDaFiles',
    '0x060000d4': 'get_Signatures',
    '0x060000d5': 'get_NumeroCampiForzati',
    '0x060000d6': 'get_NumeroCampiErrati',
    '0x060000d7': 'get_NumeroCampiOK',
    '0x060000d8': 'get_NumeroCampiEliminati',
    '0x060000d9': 'get_NumeroCampi',
    '0x060000da': 'get_NumeroTotaleCampi',
    '0x060000db': 'get_UtentiCorrezione',
}


def main():
    expected = next(row for row in json.loads((ROOT / 'docs/evidence-index.json').read_text(
        encoding='utf-8'))['artifacts'] if row['name'] == 'Monitor.exe')
    target = ROOT / '.local/input/4s core/Core/Monitor.exe'
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    if digest != expected['sha256']:
        raise ValueError('Monitor does not match the indexed build.')
    raw = ROOT / f'.local/evidence/monitor-statistics-rea-{uuid4().hex}.json'
    with raw.open('xb') as stream:
        subprocess.run([str(ROOT / '.local/tools/node-v24.22.3-win-x64/node.exe'),
                        str(ROOT / '.local/tools/package/scripts/rea.mjs'),
                        'inspect-managed-members', str(target),
                        '--type', 'ForService.frmMainMonitor', '--type', 'ForService.frmStatistiche',
                        '--type', 'ForService.ClassStatistiche', '--json'], stdout=stream,
                       check=True, timeout=180)
    record = json.loads(raw.read_bytes())
    n = record['normalized_result']
    if (n['artifact']['sha256'] != digest or n['module']['mvid'] != expected['mvid']
            or n['coverage']['state'] != 'complete' or n['selection']['unmatched_type_names']
            or hashlib.sha256(target.read_bytes()).hexdigest() != digest):
        raise ValueError('REA build identity or selected-type coverage changed.')
    strings = {row['token']: row['value'] for row in n['user_strings']['literals']}
    methods = []
    for token, name in METHODS.items():
        method = next(row for row in n['methods'] if row['token'] == token)
        if method['name'] != name:
            raise ValueError(f'Unexpected method identity: {token}.')
        methods.append(dict(token=token, name=name,
                            strings=[dict(il_offset=a['il_offset'], value=strings[a['operand']])
                                     for a in method['body']['anchors'] if a['opcode'] == 'ldstr'],
                            calls=[edge for edge in n['call_edges'] if edge['caller_token'] == token],
                            fields=[f for f in n['field_accesses'] if f['method_token'] == token]))
    summary = dict(evidence_id=record['evidence_id'], sha256=digest, mvid=expected['mvid'],
                   methods=methods, scope='Static original CIL; no vendor runtime acceptance.')
    raw.with_name(raw.stem + '-anchors.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')
    print(json.dumps(dict(evidence_id=record['evidence_id'], sha256=digest, mvid=expected['mvid'],
                          raw=str(raw.relative_to(ROOT)), target_unchanged=True)))


if __name__ == '__main__':
    main()
