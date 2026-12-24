from io import BytesIO
from pathlib import Path
import hashlib
import os
import subprocess
import sys

from openpyxl import Workbook, load_workbook
from fastapi.testclient import TestClient
import pytest

from app.config import EXCEL_COLUMNS
from app.database import connect, init_db
from app.date_utils import normalize_date
from app.excel_service import export_workbook, import_workbook
import app.main as main_module


ROOT = Path(__file__).resolve().parent.parent
SAMPLE = ROOT / "Dummy_Deployment_List_100.xlsx"


def staff_sign_in(client, staff_id='Beyond2026', password='Beyond@123'):
    return client.post('/api/staff/login', json={'staff_id': staff_id, 'password': password})


def test_preview_edit_and_commit(tmp_path, monkeypatch):
    monkeypatch.setattr(main_module, 'DATABASE_PATH', tmp_path / 'data' / 'preview.db')
    book = Workbook()
    sheet = book.active
    sheet.title = 'CRYSTAL PLAZA'
    sheet.append(['Upgrade schedule'])
    sheet.append(['Name', 'Contact number', 'DATE APP'])
    sheet.append(['A', '0123456789', 'TBC'])
    sheet.append(['B'])
    book.create_sheet('Inventory')
    stream = BytesIO()
    book.save(stream)
    files = {'file': ('preview.xlsx', stream.getvalue())}
    preview = '/api/import?preview=true'
    with TestClient(main_module.app) as client:
        assert client.post(preview, files=files).status_code == 401
        staff_sign_in(client)
        client.post('/api/supervisor/unlock', json={'pin':'1234'})
        first = client.post(preview, files=files).json()
        assert first['breakdown'] == [dict(sheet='CRYSTAL PLAZA', header=2, added=1, updated=0, skipped=1)]
        assert [item['row'] for item in first['review']] == [3, 4]
        assert first['excluded'][0].startswith('Inventory:')
        data = {'corrections':'{"CRYSTAL PLAZA":{"3":{"appointment_date":"2026-12-18"},"4":{"contact_number":"0123456780"}}}'}
        second = client.post(preview, files=files, data=data).json()
        assert second['review'] == [] and second['inserted'] == 2
        assert client.get('/api/tasks').json()['count'] == 0
        assert not client.get('/api/imports').json()['batches']
        data['expected'] = second['expected']
        assert client.post('/api/import', files=files, data=data).json()['inserted'] == 2
        assert client.post('/api/import', files=files, data=data).status_code == 409
        assert len(client.get('/api/imports').json()['batches']) == 1
        tasks = client.get('/api/tasks').json()['tasks']
        assert all(task['site'] == 'Crystal Plaza' for task in tasks)
        assert any(task['appointment_date'] == '2026-12-18' for task in tasks)


def test_storage_and_guarded_cleanup(tmp_path, monkeypatch):
    db = tmp_path / 'data' / 'usage.db'
    monkeypatch.setattr(main_module, 'DATABASE_PATH', db)
    path = '/api/admin/backups/cleanup?days=30'
    with TestClient(main_module.app) as client:
        staff_sign_in(client)
        assert client.post(path, json=['test']).status_code == 401
        client.post('/api/supervisor/unlock', json={'pin':'1234'})
        old = main_module.backup_database(db)
        newest = main_module.backup_database(db)
        os.utime(old, (100,100))
        os.utime(newest, (200,200))
        stats = client.get('/api/admin/backups').json()['storage']
        assert stats['database'] > 0 and stats['backups'] == old.stat().st_size + newest.stat().st_size
        assert client.post(path, json=[old.name, newest.name]).status_code == 409
        assert old.exists()
        assert client.post(path, json=[old.name]).json()['deleted'] == 1
        assert newest.exists() and not old.exists()


def test_delete_task_attachment_requires_staff_and_saves_backup(tmp_path, monkeypatch):
    from contextlib import closing
    api_db = tmp_path / 'data' / 'files.db'
    monkeypatch.setattr(main_module, 'DATABASE_PATH', api_db)
    with TestClient(main_module.app) as client:
        assert client.delete('/api/tasks/1/attachments/1').status_code == 401
        assert staff_sign_in(client).status_code == 200
        assert client.post('/api/supervisor/unlock', json={'pin': '1234'}).status_code == 200
        task_id = client.post('/api/tasks', json={'engineer':'ALI','hostname':'PC-1','client_name':'Demo','appointment_date':'2026-12-20'}).json()['task']['id']
        assert client.post(f'/api/tasks/{task_id}/attachments', files=[('files', ('file.pdf', b'file contents', 'application/pdf'))]).status_code == 201
        file_id = client.get(f'/api/tasks/{task_id}/attachments').json()['attachments'][0]['id']
        assert client.delete(f'/api/tasks/999/attachments/{file_id}').status_code == 404
        original_backup = main_module.backup_database
        def fail_backup(_path):
            raise OSError('disk unavailable')
        monkeypatch.setattr(main_module, 'backup_database', fail_backup)
        assert client.delete(f'/api/tasks/{task_id}/attachments/{file_id}').status_code == 500
        assert len(client.get(f'/api/tasks/{task_id}/attachments').json()['attachments']) == 1
        monkeypatch.setattr(main_module, 'backup_database', original_backup)
        assert client.post('/api/supervisor/lock').status_code == 200
        assert client.delete(f'/api/tasks/{task_id}/attachments/{file_id}').status_code == 200
        assert client.get(f'/api/tasks/{task_id}/attachments').json()['attachments'] == []
        assert client.get(f'/api/tasks/{task_id}/attachments/{file_id}').status_code == 404
        with closing(connect(next((tmp_path / 'backups').glob('*.db')))) as db:
            assert db.execute('SELECT content FROM task_attachments WHERE id=?', (file_id,)).fetchone()[0] == b'file contents'
        with closing(connect(api_db)) as db:
            assert db.execute("SELECT count(*) FROM audit_log WHERE action='task.attachment.deleted'").fetchone()[0] == 1


def test_task_attachments_access_multiple_files_and_backup(tmp_path, monkeypatch):
    from contextlib import closing
    api_db = tmp_path / 'data' / 'reports.db'
    monkeypatch.setattr(main_module, 'DATABASE_PATH', api_db)
    with TestClient(main_module.app) as client:
        assert client.get('/api/tasks/1/attachments').status_code == 401
        assert client.post('/api/tasks/1/attachments', files=[('files', ('report.pdf', b'example', 'application/pdf'))]).status_code == 401
        assert staff_sign_in(client).status_code == 200
        assert client.post('/api/supervisor/unlock', json={'pin':'1234'}).status_code == 200
        task = client.post('/api/tasks', json={'engineer':'ALI','hostname':'PC-1','client_name':'Demo','appointment_date':'2026-12-20'}).json()['task']
        task_id = task['id']
        upload = client.post(f'/api/tasks/{task_id}/attachments', files=[
            ('files', ('service.pdf', b'pdf bytes', 'application/pdf')),
            ('files', ('photo.jpg', b'image bytes', 'image/jpeg')),
        ])
        assert upload.status_code == 201 and upload.json()['count'] == 2
        tasks = client.get('/api/tasks').json()['tasks']
        assert next(item for item in tasks if item['id'] == task_id)['attachment_count'] == 2
        updated = client.patch(f'/api/tasks/{task_id}', json={'checklist': {'client_contacted': True}}).json()['task']
        assert updated['attachment_count'] == 2
        assert next(item for item in updated['checklist'] if item['key'] == 'client_contacted')['checked'] is True
        files = client.get(f'/api/tasks/{task_id}/attachments').json()['attachments']
        assert {item['filename'] for item in files} == {'service.pdf', 'photo.jpg'}
        pdf = next(item for item in files if item['filename'] == 'service.pdf')
        download = client.get(f"/api/tasks/{task_id}/attachments/{pdf['id']}")
        assert download.content == b'pdf bytes'
        assert download.headers['content-disposition'].startswith('attachment;')
        assert download.headers['x-content-type-options'] == 'nosniff'
        assert client.get(f"/api/tasks/999/attachments/{pdf['id']}").status_code == 404
        assert client.post(f'/api/tasks/{task_id}/attachments', files=[('files', ('malware.exe', b'x', 'application/octet-stream'))]).status_code == 400
        assert client.post(f'/api/tasks/{task_id}/attachments', files=[('files', ('large.pdf', b'x' * (10 * 1024 * 1024 + 1), 'application/pdf'))]).status_code == 413
        assert len(client.get(f'/api/tasks/{task_id}/attachments').json()['attachments']) == 2
        assert client.post('/api/supervisor/lock').status_code == 200
        assert client.get(f'/api/tasks/{task_id}/attachments').status_code == 200
        assert client.post('/api/supervisor/unlock', json={'pin':'1234'}).status_code == 200
        assert client.delete(f'/api/admin/tasks/{task_id}').status_code == 200
        backup = next((tmp_path / 'backups').glob('*.db'))
        with closing(connect(backup)) as db:
            assert db.execute('SELECT count(*) FROM task_attachments WHERE task_id=?', (task_id,)).fetchone()[0] == 2
        with closing(connect(api_db)) as db:
            assert db.execute('SELECT count(*) FROM task_attachments WHERE task_id=?', (task_id,)).fetchone()[0] == 0


@pytest.fixture(autouse=True)
def sample_workbook_if_missing(tmp_path, monkeypatch):
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(EXCEL_COLUMNS)
    for index in range(100):
        sheet.append(['ADI', f'HOST-{index:03}', f'Client {index:03}', '0123456789', 'Level 2',
                      'user', 'Windows 11', f'SERIAL-{index:03}', 'Laptop', '2026-12-05', '', 'Pending'])
    sample = tmp_path / 'sample.xlsx'
    workbook.save(sample)
    monkeypatch.setitem(globals(), 'SAMPLE', sample)


def test_date_normalization():
    assert normalize_date("3-Dec", default_year=2026) == "2026-12-03"
    assert normalize_date("04 December 2026") == "2026-12-04"
    assert normalize_date("2026-12-05") == "2026-12-05"
    assert normalize_date("14.12.2026") == "2026-12-14"
    assert normalize_date("1.2.2027") == "2027-02-01"
    assert normalize_date("15th Dec 26") == "2026-12-15"
    assert normalize_date("16TH Dec 2026") == "2026-12-16"
    assert normalize_date("16\u00a0December 2026") == "2026-12-16"


def test_persistent_storage_configuration(tmp_path):
    env = os.environ.copy()
    env.update(APP_STORAGE_DIR=str(tmp_path), APP_ENV="development")
    result = subprocess.run(
        [sys.executable, "-c", "from app.config import DATABASE_PATH; from app.database import backup_directory; print(DATABASE_PATH); print(backup_directory(DATABASE_PATH))"],
        cwd=ROOT, env=env, capture_output=True, text=True, check=True,
    )
    lines = result.stdout.splitlines()
    assert Path(lines[0]) == tmp_path / "data" / "fieldflow.db"
    assert Path(lines[1]) == tmp_path / "backups"


def test_production_rejects_short_initial_credentials(tmp_path, monkeypatch):
    monkeypatch.setattr(main_module, "DATABASE_PATH", tmp_path / "data" / "test.db")
    monkeypatch.setattr(main_module, "APP_ENV", "production")
    monkeypatch.setattr(main_module, "STAFF_ID", "staff-team")
    monkeypatch.setattr(main_module, "STAFF_PASSWORD", "short")
    monkeypatch.setattr(main_module, "SUPERVISOR_PIN", "9876")
    with pytest.raises(RuntimeError, match="staff password"):
        with TestClient(main_module.app):
            pass


def test_supervisor_can_delete_audit_event_and_selected_backup(tmp_path, monkeypatch):
    api_db = tmp_path / 'data' / 'deletions.db'
    monkeypatch.setattr(main_module, 'DATABASE_PATH', api_db)
    with TestClient(main_module.app) as client:
        assert client.delete('/api/supervisor/audit-log/1').status_code == 401
        assert client.delete('/api/admin/backups/fieldflow_20261207T123456123456Z_abcdef.db').status_code == 401
        assert staff_sign_in(client).status_code == 200
        assert client.delete('/api/supervisor/audit-log/1').status_code == 401
        assert client.post('/api/supervisor/unlock', json={'pin': '1234'}).status_code == 200
        events = client.get('/api/supervisor/audit-log').json()['events']
        event_id = events[0]['id']
        assert client.delete(f'/api/supervisor/audit-log/{event_id}').status_code == 200
        backups = client.get('/api/admin/backups').json()['backups']
        assert len(backups) == 1
        db = connect(tmp_path / 'backups' / backups[0]['filename'])
        try:
            assert db.execute('SELECT 1 FROM audit_log WHERE id=?', (event_id,)).fetchone()
        finally:
            db.close()
        assert client.delete('/api/admin/backups/not-a-backup.db').status_code == 400
        filename = backups[0]['filename']
        assert client.delete(f'/api/admin/backups/{filename}').status_code == 200
        assert client.delete(f'/api/admin/backups/{filename}').status_code == 404
        assert client.get('/api/admin/backups').json()['backups'] == []
        actions = [item['action'] for item in client.get('/api/supervisor/audit-log').json()['events']]
        assert 'audit.deleted' in actions and 'backup.deleted' in actions


def test_import_alternate_headers_without_status_preserves_existing_status(tmp_path):
    db_path = tmp_path / "test.db"
    init_db(db_path)
    workbook = Workbook()
    sheet = workbook.active
    headers = EXCEL_COLUMNS[:-1].copy()
    headers[3] = "Contact number"
    headers[5] = "Last-Logged-On-User"
    headers[9] = "DATE APPOINTMENT"
    sheet.append(headers)
    sheet.append(["AIMAN HARIS", "HOST-1", "Demo Client", "018-7869924", "Bangi", "188507", "Windows 11", "BNC5RG3", "Latitude 3420", "9-Dec", ""])
    contents = BytesIO()
    workbook.save(contents)
    contents.seek(0)
    with connect(db_path) as db:
        assert import_workbook(db, contents, "demo.xlsx")["inserted"] == 1
        task = db.execute("SELECT * FROM tasks").fetchone()
        assert task["status"] == "Pending"
        assert task["contact_number"] == "018-7869924"
        assert task["last_logged_on"] == "188507"
        db.execute("UPDATE tasks SET status='In Progress' WHERE id=?", (task["id"],))
        contents.seek(0)
        assert import_workbook(db, contents, "demo.xlsx")["updated"] == 1
        assert db.execute("SELECT status FROM tasks").fetchone()[0] == "In Progress"


def test_import_reordered_headers_and_extra_columns(tmp_path):
    db_path = tmp_path / "test.db"
    init_db(db_path)
    workbook = Workbook()
    sheet = workbook.active
    headers = ["Extra notes", *reversed(EXCEL_COLUMNS[:-1]), "Other field"]
    values = ["ignored", *reversed(["ALI", "PC-1", "Client", "0123", "Bangi", "user", "Windows", "SERIAL-1", "Laptop", "2026-12-09", ""]), "ignored"]
    sheet.append(headers)
    sheet.append(values)
    contents = BytesIO()
    workbook.save(contents)
    contents.seek(0)
    with connect(db_path) as db:
        assert import_workbook(db, contents, "demo.xlsx")["inserted"] == 1
        row = db.execute("SELECT * FROM tasks").fetchone()
        assert (row["hostname"], row["client_name"], row["status"]) == ("PC-1", "Client", "Pending")


def test_import_location_alias_without_remark_preserves_existing_remark(tmp_path):
    db_path = tmp_path / 'test.db'
    init_db(db_path)
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(EXCEL_COLUMNS)
    sheet.append(['ALI', 'PC-1', 'Client', '', 'Old', '', '', 'SERIAL-1', '', '2026-12-09', 'Keep this', 'Pending'])
    data = BytesIO()
    workbook.save(data)
    data.seek(0)
    with connect(db_path) as db:
        assert import_workbook(db, data, 'first.xlsx')['inserted'] == 1
        sheet.delete_cols(11)
        sheet.cell(1, 5, 'Location emailed from user')
        sheet.cell(2, 5, 'New location')
        data = BytesIO()
        workbook.save(data)
        data.seek(0)
        assert import_workbook(db, data, 'second.xlsx')['updated'] == 1
        task = db.execute('SELECT location, remark FROM tasks').fetchone()
        assert (task['location'], task['remark']) == ('New location', 'Keep this')


def test_multiple_location_columns_preserve_both_and_accept_missing_values(tmp_path):
    db_path = tmp_path / 'locations.db'
    init_db(db_path)
    book = Workbook()
    sheet = book.active
    sheet.title = 'BRANCH'
    sheet.append(['ENGINEER', 'Name', 'Contact number', 'Location', 'Location emailed from user'])
    sheet.append(['ALI', 'First', '0123456789', 'Branch A', 'Floor 3'])
    sheet.append(['ALI', 'Second', '0123456790', '', 'Branch B'])
    sheet.append(['ALI', 'Third', '0123456791', 'Branch C', 'Branch C, Floor 2'])
    data = BytesIO()
    book.save(data)
    data.seek(0)
    with connect(db_path) as db:
        result = import_workbook(db, data, 'locations.xlsx')
        assert result['inserted'] == 3 and result['skipped'] == 0
        assert any('multiple Location columns combined' in warning for warning in result['warnings'])
        locations = {row['client_name']: row['location'] for row in db.execute('SELECT client_name,location FROM tasks')}
        assert locations == {'First':'Branch A; Floor 3', 'Second':'Branch B', 'Third':'Branch C, Floor 2'}


def test_import_all_task_sheets_and_reimport_name_phone_without_erasing_fields(tmp_path):
    db_path = tmp_path / 'test.db'
    init_db(db_path)
    book = Workbook()
    book.active.title = 'CRYSTAL PLAZA'
    for index, title in enumerate(('CRYSTAL PLAZA', 'CENTRE', 'BANGI', 'BRANCH')):
        sheet = book[title] if index == 0 else book.create_sheet(title)
        sheet.append(['ENGINEER', 'Name', 'Contact number', 'Location emailed from user'])
        sheet.append(['ALI', f'Client {index}', f'012345600{index}', title])
    inventory = book.create_sheet('MIGRATION')
    inventory.append(EXCEL_COLUMNS)
    inventory.append(['ALI', 'IGNORE-PC', 'Not a task', '', '', '', '', 'IGNORE-1', '', '', '', ''])
    data = BytesIO()
    book.save(data)
    data.seek(0)
    with connect(db_path) as db:
        first = import_workbook(db, data, 'multi.xlsx')
        assert (first['inserted'], first['updated'], first['skipped']) == (4, 0, 0)
        task = db.execute("SELECT * FROM tasks WHERE client_name='Client 0'").fetchone()
        db.execute("UPDATE tasks SET remark='Saved', status='Completed', appointment_date='2026-12-20', status_web_modified=1, remark_web_modified=1, date_web_modified=1 WHERE id=?", (task['id'],))
        db.execute("UPDATE task_checklist SET checked=1 WHERE task_id=? AND item_key='completed'", (task['id'],))
        data.seek(0)
        second = import_workbook(db, data, 'multi.xlsx')
        assert (second['inserted'], second['updated']) == (0, 4)
        result = db.execute('SELECT * FROM tasks WHERE id=?', (task['id'],)).fetchone()
        assert (result['remark'], result['status'], result['appointment_date']) == ('Saved', 'Completed', '2026-12-20')
        assert db.execute("SELECT checked FROM task_checklist WHERE task_id=? AND item_key='completed'", (task['id'],)).fetchone()[0] == 1


def test_cross_sheet_serial_conflict_is_reported_without_overwriting(tmp_path):
    db_path = tmp_path / 'test.db'
    init_db(db_path)
    book = Workbook()
    first = book.active
    first.title = 'BANGI'
    first.append(['ENGINEER', 'Hostname', 'Serial-Number'])
    first.append(['ALI', 'PC-1', 'SERIAL-1'])
    second = book.create_sheet('CENTRE')
    second.append(['ENGINEER', 'Hostname', 'Serial-Number'])
    second.append(['ALI', 'PC-2', 'SERIAL-1'])
    data = BytesIO()
    book.save(data)
    data.seek(0)
    with connect(db_path) as db:
        result = import_workbook(db, data, 'conflict.xlsx')
        assert (result['inserted'], result['skipped']) == (1, 1)
        assert 'conflicts' in result['errors'][0]
        assert db.execute('SELECT hostname FROM tasks').fetchone()[0] == 'PC-1'


def test_same_device_different_engineers_survive_reimport_with_independent_progress(tmp_path):
    from contextlib import closing
    db_path = tmp_path / 'data' / 'engineers.db'
    init_db(db_path)
    book = Workbook()
    sheet = book.active
    sheet.append(['ENGINEER', 'Hostname', 'Name', 'Contact number', 'Serial-Number', 'DATE APP'])
    sheet.append(['ALI', 'SHARED-PC', 'Client', '0123456789', 'SERIAL-1', '2026-12-20'])
    data = BytesIO()
    book.save(data)
    data.seek(0)
    with closing(connect(db_path)) as db:
        assert import_workbook(db, data, 'first.xlsx')['inserted'] == 1
        ali = db.execute("SELECT id FROM tasks WHERE engineer='ALI'").fetchone()['id']
        db.execute("UPDATE tasks SET status='Completed', remark='Ali finished', appointment_date='2026-12-22', status_web_modified=1, remark_web_modified=1, date_web_modified=1 WHERE id=?", (ali,))
        db.execute("UPDATE task_checklist SET checked=1 WHERE task_id=? AND item_key='completed'", (ali,))
        db.execute("INSERT INTO task_attachments(task_id,filename,size_bytes,uploaded_at,content) VALUES(?, 'report.pdf', 3, '2026-12-20', ?)", (ali, b'pdf'))
        db.commit()
    # Simulate a database from the old version, then verify migration backs it up.
    with closing(connect(db_path)) as db:
        db.execute('DROP INDEX idx_tasks_hostname_unique')
        db.execute('DROP INDEX idx_tasks_serial_unique')
        db.execute("CREATE UNIQUE INDEX idx_tasks_hostname_unique ON tasks(hostname COLLATE NOCASE) WHERE hostname <> ''")
        db.execute("CREATE UNIQUE INDEX idx_tasks_serial_unique ON tasks(trim(serial_number) COLLATE NOCASE) WHERE serial_number IS NOT NULL AND trim(serial_number) <> ''")
        db.commit()
    init_db(db_path)
    backups = list((tmp_path / 'backups').glob('*.db'))
    assert len(backups) == 1
    init_db(db_path)
    assert len(list((tmp_path / 'backups').glob('*.db'))) == 1
    with closing(connect(backups[0])) as backup:
        assert backup.execute('SELECT content FROM task_attachments WHERE task_id=?', (ali,)).fetchone()[0] == b'pdf'
    sheet.append(['ABU', 'SHARED-PC', 'Client', '0198765432', 'SERIAL-1', '2026-12-21'])
    data = BytesIO()
    book.save(data)
    data.seek(0)
    with closing(connect(db_path)) as db:
        result = import_workbook(db, data, 'both.xlsx')
        assert (result['inserted'], result['updated'], result['skipped']) == (1, 1, 0)
        ali_row = db.execute("SELECT * FROM tasks WHERE engineer='ALI'").fetchone()
        abu_row = db.execute("SELECT * FROM tasks WHERE engineer='ABU'").fetchone()
        assert (ali_row['id'], ali_row['status'], ali_row['remark'], ali_row['appointment_date']) == (ali, 'Completed', 'Ali finished', '2026-12-22')
        assert (abu_row['status'], abu_row['appointment_date']) == ('Pending', '2026-12-21')
        assert db.execute("SELECT checked FROM task_checklist WHERE task_id=? AND item_key='completed'", (ali,)).fetchone()[0] == 1
        assert db.execute('SELECT content FROM task_attachments WHERE task_id=?', (ali,)).fetchone()[0] == b'pdf'
        db.commit()
        data.seek(0)
        again = import_workbook(db, data, 'both.xlsx')
        assert (again['inserted'], again['updated'], again['skipped']) == (0, 2, 0)
        assert db.execute('SELECT count(*) FROM tasks').fetchone()[0] == 2


def test_engineer_index_migration_stops_if_backup_fails(tmp_path, monkeypatch):
    from contextlib import closing
    import app.database as database_module
    db_path = tmp_path / 'data' / 'legacy.db'
    init_db(db_path)
    with closing(connect(db_path)) as db:
        db.execute('DROP INDEX idx_tasks_hostname_unique')
        db.execute("CREATE UNIQUE INDEX idx_tasks_hostname_unique ON tasks(hostname COLLATE NOCASE) WHERE hostname <> ''")
        db.commit()
    def fail_backup(_path):
        raise OSError('backup unavailable')
    monkeypatch.setattr(database_module, 'backup_database', fail_backup)
    with pytest.raises(OSError, match='backup unavailable'):
        init_db(db_path)
    with closing(connect(db_path)) as db:
        sql = db.execute("SELECT sql FROM sqlite_master WHERE name='idx_tasks_hostname_unique'").fetchone()[0]
        assert 'engineer' not in sql.lower()


def test_missing_engineer_does_not_overwrite_multiple_existing_device_tasks(tmp_path):
    from contextlib import closing
    db_path = tmp_path / 'test.db'
    init_db(db_path)
    book = Workbook()
    sheet = book.active
    sheet.append(['ENGINEER', 'Hostname', 'Name', 'Serial-Number'])
    sheet.append(['ALI', 'PC-1', 'Client', 'SERIAL-1'])
    sheet.append(['ABU', 'PC-1', 'Client', 'SERIAL-1'])
    data = BytesIO()
    book.save(data)
    data.seek(0)
    with closing(connect(db_path)) as db:
        assert import_workbook(db, data, 'first.xlsx')['inserted'] == 2
        sheet.cell(2, 1, '')
        sheet.delete_rows(3)
        data = BytesIO()
        book.save(data)
        data.seek(0)
        result = import_workbook(db, data, 'no-engineer.xlsx')
        assert (result['inserted'], result['updated'], result['skipped']) == (0, 0, 1)
        assert 'provide an engineer' in result['errors'][0]


def test_supervisor_can_assign_same_device_to_different_engineers(tmp_path, monkeypatch):
    api_db = tmp_path / 'data' / 'assignments.db'
    monkeypatch.setattr(main_module, 'DATABASE_PATH', api_db)
    with TestClient(main_module.app) as client:
        assert staff_sign_in(client).status_code == 200
        assert client.post('/api/supervisor/unlock', json={'pin': '1234'}).status_code == 200
        task = {'engineer': 'ALI', 'client_name': 'Client', 'hostname': 'PC-1', 'serial_number': 'SERIAL-1', 'appointment_date': '2026-12-20'}
        assert client.post('/api/tasks', json=task).status_code == 201
        task['engineer'] = 'ABU'
        assert client.post('/api/tasks', json=task).status_code == 201
        assert client.post('/api/tasks', json=task).status_code == 409
        assert client.get('/api/tasks', params={'engineer':'ALI'}).json()['count'] == 1
        assert client.get('/api/tasks', params={'engineer':'ABU'}).json()['count'] == 1


def test_problem_rows_do_not_block_safe_rows_or_erase_existing_date(tmp_path):
    db_path = tmp_path / 'test.db'
    init_db(db_path)
    book = Workbook()
    sheet = book.active
    sheet.title = 'CENTRE'
    sheet.append(['ENGINEER', 'Hostname', 'Name', 'Serial-Number', 'DATE APP'])
    sheet.append(['ALI', 'PC-1', 'First', 'SERIAL-1', '2026-12-20'])
    sheet.append(['ALI', 'PC-2', 'Conflicting', 'SERIAL-1', '2026-12-21'])
    sheet.append(['ALI', 'PC-3', 'Safe', 'SERIAL-3', 'TBC'])
    sheet.append(['ALI', 'PC-4', 'Safe too', 'SERIAL-4', '2026-12-22'])
    data = BytesIO()
    book.save(data)
    data.seek(0)
    with connect(db_path) as db:
        first = import_workbook(db, data, 'mixed.xlsx')
        assert (first['inserted'], first['updated'], first['skipped']) == (3, 0, 1)
        assert 'CENTRE row 3' in first['errors'][0] and 'CENTRE row 2' in first['errors'][0]
        assert any('CENTRE row 4' in warning and 'TBC' in warning for warning in first['warnings'])
        assert db.execute("SELECT appointment_date FROM tasks WHERE hostname='PC-3'").fetchone()[0] is None
        db.execute("UPDATE tasks SET appointment_date='2026-12-28' WHERE hostname='PC-3'")
        data.seek(0)
        second = import_workbook(db, data, 'mixed.xlsx')
        assert (second['inserted'], second['updated'], second['skipped']) == (0, 3, 1)
        assert db.execute("SELECT appointment_date FROM tasks WHERE hostname='PC-3'").fetchone()[0] == '2026-12-28'


def test_ambiguous_name_phone_existing_records_are_skipped(tmp_path):
    db_path = tmp_path / 'test.db'
    init_db(db_path)
    book = Workbook()
    book.active.append(['Name', 'Contact number'])
    book.active.append(['Same Person', '0123456789'])
    data = BytesIO()
    book.save(data)
    data.seek(0)
    with connect(db_path) as db:
        first = import_workbook(db, data, 'first.xlsx')
        row = db.execute('SELECT * FROM tasks').fetchone()
        db.execute("INSERT INTO tasks(client_name,contact_number,created_at,updated_at) VALUES(?,?,?,?)", (row['client_name'], row['contact_number'], row['created_at'], row['updated_at']))
        data.seek(0)
        result = import_workbook(db, data, 'second.xlsx')
        assert first['inserted'] == 1
        assert (result['inserted'], result['updated'], result['skipped']) == (0, 0, 1)
        assert 'ambiguous' in result['errors'][0]


def test_supervisor_can_edit_task_with_only_name_and_phone(tmp_path, monkeypatch):
    api_db = tmp_path / 'data' / 'phone-only.db'
    monkeypatch.setattr(main_module, 'DATABASE_PATH', api_db)
    with TestClient(main_module.app) as client:
        assert staff_sign_in(client).status_code == 200
        assert client.post('/api/supervisor/unlock', json={'pin': '1234'}).status_code == 200
        payload = {'engineer': 'ALI', 'client_name': 'Demo Client', 'contact_number': '0123456789', 'appointment_date': '2026-12-20'}
        created = client.post('/api/tasks', json=payload)
        assert created.status_code == 201
        payload['remark'] = 'Updated'
        edited = client.put(f"/api/admin/tasks/{created.json()['task']['id']}", json=payload)
        assert edited.status_code == 200
        assert edited.json()['task']['remark'] == 'Updated'
        payload['contact_number'] = ''
        assert client.post('/api/tasks', json=payload).status_code == 422


def test_import_unknown_serial_is_not_a_duplicate_or_overwrite(tmp_path):
    db_path = tmp_path / "test.db"
    init_db(db_path)
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(EXCEL_COLUMNS)
    sheet.append(["ALI", "PC-1", "Client 1", "", "", "", "", "SERIAL-1", "", "2026-12-09", "", ""])
    contents = BytesIO()
    workbook.save(contents)
    contents.seek(0)
    with connect(db_path) as db:
        import_workbook(db, contents, "first.xlsx")
        sheet.cell(2, 8, "Unknown")
        sheet.append(["ALI", "PC-2", "Client 2", "", "", "", "", "unknown", "", "2026-12-09", "", ""])
        sheet.append(["ALI", "PC-3", "Client 3", "", "", "", "", "UNKNOWN", "", "2026-12-09", "", ""])
        contents = BytesIO()
        workbook.save(contents)
        contents.seek(0)
        result = import_workbook(db, contents, "second.xlsx")
        assert (result["updated"], result["inserted"]) == (1, 2)
        rows = db.execute("SELECT hostname, serial_number FROM tasks ORDER BY hostname").fetchall()
        assert [(row["hostname"], row["serial_number"]) for row in rows] == [("PC-1", "SERIAL-1"), ("PC-2", ""), ("PC-3", "")]


def test_import_prefers_appointment_worksheet_over_active_inventory(tmp_path):
    db_path = tmp_path / "test.db"
    init_db(db_path)
    workbook = Workbook()
    inventory = workbook.active
    inventory.title = "MIGRATION"
    inventory.append(EXCEL_COLUMNS)
    inventory.append(["ALI", "INVENTORY-PC", "Inventory", "", "", "", "", "INV-SERIAL", "", "2026-12-09", "", ""])
    appointments = workbook.create_sheet("APPOINTMENT")
    appointments.append(EXCEL_COLUMNS[:-1])
    appointments.append(["ALI", "APPOINTMENT-PC", "Client", "", "", "", "", "APPT-SERIAL", "", "2026-12-09", ""])
    contents = BytesIO()
    workbook.save(contents)
    contents.seek(0)
    with connect(db_path) as db:
        assert import_workbook(db, contents, "demo.xlsx")["inserted"] == 1
        assert db.execute("SELECT hostname FROM tasks").fetchone()[0] == "APPOINTMENT-PC"


def test_import_sample_and_preserve_web_changes(tmp_path):
    db_path = tmp_path / "test.db"
    init_db(db_path)
    db = connect(db_path)
    try:
        with SAMPLE.open("rb") as source:
            result = import_workbook(db, source, SAMPLE.name)
        db.commit()
        assert result["inserted"] == 100
        assert result["updated"] == 0
        assert db.execute("SELECT COUNT(*) FROM tasks").fetchone()[0] == 100
        assert db.execute("SELECT COUNT(*) FROM tasks WHERE source='excel' AND import_batch_id=?", (result["batch_id"],)).fetchone()[0] == 100

        first = db.execute("SELECT * FROM tasks ORDER BY id LIMIT 1").fetchone()
        db.execute(
            "UPDATE tasks SET status='Completed', remark='Finished on site', appointment_date='2026-12-09', status_web_modified=1, remark_web_modified=1, date_web_modified=1 WHERE id=?",
            (first["id"],),
        )
        db.commit()
        with SAMPLE.open("rb") as source:
            second = import_workbook(db, source, SAMPLE.name)
        db.commit()
        protected = db.execute("SELECT * FROM tasks WHERE id=?", (first["id"],)).fetchone()
        assert second["updated"] == 100
        assert protected["status"] == "Completed"
        assert protected["remark"] == "Finished on site"
        assert protected["appointment_date"] == "2026-12-09"
    finally:
        db.close()


def test_export_exact_columns(tmp_path):
    db_path = tmp_path / "test.db"
    init_db(db_path)
    db = connect(db_path)
    try:
        with SAMPLE.open("rb") as source:
            import_workbook(db, source, SAMPLE.name)
        db.commit()
        output = export_workbook(db)
        workbook = load_workbook(BytesIO(output.read()), read_only=True)
        sheet = workbook.active
        assert [cell.value for cell in sheet[1]] == EXCEL_COLUMNS
        assert sheet.max_row == 101
        assert sheet.max_column == 12
    finally:
        db.close()


def test_api_reschedule_moves_task_and_survives_reimport(tmp_path, monkeypatch):
    api_db = tmp_path / "api.db"
    monkeypatch.setattr(main_module, "DATABASE_PATH", api_db)
    with TestClient(main_module.app) as client:
        page = client.get("/")
        assert page.status_code == 200
        assert "Beyond2U" in page.text

        # Admin routes reject users until the PIN creates an HttpOnly session cookie.
        with SAMPLE.open("rb") as source:
            locked_import = client.post(
                "/api/import",
                files={"file": (SAMPLE.name, source, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
            )
        assert locked_import.status_code == 401
        assert client.get("/api/export").status_code == 401
        assert client.post(
            "/api/tasks",
            json={
                "engineer": "ADI",
                "hostname": "LOCKED-MANUAL",
                "client_name": "Locked manual client",
                "appointment_date": "2026-12-07",
            },
        ).status_code == 401
        assert staff_sign_in(client).status_code == 200
        assert client.post("/api/supervisor/unlock", json={"pin": "wrong"}).status_code == 401
        assert client.post("/api/supervisor/unlock", json={"pin": "1234"}).status_code == 200
        assert client.get("/api/supervisor/session").json()["unlocked"] is True
        assert client.get("/api/export").status_code == 200

        with SAMPLE.open("rb") as source:
            response = client.post(
                "/api/import",
                files={"file": (SAMPLE.name, source, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
            )
        assert response.status_code == 200
        first = client.get("/api/tasks").json()["tasks"][0]
        for field in ("hostname", "client_name", "serial_number", "location"):
            value = first[field]
            if value:
                results = client.get("/api/tasks", params={"search": value[:5].swapcase(), "engineer": first["engineer"], "appointment_date": first["appointment_date"]}).json()["tasks"]
                assert first["id"] in {item["id"] for item in results}
        assert client.get("/api/tasks", params={"search": "%"}).json()["count"] == 0
        original = client.get("/api/tasks", params={"engineer": "ADI", "appointment_date": "2026-12-05"}).json()["tasks"]
        task = original[0]
        changed = client.patch(
            f"/api/tasks/{task['id']}",
            json={
                "status": "Reschedule",
                "appointment_date": "2026-12-06",
                "remark": "Client requested another day",
                "checklist": {"client_contacted": True},
            },
        )
        assert changed.status_code == 200
        assert next(item for item in changed.json()["task"]["checklist"] if item["key"] == "client_contacted")["checked"] is True
        old_ids = {item["id"] for item in client.get("/api/tasks", params={"engineer": "ADI", "appointment_date": "2026-12-05"}).json()["tasks"]}
        new_ids = {item["id"] for item in client.get("/api/tasks", params={"engineer": "ADI", "appointment_date": "2026-12-06"}).json()["tasks"]}
        assert task["id"] not in old_ids
        assert task["id"] in new_ids

        # Re-import the workbook with one new Excel row. Existing protected fields
        # survive, while the new client is inserted as Pending in the new batch.
        workbook = load_workbook(SAMPLE)
        workbook.active.append([
            "ADI", "NEW-HOST-101", "New Excel Client", "012-3456789", "Level 8",
            "20261206", "Windows 11 - 24H2", "NEW-SERIAL-101", "Test Model",
            "7-Dec", "Added in Excel", "Completed",
        ])
        modified = BytesIO()
        workbook.save(modified)
        modified.seek(0)
        second_import = client.post(
            "/api/import",
            files={"file": ("Deployment_With_New_Client.xlsx", modified, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        )
        assert second_import.status_code == 200
        assert second_import.json()["inserted"] == 1
        assert second_import.json()["updated"] == 100
        protected = client.get("/api/tasks", params={"engineer": "ADI", "appointment_date": "2026-12-06"}).json()["tasks"]
        updated = next(item for item in protected if item["id"] == task["id"])
        assert updated["status"] == "Reschedule"
        assert updated["remark"] == "Client requested another day"
        assert next(item for item in updated["checklist"] if item["key"] == "client_contacted")["checked"] is True

        new_task = client.get("/api/tasks", params={"search": "NEW-HOST-101"}).json()["tasks"][0]
        assert new_task["status"] == "Pending"
        batches = client.get("/api/imports").json()["batches"]
        assert len(batches) == 2
        newest = batches[0]
        assert newest["inserted_count"] == 1
        assert newest["linked_task_count"] == 1

        deleted = client.delete(f"/api/imports/{newest['id']}")
        assert deleted.status_code == 200
        assert deleted.json()["deleted_tasks"] == 1
        assert client.get("/api/tasks", params={"search": "NEW-HOST-101"}).json()["count"] == 0
        assert client.get("/api/tasks").json()["count"] == 100

        assert client.post("/api/supervisor/lock").status_code == 200
        assert client.delete("/api/admin/tasks").status_code == 401


def test_static_logo_discovery_and_removed_upload(tmp_path, monkeypatch):
    monkeypatch.setattr(main_module, "DATABASE_PATH", tmp_path / "logo.db")
    monkeypatch.setattr(main_module, "STATIC_DIR", tmp_path)
    with TestClient(main_module.app) as client:
        assert client.get("/api/brand").json()["logo_url"] is None
        (tmp_path / "beyond2u-logo.png").write_bytes(b"test")
        assert client.get("/api/brand").json()["logo_url"].startswith("/static/beyond2u-logo.png?v=")
        assert client.post("/api/supervisor/logo").status_code == 404


def test_security_upload_serial_and_backup(tmp_path, monkeypatch):
    api_db = tmp_path / "data" / "portal.db"
    monkeypatch.setattr(main_module, "DATABASE_PATH", api_db)
    with TestClient(main_module.app) as client:
        assert client.post('/api/supervisor/change-pin', json={'current_pin': '1234', 'new_pin': '5678'}).status_code == 401
        assert staff_sign_in(client).status_code == 200
        assert client.post('/api/supervisor/unlock', json={'pin': '1234'}).status_code == 200
        assert client.post('/api/supervisor/change-pin', json={'current_pin': 'wrong', 'new_pin': '5678'}).status_code == 400
        assert client.post('/api/supervisor/change-pin', json={'current_pin': '1234', 'new_pin': '1234'}).status_code == 422
        assert client.post('/api/supervisor/change-pin', json={'current_pin': '1234', 'new_pin': '5678'}).status_code == 200
        assert client.get('/api/supervisor/session').json()['unlocked'] is False
        assert client.get('/api/imports').status_code == 401
        with connect(api_db) as db:
            stored = db.execute("SELECT value FROM app_settings WHERE key='supervisor_pin'").fetchone()[0]
            assert stored.startswith('pbkdf2_sha256$') and '5678' not in stored
        client.post('/api/supervisor/lock')
        assert client.post('/api/supervisor/unlock', json={'pin': '1234'}).status_code == 401
        assert client.post('/api/supervisor/unlock', json={'pin': '5678'}).status_code == 200
        assert client.post('/api/import', files={'file': ('bad.xlsx', b'bad', 'application/octet-stream')}).status_code == 400
        assert client.post('/api/import', files={'file': ('big.xlsx', b'x' * (10 * 1024 * 1024 + 1), 'application/octet-stream')}).status_code == 413
        task = {'engineer': 'ADI', 'client_name': 'Test', 'hostname': 'HOST-A', 'serial_number': 'SERIAL-A', 'appointment_date': '2026-12-06'}
        manual = client.post('/api/tasks', json=task)
        assert manual.status_code == 201
        assert manual.json()['task']['source'] == 'manual'
        assert manual.json()['task']['created_at']
        assert client.get('/api/tasks', params={'source': 'manual'}).json()['count'] == 1
        assert client.get('/api/tasks', params={'source': 'excel'}).json()['count'] == 0
        assert client.get('/api/summary').json()['manual_count'] == 1
        task.update(hostname='HOST-B', serial_number='serial-a')
        duplicate = client.post('/api/tasks', json=task)
        assert duplicate.status_code == 409 and 'Serial-Number' in duplicate.json()['detail']
        workbook = load_workbook(SAMPLE)
        workbook.active.append(['ADI', 'HOST-B', 'Duplicate', '', '', '', '', 'serial-a', '', '6-Dec', '', 'Pending'])
        content = BytesIO()
        workbook.save(content)
        content.seek(0)
        imported = client.post('/api/import', files={'file': ('duplicate.xlsx', content, 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')})
        assert imported.status_code == 200
        assert (imported.json()['inserted'], imported.json()['skipped']) == (100, 1)
        assert any('already belongs' in error for error in imported.json()['errors'])
        assert client.get('/api/tasks').json()['count'] == 101
        assert client.delete('/api/admin/tasks').status_code == 200
        backups = list((tmp_path / 'backups').glob('*.db'))
        assert len(backups) == 1
        with connect(backups[0]) as db:
            assert db.execute('SELECT COUNT(*) FROM tasks').fetchone()[0] == 101


def test_read_only_get_and_supervisor_single_task_actions(tmp_path, monkeypatch):
    api_db = tmp_path / 'data' / 'portal.db'
    monkeypatch.setattr(main_module, 'DATABASE_PATH', api_db)
    with TestClient(main_module.app) as client:
        assert client.get('/api/health').json() == {'status': 'ok', 'database': 'ok'}
        assert staff_sign_in(client).status_code == 200
        assert client.post('/api/supervisor/unlock', json={'pin': '1234'}).status_code == 200
        payload = {'engineer': 'ADI', 'client_name': 'Client', 'hostname': 'HOST', 'serial_number': 'SERIAL', 'appointment_date': '2026-12-06'}
        task = client.post('/api/tasks', json=payload).json()['task']
        with connect(api_db) as db:
            db.execute('DELETE FROM task_checklist WHERE task_id=? AND item_key=?', (task['id'], 'completed'))
            db.commit()
            before = db.execute('SELECT COUNT(*) FROM task_checklist').fetchone()[0]
        assert client.get('/api/tasks').status_code == 200
        assert client.get('/api/summary').status_code == 200
        with connect(api_db) as db:
            assert db.execute('SELECT COUNT(*) FROM task_checklist').fetchone()[0] == before
        client.post('/api/supervisor/lock')
        assert client.put(f"/api/admin/tasks/{task['id']}", json=payload).status_code == 401
        assert client.delete(f"/api/admin/tasks/{task['id']}").status_code == 401
        client.post('/api/supervisor/unlock', json={'pin': '1234'})
        payload['location'] = 'Tower 3'
        edited = client.put(f"/api/admin/tasks/{task['id']}", json=payload)
        assert edited.status_code == 200 and edited.json()['task']['location'] == 'Tower 3'
        assert client.delete(f"/api/admin/tasks/{task['id']}").status_code == 200
        assert client.get('/api/tasks').json()['count'] == 0
        backup = next((tmp_path / 'backups').glob('*.db'))
        with connect(backup) as db:
            assert db.execute('SELECT location FROM tasks WHERE id=?', (task['id'],)).fetchone()[0] == 'Tower 3'


def test_health_reports_unavailable_database(tmp_path, monkeypatch):
    api_db = tmp_path / 'portal.db'
    monkeypatch.setattr(main_module, 'DATABASE_PATH', api_db)
    with TestClient(main_module.app) as client:
        monkeypatch.setattr(main_module, 'DATABASE_PATH', tmp_path / 'missing.db')
        assert client.get('/api/health').status_code == 503
        assert not (tmp_path / 'missing.db').exists()


def test_shared_staff_gate_rotation_and_cross_engineer_access(tmp_path, monkeypatch):
    api_db = tmp_path / 'data' / 'portal.db'
    monkeypatch.setattr(main_module, 'DATABASE_PATH', api_db)
    with TestClient(main_module.app) as first:
        assert first.get('/api/meta').status_code == 401
        assert first.get('/api/tasks').status_code == 401
        assert first.patch('/api/tasks/1', json={'remark':'blocked'}).status_code == 401
        assert first.post('/api/supervisor/unlock', json={'pin':'1234'}).status_code == 401
        assert staff_sign_in(first, password='wrong').status_code == 401
        assert staff_sign_in(first).status_code == 200
        assert first.get('/api/supervisor/staff-credentials').status_code == 401
        assert first.post('/api/supervisor/unlock', json={'pin':'1234'}).status_code == 200
        assert first.get('/api/supervisor/staff-credentials').json() == {'staff_id':'Beyond2026'}
        common={'client_name':'Client','appointment_date':'2026-12-06'}
        a=first.post('/api/tasks', json={**common,'engineer':'ADI','hostname':'ADI-PC'}).json()['task']
        b=first.post('/api/tasks', json={**common,'appointment_date':'2026-12-07','engineer':'ALI','hostname':'ALI-PC'}).json()['task']
        first.post('/api/supervisor/lock')
        assert first.get('/api/tasks').json()['count'] == 2
        assert first.get('/api/tasks',params={'appointment_date':'2026-12-06'}).json()['count'] == 1
        assert first.get('/api/tasks',params={'engineer':'ALI'}).json()['tasks'][0]['id'] == b['id']
        assert first.patch(f"/api/tasks/{a['id']}",json={'checklist':{'client_contacted':True}}).status_code == 200
        check = first.patch(f"/api/tasks/{a['id']}",json={'checklist':{'appointment_confirmed':True}}).json()['task']
        assert check['status'] == 'Pending'
        assert sum(item['checked'] for item in check['checklist']) == 2
        assert first.patch(f"/api/tasks/{b['id']}",json={'status':'In Progress'}).status_code == 200
        assert first.put('/api/supervisor/staff-credentials',json={'staff_id':'Team2027','password':'new-password'}).status_code == 401
        with TestClient(main_module.app) as second:
            assert staff_sign_in(second).status_code == 200
            assert first.post('/api/supervisor/unlock', json={'pin':'1234'}).status_code == 200
            assert first.put('/api/supervisor/staff-credentials',json={'staff_id':'Team2027','password':'short'}).status_code == 422
            changed=first.put('/api/supervisor/staff-credentials',json={'staff_id':'Team2027','password':'new-password'})
            assert changed.status_code == 200
            assert first.get('/api/tasks').status_code == 401
            assert second.get('/api/tasks').status_code == 401
            assert staff_sign_in(second).status_code == 401
            assert staff_sign_in(second,'Team2027','new-password').status_code == 200
            assert second.get('/api/tasks').json()['count'] == 2
            with connect(api_db) as db:
                stored=db.execute("SELECT value FROM app_settings WHERE key='staff_password_hash'").fetchone()[0]
                assert stored.startswith('pbkdf2_sha256$') and 'new-password' not in stored
    with TestClient(main_module.app) as restarted:
        assert staff_sign_in(restarted,'Team2027','new-password').status_code == 200
        assert restarted.get('/api/tasks').json()['count'] == 2


def test_https_cookies_and_revocable_supervisor_session(tmp_path, monkeypatch):
    api_db = tmp_path / 'data' / 'secure.db'
    monkeypatch.setattr(main_module, 'DATABASE_PATH', api_db)
    monkeypatch.setattr(main_module, 'COOKIE_SECURE', True)
    with TestClient(main_module.app, base_url='https://testserver') as client:
        staff_response = staff_sign_in(client)
        assert staff_response.status_code == 200
        assert 'secure' in staff_response.headers['set-cookie'].lower()
        unlock_response = client.post('/api/supervisor/unlock', json={'pin': '1234'})
        assert unlock_response.status_code == 200
        assert 'secure' in unlock_response.headers['set-cookie'].lower()
        assert client.get('/api/supervisor/session').json()['unlocked'] is True
        assert client.post('/api/supervisor/lock').status_code == 200
        assert client.get('/api/supervisor/session').json()['unlocked'] is False
        assert client.get('/api/imports').status_code == 401


def test_supervisor_session_expiry_and_production_default_guard(tmp_path, monkeypatch):
    api_db = tmp_path / 'data' / 'production.db'
    monkeypatch.setattr(main_module, 'DATABASE_PATH', api_db)
    monkeypatch.setattr(main_module, 'APP_ENV', 'production')
    with pytest.raises(RuntimeError, match='default staff credentials'):
        with TestClient(main_module.app):
            pass

    monkeypatch.setattr(main_module, 'APP_ENV', 'development')
    with TestClient(main_module.app) as client:
        assert staff_sign_in(client).status_code == 200
        assert client.post('/api/supervisor/unlock', json={'pin': '1234'}).status_code == 200
        token = client.cookies.get(main_module.SUPERVISOR_COOKIE_NAME)
        with connect(api_db) as db:
            row = db.execute(
                'SELECT token_hash FROM supervisor_sessions'
            ).fetchone()
            assert row['token_hash'] == hashlib.sha256(token.encode()).hexdigest()
            db.execute('UPDATE supervisor_sessions SET expires_at=0')
            db.commit()
        assert client.get('/api/supervisor/session').json()['unlocked'] is False
        assert client.get('/api/imports').status_code == 401


def test_audit_log_redacts_remark_and_backup_restore_revokes_sessions(tmp_path, monkeypatch):
    api_db = tmp_path / 'data' / 'restore.db'
    monkeypatch.setattr(main_module, 'DATABASE_PATH', api_db)
    with TestClient(main_module.app) as client:
        assert staff_sign_in(client).status_code == 200
        assert client.post('/api/supervisor/unlock', json={'pin': '1234'}).status_code == 200

        original = client.post('/api/tasks', json={
            'engineer': 'ADI',
            'client_name': 'Original task',
            'hostname': 'ORIGINAL-PC',
            'appointment_date': '2026-12-07',
        }).json()['task']
        sensitive_remark = 'Private client information should not be logged'
        assert client.patch(
            f"/api/tasks/{original['id']}",
            json={'remark': sensitive_remark, 'status': 'In Progress'},
        ).status_code == 200
        events = client.get('/api/supervisor/audit-log').json()['events']
        update_event = next(event for event in events if event['action'] == 'task.updated')
        assert update_event['details']['fields'] == ['status', 'remark']
        assert update_event['details']['status'] == 'In Progress'
        assert sensitive_remark not in str(events)

        assert client.delete('/api/admin/tasks').status_code == 200
        backups = client.get('/api/admin/backups').json()['backups']
        valid_backup = next(backup for backup in backups if backup['valid'])
        later = client.post('/api/tasks', json={
            'engineer': 'ALI',
            'client_name': 'Later task',
            'hostname': 'LATER-PC',
            'appointment_date': '2026-12-08',
        }).json()['task']

        backup_dir = tmp_path / 'backups'
        invalid_backup = backup_dir / 'fieldflow_20261207T123456123456Z_abcdef.db'
        invalid_backup.write_bytes(b'not a SQLite database')
        rejected = client.post(f"/api/admin/backups/{invalid_backup.name}/restore")
        assert rejected.status_code == 400
        assert client.get('/api/tasks').json()['count'] == 1

        restored = client.post(
            f"/api/admin/backups/{valid_backup['filename']}/restore"
        )
        assert restored.status_code == 200
        assert restored.json()['safety_backup']
        assert client.get('/api/staff/session').status_code == 401
        with connect(api_db) as db:
            tasks = db.execute('SELECT id, hostname FROM tasks ORDER BY id').fetchall()
            assert [(row['id'], row['hostname']) for row in tasks] == [
                (original['id'], 'ORIGINAL-PC')
            ]
            restore_event = db.execute(
                "SELECT action, details_json FROM audit_log ORDER BY id DESC LIMIT 1"
            ).fetchone()
            assert restore_event['action'] == 'backup.restored'
            assert restored.json()['safety_backup'] in restore_event['details_json']
            safety_db = backup_dir / restored.json()['safety_backup']
        with connect(safety_db) as db:
            assert db.execute('SELECT hostname FROM tasks').fetchone()[0] == later['hostname']

