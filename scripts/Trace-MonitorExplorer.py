"""Reproduce the exact-build, static REA trace without executing Monitor."""

from argparse import ArgumentParser
import hashlib
import json
from pathlib import Path
import subprocess
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
METHODS = {
    '0x0600081b': 'CaricaTREEListBoxImmagini',
    '0x06000822': 'CaricaDocumento',
    '0x0600086a': 'CaricaDefinizioniCampi',
    '0x06000824': 'ApriImmagine',
    '0x0600089c': 'CaricaRecord',
}


def trace(reuse=None):
    expected = next(item for item in json.loads((ROOT / 'docs/evidence-index.json').read_text())['artifacts']
                    if item['name'] == 'Monitor.exe')
    target = ROOT / '.local/input/4s core/Core/Monitor.exe'
    before = hashlib.sha256(target.read_bytes()).hexdigest()
    if before != expected['sha256']:
        raise ValueError('Monitor does not match the indexed build; do not reuse its method tokens.')
    evidence = ROOT / '.local/evidence'
    evidence.mkdir(exist_ok=True)
    raw = Path(reuse) if reuse else evidence / f'monitor-explorer-rea-{uuid4().hex}.json'
    if not reuse:
        with raw.open('x', encoding='utf-8') as stream:
            subprocess.run([str(ROOT / '.local/tools/node-v24.22.3-win-x64/node.exe'),
                            str(ROOT / '.local/tools/package/scripts/rea.mjs'), 'inspect-managed-members',
                            str(target), '--type', 'ForService.frmModificaBatch', '--json'],
                           stdout=stream, check=True, timeout=180)
    record = json.loads(raw.read_text(encoding='utf-8-sig'))
    members = record['normalized_result']
    if (record['subject']['identity']['sha256'] != before or members['module']['mvid'] != expected['mvid']
            or members['coverage']['state'] != 'complete' or members['selection']['unmatched_type_names']):
        raise ValueError('REA identity, module or selected-type coverage did not match.')
    literals = {row['token']: row['value'] for row in members['user_strings']['literals']}
    selected = []
    # Raw strings remain local. Only build coordinates and bounded query anchors are shared in docs.
    for token, name in METHODS.items():
        method = next(row for row in members['methods'] if row['token'] == token)
        if method['name'] != name or method['declaring_type'] != 'ForService.frmModificaBatch':
            raise ValueError(f'Token {token} no longer identifies the intended declaring method.')
        selected.append({
            'token': token, 'name': name, 'declaring_type': method['declaring_type'],
            'il_sha256': method['body']['il_sha256'],
            'strings': [{'il_offset': row['il_offset'], 'token': row['operand'], 'value': literals[row['operand']]}
                        for row in method['body']['anchors'] if row['opcode'] == 'ldstr'],
            'calls': [{'il_offset': edge['il_offset'], 'token': edge['target_token'],
                       'declaring_type': edge['target_declaring_type'], 'name': edge['target_name']}
                      for edge in members['call_edges'] if edge['caller_token'] == token],
        })
    if hashlib.sha256(target.read_bytes()).hexdigest() != before:
        raise ValueError('Original Monitor changed during static inspection.')
    summary = {'evidence_id': record['evidence_id'], 'sha256': before, 'mvid': expected['mvid'],
               'coverage': members['coverage'], 'methods': selected, 'target_unchanged': True,
               'scope': 'Static CIL metadata and literals; no native execution or workflow acceptance.'}
    output = evidence / f'monitor-explorer-static-{uuid4().hex}.json'
    output.write_text(json.dumps(summary, indent=2), encoding='utf-8')
    print(json.dumps({'evidence_id': summary['evidence_id'], 'sha256': before, 'mvid': expected['mvid'],
                      'methods': list(METHODS.values()), 'target_unchanged': True}))


if __name__ == '__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--reuse', type=Path, help='Validate an existing complete local REA record.')
    trace(parser.parse_args().reuse)
