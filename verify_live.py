import tempfile
from pathlib import Path
from app import app, initialize, connect
with tempfile.TemporaryDirectory() as d:
    app.config['DATABASE'] = str(Path(d)/'test.sqlite3')
    initialize()
    guest, staff = app.test_client(), app.test_client()
    for page in ('walks','slow','place12','place12'):
        assert guest.get('/visit/foyer?page='+page).status_code == 200
    with guest.session_transaction() as s:
        csrf = s['csrf']
    assert guest.post('/answer', data={'csrf':csrf,'goal':'work_study','return_page':'place12'}).status_code == 303
    with connect() as db:
        assert db.execute('SELECT COUNT(*) FROM page_events').fetchone()[0] == 4
        assert db.execute('SELECT COUNT(*) FROM visits').fetchone()[0] == 1
        assert db.execute('SELECT COUNT(*) FROM answers').fetchone()[0] == 1
    report = staff.get('/staff?view=show')
    assert report.status_code == 200
    assert 'открытий: <b>2</b>' in report.get_data(as_text=True)
    print('OK')
