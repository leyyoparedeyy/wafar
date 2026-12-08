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
        rejected = client.post('/api/import', files={'file': ('duplicate.xlsx', content, 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')})
        assert rejected.status_code == 400 and 'Serial-Number' in rejected.json()['detail']
        assert client.get('/api/tasks').json()['count'] == 1
        assert client.delete('/api/admin/tasks').status_code == 200
        backups = list((tmp_path / 'backups').glob('*.db'))
        assert len(backups) == 1
        with connect(backups[0]) as db:
            assert db.execute('SELECT COUNT(*) FROM tasks').fetchone()[0] == 1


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

