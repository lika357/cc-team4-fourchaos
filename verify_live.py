import tempfile
import os
import base64
from pathlib import Path
from app import app, initialize, connect
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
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
    assert staff.get('/staff', headers={'CF-Connecting-IP':'192.0.2.1'}).status_code == 403
    os.environ['ISKRA_STAFF_PASSWORD'] = 'test-only-password'
    assert staff.get('/staff').status_code == 401
    auth = 'Basic ' + base64.b64encode(b'marketer:test-only-password').decode()
    assert staff.get('/staff?view=show', headers={'Authorization':auth}).status_code == 200
    print('OK')
