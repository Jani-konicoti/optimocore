"""Record the indexed Monitor's static site catalog and search anchors with REA."""

import hashlib
import json
from pathlib import Path
import subprocess
from uuid import uuid4


ROOT = Path(__file__).resolve().parents[1]
TYPE = 'ForService.frmMainMonitor'
ANCHORS = {
    '0x06000458': ('CaricaComboSedi', {129, 347}, {1643}),
    '0x0600041c': ('SearchingBatch', {1677, 2036, 3745, 4241, 4698, 6305}, {3735, 4688}),
}


def main():
    index = json.loads((ROOT / 'docs/evidence-index.json').read_text(encoding='utf-8'))
    expected = next(row for row in index['artifacts'] if row['name'] == 'Monitor.exe')
    target = ROOT / '.local/input/4s core/Core/Monitor.exe'
    if hashlib.sha256(target.read_bytes()).hexdigest() != expected['sha256']:
        raise ValueError('Monitor does not match the indexed build.')
    evidence = ROOT / '.local/evidence'
    evidence.mkdir(exist_ok=True)
    raw = evidence / f'monitor-site-search-rea-{uuid4().hex}.json'
    local_tools = ROOT / '.local/tools'
    with raw.open('xb') as stream:
        subprocess.run([str(local_tools / 'node-v24.22.3-win-x64/node.exe'),
                        str(local_tools / 'package/scripts/rea.mjs'), 'inspect-managed-members', str(target),
                        '--type', TYPE, '--type', 'ForService.frmCercaBatch', '--json'],
                       stdout=stream, check=True, timeout=180)
    record = json.loads(raw.read_bytes())
    members = record['normalized_result']
    if (record['subject']['identity']['sha256'] != expected['sha256']
            or hashlib.sha256(target.read_bytes()).hexdigest() != expected['sha256']
            or members['module']['mvid'] != expected['mvid'] or members['coverage']['state'] != 'complete'
            or members['selection']['unmatched_type_names']):
        raise ValueError('REA identity, source hash or type coverage did not match.')
    strings = {row['token']: row['value'] for row in members['user_strings']['literals']}
    print(record['evidence_id'], expected['sha256'], expected['mvid'])
    for token, (name, literal_offsets, call_offsets) in ANCHORS.items():
        method = next(row for row in members['methods'] if row['token'] == token)
        if (method['name'], method['declaring_type']) != (name, TYPE):
            raise ValueError(f'Unexpected method for {token}.')
        literals = [(row['il_offset'], strings[row['operand']]) for row in method['body']['anchors']
                    if row['opcode'] == 'ldstr' and row['il_offset'] in literal_offsets]
        calls = [(edge['il_offset'], edge['target_name']) for edge in members['call_edges']
                 if edge['caller_token'] == token and edge['il_offset'] in call_offsets]
        if {offset for offset, _ in literals} != literal_offsets or {offset for offset, _ in calls} != call_offsets:
            raise ValueError(f'Missing expected anchors for {name}.')
        print(token, name, sorted(literals + calls))
    print(raw.relative_to(ROOT))


if __name__ == '__main__':
    main()
