"""Record static REA evidence for the indexed DataValidation field paths."""

from argparse import ArgumentParser
import hashlib
import json
from pathlib import Path
import subprocess
from uuid import uuid4


ROOT = Path(__file__).resolve().parents[1]
TYPE = 'ForService.frmMainDV'
METHODS = {'0x060002bd': 'CreaCampo', '0x06000282': 'VerificaValoreCampoCorrente',
           '0x060002dc': 'ScriviCampoSuDb'}
LITERALS = {'MaxLength', 'Uppercase', 'FRequired', 'FixedLength', 'Campo obbligatorio',
            'BatchField', 'DocField'}


def main(numeric=False):
    index = json.loads((ROOT / 'docs/evidence-index.json').read_text(encoding='utf-8'))
    expected = next(row for row in index['artifacts'] if row['name'] == 'DataValidation.exe')
    target = ROOT / '.local/input/4s core/Core/DataValidation.exe'
    if hashlib.sha256(target.read_bytes()).hexdigest() != expected['sha256']:
        raise ValueError('DataValidation does not match the indexed build.')

    evidence = ROOT / '.local/evidence'
    evidence.mkdir(exist_ok=True)
    prefix = 'numeric-fields' if numeric else 'required-text'
    output = evidence / f'{prefix}-rea-{uuid4().hex}.json'
    local_tools = ROOT / '.local/tools'
    with output.open('xb') as stream:
        subprocess.run([str(local_tools / 'node-v24.22.3-win-x64/node.exe'),
                        str(local_tools / 'package/scripts/rea.mjs'), 'inspect-managed-members',
                        str(target), '--type', TYPE, '--json'], stdout=stream, check=True, timeout=180)
    record = json.loads(output.read_bytes())
    members = record['normalized_result']
    if (record['subject']['identity']['sha256'] != expected['sha256']
            or hashlib.sha256(target.read_bytes()).hexdigest() != expected['sha256']
            or members['module']['mvid'] != expected['mvid']
            or members['coverage']['state'] != 'complete' or members['selection']['unmatched_type_names']):
        raise ValueError('REA identity, source hash or selected-type coverage did not match.')

    strings = {row['token']: row['value'] for row in members['user_strings']['literals']}
    print(record['evidence_id'], expected['sha256'], expected['mvid'])
    methods = {**METHODS, '0x060002a4': 'TextBox_KeyPress', '0x06000287': 'ElaboraScript',
               '0x060002f9': 'ValoreCalcolato', '0x06000319': 'VerificaData'} if numeric else METHODS
    captured_literals = LITERALS | {'CharType', 'N', 'Decimals', 'DecimalSeparator', 'Source', 'PreProc',
                                    'PostProc', 'PADL', 'SETRIGHT', 'it-IT'} if numeric else LITERALS
    captured_calls = {'set_MaxLength', 'IsNumeric', 'ToDouble', 'TryParseExact'} if numeric else {'set_MaxLength'}
    for token, name in methods.items():
        method = next(row for row in members['methods'] if row['token'] == token)
        if (method['name'], method['declaring_type']) != (name, TYPE):
            raise ValueError(f'Unexpected method for {token}.')
        literals = [(row['il_offset'], strings.get(row['operand'])) for row in method['body']['anchors']
                    if row['opcode'] == 'ldstr' and strings.get(row['operand']) in captured_literals]
        method_calls = captured_calls if name != 'ValoreCalcolato' else set()
        calls = [(edge['il_offset'], edge['target_name']) for edge in members['call_edges']
                 if edge['caller_token'] == token and (edge['target_name'] in method_calls
                     or (name == 'ValoreCalcolato' and edge['target_name'] == 'PadLeft'
                         and edge['il_offset'] == 15917))]
        print(token, name, sorted(literals + calls))
    print(output.relative_to(ROOT))


if __name__ == '__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--numeric', action='store_true', help='Include numeric format and keyboard anchors.')
    main(parser.parse_args().numeric)
