"""Isolated SQL/Jet acceptance for configured compact dates and year fields."""

from datavalidation_app.legacy import LegacyWorkspace
from datavalidation_app.monitor import LegacyMonitor
from datavalidation_app.test_field_scopes_legacy import values
from datavalidation_app.test_monitor_legacy import fingerprint_source
from datavalidation_app.test_text_fields_legacy import expect_rejected


def exercise():
    protected = fingerprint_source()
    workspace = LegacyWorkspace.create(compact_dates=True)
    batch_id = workspace.batch_id
    print(f'Testing compact dates on batch {batch_id}.', flush=True)
    workspace.request('open')
    initial = workspace.request('read')
    fields = {field['name']: field for field in initial['documents'][0]['fields']}
    year = fields['DOCUMENT_YEAR']['id']
    stamp = fields['BATCH_STAMP']['id']
    reference = fields['REFERENCE']['id']
    assert fields['DOCUMENT_YEAR']['date_format'] == 'yyyy' and not fields['DOCUMENT_YEAR']['batch_field']
    assert fields['BATCH_STAMP']['date_format'] == 'ddMMyy' and fields['BATCH_STAMP']['batch_field']
    for field_id, invalid, mask in (
        (year, '0000', 'YYYY'), (year, '24', 'YYYY'), (year, '20x4', 'YYYY'), (year, '2024-01-01', 'YYYY'),
        (stamp, '290223', 'DDMMYY'), (stamp, '310424', 'DDMMYY'), (stamp, '000124', 'DDMMYY'),
        (stamp, '29/02/24', 'DDMMYY'), (stamp, '29024', 'DDMMYY'),
    ):
        expect_rejected(lambda: workspace.confirm(batch_id, 1, invalid, field_id=field_id), mask)
    assert values(workspace.request('read')) == values(initial)

    for position, ref, year_value in [(1, '1234', '2024'), (2, '5678', '1999')]:
        workspace.confirm(batch_id, position, ref, field_id=reference)
        workspace.confirm(batch_id, position, year_value, field_id=year)
    expect_rejected(lambda: workspace.finish(batch_id), 'Confirm every document')
    workspace.confirm(batch_id, 2, '290224', field_id=stamp)
    expected = values(workspace.request('read'))
    assert [row['DOCUMENT_YEAR'] for row in expected] == [('2024', 0), ('1999', 0)]
    assert [row['BATCH_STAMP'] for row in expected] == [('290224', 0), ('290224', 0)]
    assert values(workspace.request('published')) == values(initial)

    workspace.pause(batch_id)
    fresh = LegacyWorkspace(batch_id)
    assert fresh.request('published')['batch']['state'] == 'PAUSED'
    fresh.request('open')
    assert values(fresh.request('read')) == expected
    fresh.finish(batch_id)
    assert fresh.request('published')['batch']['state'] == 'DONE'
    monitor = LegacyMonitor()
    assert {row['name']: row['picture'] for row in monitor.job_definition(batch_id)['fields']
            if row['field_type'] == 'D'} == {'DOCUMENT_YEAR': 'YYYY', 'BATCH_STAMP': 'DDMMYY'}
    snapshot = monitor.batch_snapshot(batch_id)
    assert [(row['value'], row['status']) for row in snapshot['batch_fields']] == [('290224', 0)]
    assert values(fresh.request('published')) == expected
    assert fingerprint_source() == protected
    print(f'PASS: {batch_id} retained the configured year and compact date through pause, reopen and DONE.')


if __name__ == '__main__':
    exercise()
