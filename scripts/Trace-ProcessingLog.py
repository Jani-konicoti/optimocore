"""Trace the processing log writers and folder access check without running vendor code."""

import hashlib
import json
from pathlib import Path
import subprocess
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
CORE = ROOT / '.local/input/4s core/Core'
TARGETS = {
    'Monitor.exe': ('ac86a5241b0fdd4f13e4584f44d66a8693b40f2d684f5541baca9fb9c9c102d4',
                    '3f7e6564-3aac-4f67-ac54-6f8b82373506', 'ForService.frmMainMonitor',
                    {'0x0600040e': 'VisualizzaProfilo', '0x0600044e': 'OpenFolderToolStripMenuItem_Click',
                     '0x0600045b': 'AbilitaFunzioni'}),
    'CodeReader_2.1.0.11/4SERVICE_CodeReader.exe': (
        'fe672e3428d44547a418ec0572d23d3c88676beb0f4461a03590fd294eee15f6',
        '6c825c02-c705-4416-a6c9-86ded92eb7a2', 'FourService.Program',
        {'0x0600002c': 'Main', '0x0600002e': 'InitLogger'}),
    'ReleaseProcess/ReleaseProcessScheduler.exe': (
        '359bd1c1964a01681bd4ee240969e8982de9a245d9ea71ed85765b2358d21088',
        'bf48be45-011f-46b2-986b-cc7f3b196f3d', '_4Service.frmMain',
        {'0x06000003': 'LogTmp', '0x06000004': 'frmMain_Load'}),
    'ReleaseProcess/FourServiceLibraries.dll': (
        'e478d3a6d8241c415cb055368f5412a5aad7b4fde74a8ba6da9f344fd30b0e47',
        '529fd11d-9c43-4180-8791-5d77a4642f9e', 'FourService.Database',
        {'0x0600004b': 'RetrieveBatchPath'}),
}


def trace(name, sha256, mvid, type_name, methods, folder):
    target = CORE / name
    if hashlib.sha256(target.read_bytes()).hexdigest() != sha256:
        raise ValueError(f'{name} does not match the traced build.')
    raw = folder / f'{target.stem}.rea.json'
    with raw.open('xb') as stream:
        subprocess.run([str(ROOT / '.local/tools/node-v24.22.3-win-x64/node.exe'),
                        str(ROOT / '.local/tools/package/scripts/rea.mjs'), 'inspect-managed-members',
                        str(target), '--type', type_name, '--json'], stdout=stream, check=True, timeout=180)
    record = json.loads(raw.read_bytes())
    n = record['normalized_result']
    if (n['artifact']['sha256'] != sha256 or n['module']['mvid'] != mvid or n['coverage']['state'] != 'complete'
            or n['selection']['unmatched_type_names']):
        raise ValueError(f'REA identity or coverage changed for {name}.')
    strings = {row['token']: row['value'] for row in n['user_strings']['literals']}
    rows = []
    for token, method_name in methods.items():
        method = next(row for row in n['methods'] if row['token'] == token)
        if method['name'] != method_name or method['declaring_type'] != type_name:
            raise ValueError(f'Unexpected method identity: {token}.')
        rows.append(dict(
            token=token, name=method_name, parameters=method['signature']['parameter_types'],
            strings=[(a['il_offset'], strings[a['operand']]) for a in method['body']['anchors'] if a['opcode'] == 'ldstr'],
            calls=[(e['il_offset'], e['target_name'], e['target_token']) for e in n['call_edges'] if e['caller_token'] == token],
            fields=[(f['il_offset'], f['opcode'], f['field_name']) for f in n['field_accesses'] if f['method_token'] == token]))
    return dict(artifact=name, evidence_id=record['evidence_id'], sha256=sha256, mvid=mvid, methods=rows)


def main():
    folder = ROOT / f'.local/evidence/processing-log-rea-{uuid4().hex}'
    folder.mkdir()
    records = [trace(name, *identity, folder) for name, identity in TARGETS.items()]
    config = CORE / 'CodeReader_2.1.0.11/NLog.config'
    layout = next(line.strip() for line in config.read_text(encoding='utf-8').splitlines() if 'fileName=' in line)
    summary = dict(records=records, nlog_config=dict(sha256=hashlib.sha256(config.read_bytes()).hexdigest(), file_name=layout))
    (folder / 'anchors.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')
    print(json.dumps(dict(raw=str(folder.relative_to(ROOT)), nlog_config=summary['nlog_config'],
                          records=[{k: r[k] for k in ('artifact', 'evidence_id', 'sha256', 'mvid')} for r in records]), indent=1))


if __name__ == '__main__':
    main()
