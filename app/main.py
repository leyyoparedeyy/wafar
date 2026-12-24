from __future__ import annotations

from contextlib import asynccontextmanager, closing
from datetime import date, datetime, timedelta, timezone
import shutil
import hmac
import hashlib
import json
import secrets
import time
from pathlib import Path
import sqlite3
from io import BytesIO
from zipfile import BadZipFile
from urllib.parse import quote

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from .auth import create_session_token, require_staff, require_supervisor, session_is_valid, hash_pin, verify_pin
from .config import (
    APP_ENV,
    CHECKLIST_ITEMS,
    BRAND_LOGO_STEM,
    COOKIE_SECURE,
    DATABASE_PATH,
    STATIC_DIR,
    STATUSES,
    SUPERVISOR_COOKIE_NAME,
    SUPERVISOR_PIN,
    SUPERVISOR_SESSION_HOURS,
    STAFF_ID, STAFF_PASSWORD, STAFF_COOKIE_NAME, STAFF_SESSION_SECONDS,
)
from .database import (
    backup_database,
    db_session,
    ensure_checklist,
    init_db,
    list_database_backups,
    resolve_backup_path,
    restore_database,
    task_to_dict,
    utc_now,
    write_audit,
)
from .date_utils import normalize_date
from .excel_service import FIELD_MAP, export_workbook, import_workbook
from .schemas import SupervisorPinChange, SupervisorUnlock, TaskCreate, TaskUpdate, StaffLogin, StaffCredentials


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db(DATABASE_PATH)
    _app.state.database_path = DATABASE_PATH
    with db_session(DATABASE_PATH) as db:
        settings = dict(db.execute(
            "SELECT key,value FROM app_settings WHERE key IN ('staff_id','staff_password_hash','supervisor_pin')"
        ).fetchall())
        has_staff_credentials = "staff_id" in settings
        if APP_ENV == "production":
            default_staff_password = (
                verify_pin("Beyond@123", settings["staff_password_hash"])
                if "staff_password_hash" in settings
                else STAFF_PASSWORD == "Beyond@123"
            )
            default_supervisor_pin = (
                verify_pin("1234", settings["supervisor_pin"])
                if "supervisor_pin" in settings
                else SUPERVISOR_PIN == "1234"
            )
            staff_id = settings.get("staff_id", STAFF_ID)
            if staff_id == "Beyond2026" or default_staff_password:
                raise RuntimeError("Change the default staff credentials before production startup")
            if default_supervisor_pin:
                raise RuntimeError("Change the default Supervisor PIN before production startup")
            if not 3 <= len(staff_id) <= 64 or not staff_id.isprintable() or staff_id != staff_id.strip():
                raise RuntimeError("Production staff ID must be 3–64 printable characters without surrounding spaces")
            if "staff_password_hash" not in settings and (
                not 8 <= len(STAFF_PASSWORD) <= 128 or not STAFF_PASSWORD.isprintable()
                or STAFF_PASSWORD != STAFF_PASSWORD.strip()
            ):
                raise RuntimeError("Production staff password must be 8–128 printable characters without surrounding spaces")
            if "supervisor_pin" not in settings and (
                not 4 <= len(SUPERVISOR_PIN) <= 64 or not SUPERVISOR_PIN.isprintable()
                or SUPERVISOR_PIN != SUPERVISOR_PIN.strip()
            ):
                raise RuntimeError("Production Supervisor PIN must be 4–64 printable characters without surrounding spaces")
        if not has_staff_credentials:
            db.execute("INSERT INTO app_settings(key,value) VALUES('staff_id',?)", (STAFF_ID,))
        if "staff_password_hash" not in settings:
            db.execute("INSERT OR IGNORE INTO app_settings(key,value) VALUES('staff_password_hash',?)", (hash_pin(STAFF_PASSWORD),))
    yield


app = FastAPI(
    title="Beyond2U Field Deployment & Appointment Portal",
    version="1.1.0",
    lifespan=lifespan,
)


LOGO_SIGNATURES = {
    ".png": lambda data: data.startswith(b"\x89PNG\r\n\x1a\n"),
    ".jpg": lambda data: data.startswith(b"\xff\xd8\xff"),
    ".webp": lambda data: len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP",
}


def check_login_limit(key: str) -> None:
    now = int(time.time())
    with db_session(DATABASE_PATH) as db:
        row = db.execute('SELECT failures, first_failure FROM auth_attempts WHERE attempt_key=?', (key,)).fetchone()
        if row and row['failures'] >= 5 and now - row['first_failure'] < 60:
            raise HTTPException(status_code=429, detail='Too many attempts. Please wait one minute and try again.')


def record_login_attempt(key: str, success: bool) -> None:
    now = int(time.time())
    with db_session(DATABASE_PATH) as db:
        if success:
            db.execute('DELETE FROM auth_attempts WHERE attempt_key=?', (key,))
        else:
            db.execute('''INSERT INTO auth_attempts(attempt_key,failures,first_failure) VALUES(?,1,?)
                          ON CONFLICT(attempt_key) DO UPDATE SET
                          failures=CASE WHEN ?-first_failure>=60 THEN 1 ELSE failures+1 END,
                          first_failure=CASE WHEN ?-first_failure>=60 THEN ? ELSE first_failure END''',
                       (key, now, now, now, now))


def _audit(
    db: sqlite3.Connection,
    action: str,
    entity_type: str,
    entity_id: str | int | None = None,
    details: dict | None = None,
) -> None:
    row = db.execute("SELECT value FROM app_settings WHERE key='staff_id'").fetchone()
    write_audit(db, row[0] if row else "unknown", action, entity_type, entity_id, details)


def _current_logo_path() -> Path | None:
    for suffix in LOGO_SIGNATURES:
        candidate = STATIC_DIR / f"{BRAND_LOGO_STEM}{suffix}"
        if candidate.is_file():
            return candidate
    return None


def _logo_payload() -> dict:
    logo_path = _current_logo_path()
    return {
        "company": "Beyond2u Sdn Bhd",
        "title": "Beyond2U — Field Deployment & Appointment Portal",
        "subtitle": "Client Rollout & Daily Operations",
        "logo_url": (
            f"/static/{logo_path.name}?v={logo_path.stat().st_mtime_ns}"
            if logo_path
            else None
        ),
    }


@app.get("/api/health")
def health() -> dict:
    try:
        with closing(sqlite3.connect(f"{Path(DATABASE_PATH).resolve().as_uri()}?mode=ro", uri=True)) as db:
            db.execute("SELECT 1 FROM tasks LIMIT 1").fetchone()
    except sqlite3.Error as exc:
        raise HTTPException(status_code=503, detail="Database unavailable") from exc
    return {"status": "ok", "database": "ok"}


@app.get("/api/brand")
def brand() -> dict:
    return _logo_payload()


@app.post('/api/staff/login')
def staff_login(payload: StaffLogin, request: Request, response: Response) -> dict:
    check_login_limit('shared-staff')
    if len(payload.staff_id) > 128 or len(payload.password) > 1024:
        raise HTTPException(status_code=401, detail='Invalid staff ID or password')
    with db_session(DATABASE_PATH) as db:
        db.execute('BEGIN IMMEDIATE')
        values = dict(db.execute("SELECT key,value FROM app_settings WHERE key IN ('staff_id','staff_password_hash')").fetchall())
        valid = hmac.compare_digest(payload.staff_id.encode(), values.get('staff_id', '').encode()) and verify_pin(payload.password, values.get('staff_password_hash', ''))
        token = secrets.token_urlsafe(32) if valid else None
        if valid:
            db.execute('DELETE FROM staff_sessions WHERE expires_at<=?', (int(time.time()),))
            db.execute('INSERT INTO staff_sessions(token_hash,expires_at,created_at) VALUES(?,?,?)',
                       (hashlib.sha256(token.encode()).hexdigest(), int(time.time())+STAFF_SESSION_SECONDS, utc_now()))
            _audit(db, "staff.login", "session", details={"result": "success"})
    record_login_attempt('shared-staff', valid)
    if not valid:
        with db_session(DATABASE_PATH) as db:
            write_audit(db, "unknown", "staff.login.failed", "session")
        raise HTTPException(status_code=401, detail='Invalid staff ID or password')
    response.delete_cookie(SUPERVISOR_COOKIE_NAME, path='/', samesite='strict', secure=COOKIE_SECURE)
    response.set_cookie(STAFF_COOKIE_NAME, token, max_age=STAFF_SESSION_SECONDS, httponly=True, samesite='strict', secure=COOKIE_SECURE, path='/')
    return {'authenticated': True}


@app.get('/api/staff/session')
def staff_session(_staff: None = Depends(require_staff)) -> dict:
    return {'authenticated': True}


@app.post('/api/staff/logout')
def staff_logout(request: Request, response: Response, _staff: None = Depends(require_staff)) -> dict:
    token = request.cookies.get(STAFF_COOKIE_NAME)
    with db_session(DATABASE_PATH) as db:
        _audit(db, "staff.logout", "session")
        db.execute('DELETE FROM staff_sessions WHERE token_hash=?', (hashlib.sha256(token.encode()).hexdigest(),))
    response.delete_cookie(STAFF_COOKIE_NAME, path='/', samesite='strict', secure=COOKIE_SECURE)
    response.delete_cookie(SUPERVISOR_COOKIE_NAME, path='/', samesite='strict', secure=COOKIE_SECURE)
    return {'authenticated': False}


@app.get('/api/supervisor/staff-credentials')
def get_staff_credentials(_auth: None = Depends(require_supervisor)) -> dict:
    with db_session(DATABASE_PATH) as db:
        row = db.execute("SELECT value FROM app_settings WHERE key='staff_id'").fetchone()
    return {'staff_id': row[0]}


@app.put('/api/supervisor/staff-credentials')
def update_staff_credentials(payload: StaffCredentials, response: Response, _auth: None = Depends(require_supervisor)) -> dict:
    staff_id = payload.staff_id.strip()
    if not 3 <= len(staff_id) <= 64 or not staff_id.isprintable() or staff_id != payload.staff_id:
        raise HTTPException(status_code=422, detail='Staff ID must be 3–64 printable characters without surrounding spaces')
    if not 8 <= len(payload.password) <= 128 or not payload.password.isprintable() or payload.password != payload.password.strip():
        raise HTTPException(status_code=422, detail='Staff password must be 8–128 printable characters without surrounding spaces')
    new_hash = hash_pin(payload.password)
    with db_session(DATABASE_PATH) as db:
        previous_id = db.execute("SELECT value FROM app_settings WHERE key='staff_id'").fetchone()[0]
        _audit(db, "staff.credentials.changed", "staff", details={"previous_staff_id": previous_id, "new_staff_id": staff_id})
        db.execute("UPDATE app_settings SET value=? WHERE key='staff_id'", (staff_id,))
        db.execute("INSERT INTO app_settings(key,value) VALUES('staff_password_hash',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (new_hash,))
        db.execute('DELETE FROM staff_sessions')
    response.delete_cookie(STAFF_COOKIE_NAME, path='/', samesite='strict', secure=COOKIE_SECURE)
    response.delete_cookie(SUPERVISOR_COOKIE_NAME, path='/', samesite='strict', secure=COOKIE_SECURE)
    return {'message': 'Staff credentials updated. Please sign in again.'}


@app.get("/api/supervisor/session")
def supervisor_session(request: Request, _staff: None = Depends(require_staff)) -> dict:
    return {
        "unlocked": session_is_valid(
            request.cookies.get(SUPERVISOR_COOKIE_NAME),
            request.cookies.get(STAFF_COOKIE_NAME),
            str(DATABASE_PATH),
        ),
        "session_hours": SUPERVISOR_SESSION_HOURS,
    }


@app.post("/api/supervisor/unlock")
def supervisor_unlock(payload: SupervisorUnlock, response: Response, request: Request, _staff: None = Depends(require_staff)) -> dict:
    key = 'supervisor-pin'
    check_login_limit(key)
    token = ""
    with db_session(DATABASE_PATH) as db:
        stored = db.execute("SELECT value FROM app_settings WHERE key = 'supervisor_pin'").fetchone()
        valid = verify_pin(payload.pin, stored[0]) if stored else hmac.compare_digest(payload.pin.encode(), SUPERVISOR_PIN.encode())
        if valid:
            token = create_session_token()
            staff_token_hash = hashlib.sha256(request.cookies[STAFF_COOKIE_NAME].encode()).hexdigest()
            db.execute("DELETE FROM supervisor_sessions WHERE expires_at <= ?", (int(time.time()),))
            db.execute(
                "INSERT INTO supervisor_sessions(token_hash,staff_token_hash,expires_at,created_at) VALUES(?,?,?,?)",
                (
                    hashlib.sha256(token.encode()).hexdigest(),
                    staff_token_hash,
                    int(time.time()) + SUPERVISOR_SESSION_HOURS * 3600,
                    utc_now(),
                ),
            )
            _audit(db, "supervisor.unlocked", "session")
    record_login_attempt(key, valid)
    if not valid:
        with db_session(DATABASE_PATH) as db:
            _audit(db, "supervisor.unlock.failed", "session")
        raise HTTPException(status_code=401, detail="Incorrect Supervisor PIN")
    response.set_cookie(
        key=SUPERVISOR_COOKIE_NAME,
        value=token,
        max_age=SUPERVISOR_SESSION_HOURS * 3600,
        httponly=True,
        samesite="strict",
        secure=COOKIE_SECURE,
        path="/",
    )
    return {"unlocked": True}


@app.post("/api/supervisor/change-pin")
def change_supervisor_pin(payload: SupervisorPinChange, response: Response, _auth: None = Depends(require_supervisor)) -> dict:
    if not 4 <= len(payload.new_pin) <= 64 or not payload.new_pin.isprintable() or payload.new_pin != payload.new_pin.strip():
        raise HTTPException(status_code=422, detail="New PIN must be 4–64 printable characters without surrounding spaces")
    with db_session(DATABASE_PATH) as db:
        row = db.execute("SELECT value FROM app_settings WHERE key = 'supervisor_pin'").fetchone()
        valid = verify_pin(payload.current_pin, row[0]) if row else hmac.compare_digest(payload.current_pin.encode(), SUPERVISOR_PIN.encode())
        if not valid:
            raise HTTPException(status_code=400, detail="Current PIN is incorrect")
        if hmac.compare_digest(payload.current_pin.encode(), payload.new_pin.encode()):
            raise HTTPException(status_code=422, detail="New PIN must be different from the current PIN")
        db.execute("INSERT INTO app_settings(key, value) VALUES ('supervisor_pin', ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (hash_pin(payload.new_pin),))
        db.execute("DELETE FROM supervisor_sessions")
        _audit(db, "supervisor.pin.changed", "supervisor")
    response.delete_cookie(SUPERVISOR_COOKIE_NAME, path="/", samesite="strict", secure=COOKIE_SECURE)
    return {"message": "Supervisor PIN changed"}


@app.post("/api/supervisor/lock")
def supervisor_lock(request: Request, response: Response, _staff: None = Depends(require_staff)) -> dict:
    token = request.cookies.get(SUPERVISOR_COOKIE_NAME)
    if token:
        with db_session(DATABASE_PATH) as db:
            db.execute(
                "DELETE FROM supervisor_sessions WHERE token_hash=?",
                (hashlib.sha256(token.encode()).hexdigest(),),
            )
            _audit(db, "supervisor.locked", "session")
    response.delete_cookie(SUPERVISOR_COOKIE_NAME, path="/", samesite="strict", secure=COOKIE_SECURE)
    return {"unlocked": False}


@app.get("/api/meta")
def meta(_staff: None = Depends(require_staff)) -> dict:
    with db_session(DATABASE_PATH) as db:
        engineers = [row[0] for row in db.execute("SELECT DISTINCT engineer FROM tasks WHERE engineer <> '' ORDER BY engineer COLLATE NOCASE")]
        dates = [row[0] for row in db.execute("SELECT DISTINCT appointment_date FROM tasks WHERE appointment_date IS NOT NULL ORDER BY appointment_date")]
        recent_import = db.execute("SELECT * FROM import_history ORDER BY id DESC LIMIT 1").fetchone()
    return {
        "statuses": STATUSES,
        "checklist_items": [{"key": key, "label": label} for key, label in CHECKLIST_ITEMS],
        "engineers": engineers,
        "dates": dates,
        "today": date.today().isoformat(),
        "recent_import": dict(recent_import) if recent_import else None,
    }


def _filter_sql(engineer: str | None, appointment_date: str | None, status: str | None, search: str | None, source: str | None = None):
    clauses: list[str] = []
    parameters: list[str] = []
    if engineer:
        clauses.append("engineer = ? COLLATE NOCASE")
        parameters.append(engineer)
    if appointment_date:
        clauses.append("appointment_date = ?")
        parameters.append(appointment_date)
    if status:
        clauses.append("status = ?")
        parameters.append(status)
    if source:
        clauses.append("source = ?")
        parameters.append(source)
    if search:
        clauses.append("(client_name LIKE ? ESCAPE '\\' OR hostname LIKE ? ESCAPE '\\' OR serial_number LIKE ? ESCAPE '\\' OR location LIKE ? ESCAPE '\\')")
        escaped = search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        term = f"%{escaped}%"
        parameters.extend([term, term, term, term])
    return (" WHERE " + " AND ".join(clauses)) if clauses else "", parameters


@app.get("/api/tasks")
def list_tasks(
    engineer: str | None = None,
    appointment_date: str | None = None,
    status: str | None = None,
    search: str | None = None,
    source: str | None = None,
    _staff: None = Depends(require_staff),
) -> dict:
    if source and source not in ('manual', 'excel', 'unknown'):
        raise HTTPException(status_code=422, detail="Invalid task source")
    where, parameters = _filter_sql(engineer, appointment_date, status, search, source)
    with db_session(DATABASE_PATH) as db:
        rows = db.execute(
            f"SELECT * FROM tasks{where} ORDER BY appointment_date, client_name COLLATE NOCASE", parameters
        ).fetchall()
        tasks = [task_to_dict(db, row) for row in rows]
    return {"tasks": tasks, "count": len(tasks)}


ATTACHMENT_EXTENSIONS = {'.pdf', '.jpg', '.jpeg', '.png', '.doc', '.docx', '.xls', '.xlsx'}
ATTACHMENT_MAX_FILE = 10 * 1024 * 1024
ATTACHMENT_MAX_TOTAL = 25 * 1024 * 1024


@app.get('/api/tasks/{task_id}/attachments')
def list_task_attachments(task_id: int, _staff: None = Depends(require_staff)) -> dict:
    with db_session(DATABASE_PATH) as db:
        if not db.execute('SELECT 1 FROM tasks WHERE id=?', (task_id,)).fetchone():
            raise HTTPException(status_code=404, detail='Task not found')
        rows = db.execute('SELECT id, filename, size_bytes, uploaded_at FROM task_attachments WHERE task_id=? ORDER BY id DESC', (task_id,)).fetchall()
    return {'attachments': [dict(row) for row in rows]}


@app.post('/api/tasks/{task_id}/attachments', status_code=201)
def upload_task_attachments(task_id: int, files: list[UploadFile] = File(...), _staff: None = Depends(require_staff)) -> dict:
    if not 1 <= len(files) <= 10:
        raise HTTPException(status_code=400, detail='Choose between 1 and 10 files per upload.')
    prepared = []
    total = 0
    for upload in files:
        filename = (upload.filename or '').replace('\\', '/').split('/')[-1].strip()
        if not filename or len(filename) > 180 or any(ord(char) < 32 or ord(char) == 127 for char in filename):
            raise HTTPException(status_code=400, detail='Invalid file name.')
        if Path(filename).suffix.lower() not in ATTACHMENT_EXTENSIONS:
            raise HTTPException(status_code=400, detail='Allowed files: PDF, JPG, PNG, DOC, DOCX, XLS, XLSX.')
        content = upload.file.read(ATTACHMENT_MAX_FILE + 1)
        if len(content) > ATTACHMENT_MAX_FILE:
            raise HTTPException(status_code=413, detail='Each file must be 10 MB or smaller.')
        if not content:
            raise HTTPException(status_code=400, detail='Empty files cannot be uploaded.')
        total += len(content)
        if total > ATTACHMENT_MAX_TOTAL:
            raise HTTPException(status_code=413, detail='Files must total 25 MB or less per upload.')
        prepared.append((filename, content))
    with db_session(DATABASE_PATH) as db:
        if not db.execute('SELECT 1 FROM tasks WHERE id=?', (task_id,)).fetchone():
            raise HTTPException(status_code=404, detail='Task not found')
        now = utc_now()
        db.executemany('INSERT INTO task_attachments(task_id,filename,size_bytes,uploaded_at,content) VALUES(?,?,?,?,?)',
                       [(task_id, name, len(content), now, content) for name, content in prepared])
        _audit(db, 'task.attachments.uploaded', 'task', task_id, {'count': len(prepared)})
    return {'message': 'Files uploaded.', 'count': len(prepared)}


@app.get('/api/tasks/{task_id}/attachments/{attachment_id}')
def download_task_attachment(task_id: int, attachment_id: int, _staff: None = Depends(require_staff)) -> Response:
    with db_session(DATABASE_PATH) as db:
        row = db.execute('SELECT filename,content FROM task_attachments WHERE id=? AND task_id=?', (attachment_id, task_id)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail='File not found')
    return Response(content=row['content'], media_type='application/octet-stream', headers={
        'Content-Disposition': "attachment; filename*=UTF-8''" + quote(row['filename'], safe=''),
        'X-Content-Type-Options': 'nosniff', 'Cache-Control': 'no-store',
    })


@app.delete('/api/tasks/{task_id}/attachments/{attachment_id}')
def delete_task_attachment(task_id: int, attachment_id: int, _staff: None = Depends(require_staff)) -> dict:
    with db_session(DATABASE_PATH) as db:
        if not db.execute('SELECT 1 FROM task_attachments WHERE id=? AND task_id=?', (attachment_id, task_id)).fetchone():
            raise HTTPException(status_code=404, detail='File not found')
    try:
        backup_database(DATABASE_PATH)
    except (OSError, sqlite3.Error) as exc:
        raise HTTPException(status_code=500, detail='Could not create a backup; the file was not deleted.') from exc
    with db_session(DATABASE_PATH) as db:
        deleted = db.execute('DELETE FROM task_attachments WHERE id=? AND task_id=?', (attachment_id, task_id)).rowcount
        if not deleted:
            raise HTTPException(status_code=404, detail='File not found')
        _audit(db, 'task.attachment.deleted', 'task', task_id, {'attachment_id': attachment_id})
    return {'message': 'File deleted. A database backup was created.'}


@app.get("/api/summary")
def summary(engineer: str | None = None, appointment_date: str | None = None, _auth: None = Depends(require_supervisor)) -> dict:
    where, parameters = _filter_sql(engineer, appointment_date, None, None)
    with db_session(DATABASE_PATH) as db:
        rows = db.execute(
            f"SELECT status, COUNT(*) AS count FROM tasks{where} GROUP BY status", parameters
        ).fetchall()
        total = db.execute(f"SELECT COUNT(*) FROM tasks{where}", parameters).fetchone()[0]
        manual_where, manual_parameters = _filter_sql(engineer, appointment_date, None, None, 'manual')
        manual_count = db.execute(f"SELECT COUNT(*) FROM tasks{manual_where}", manual_parameters).fetchone()[0]
    counts = {status: 0 for status in STATUSES}
    counts.update({row["status"]: row["count"] for row in rows})
    return {"total": total, "counts": counts, "manual_count": manual_count}


@app.patch("/api/tasks/{task_id}")
def update_task(task_id: int, payload: TaskUpdate, _staff: None = Depends(require_staff)) -> dict:
    changes = payload.model_dump(exclude_unset=True)
    with db_session(DATABASE_PATH) as db:
        existing = db.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Task not found")

        checklist = changes.pop("checklist", None)
        values: dict[str, object] = {}
        changed_fields: list[str] = []
        audit_details: dict = {}
        if "status" in changes:
            values["status"] = changes["status"]
            values["status_web_modified"] = 1
            if changes["status"] != existing["status"]:
                changed_fields.append("status")
                audit_details["status"] = changes["status"]
        if "remark" in changes:
            values["remark"] = changes["remark"]
            values["remark_web_modified"] = 1
            if changes["remark"] != existing["remark"]:
                changed_fields.append("remark")
        if "appointment_date" in changes:
            try:
                values["appointment_date"] = normalize_date(changes["appointment_date"])
            except ValueError as exc:
                raise HTTPException(status_code=422, detail=str(exc)) from exc
            values["date_web_modified"] = 1
            if values["appointment_date"] != existing["appointment_date"]:
                changed_fields.append("appointment_date")
                audit_details["appointment_date"] = values["appointment_date"]
        if values:
            values["updated_at"] = utc_now()
            assignments = ", ".join(f"{key} = ?" for key in values)
            db.execute(f"UPDATE tasks SET {assignments} WHERE id = ?", (*values.values(), task_id))

        checklist_changes: list[dict] = []
        if checklist is not None:
            ensure_checklist(db, task_id)
            allowed = {key for key, _ in CHECKLIST_ITEMS}
            for key, checked in checklist.items():
                if key not in allowed:
                    raise HTTPException(status_code=422, detail=f"Unknown checklist item: {key}")
                previous = db.execute(
                    "SELECT checked FROM task_checklist WHERE task_id=? AND item_key=?",
                    (task_id, key),
                ).fetchone()
                if previous is None or bool(previous["checked"]) != checked:
                    checklist_changes.append({"item": key, "checked": checked})
                db.execute(
                    "UPDATE task_checklist SET checked = ?, updated_at = ? WHERE task_id = ? AND item_key = ?",
                    (int(checked), utc_now(), task_id, key),
                )
        if checklist_changes:
            changed_fields.append("checklist")
            audit_details["checklist"] = checklist_changes
        if changed_fields:
            _audit(db, "task.updated", "task", task_id, {
                "fields": changed_fields,
                **audit_details,
            })
        updated = db.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        result = task_to_dict(db, updated)
    return {"task": result}


@app.post("/api/tasks", status_code=201)
def create_task(payload: TaskCreate, _auth: None = Depends(require_supervisor)) -> dict:
    try:
        appointment_date = normalize_date(payload.appointment_date)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    now = utc_now()
    data = payload.model_dump()
    try:
        with db_session(DATABASE_PATH) as db:
            cursor = db.execute(
                """
                INSERT INTO tasks(
                    engineer, hostname, client_name, contact_number, location, last_logged_on,
                    os_name, serial_number, hw_model, appointment_date, remark, status,
                    status_web_modified, remark_web_modified, date_web_modified, source, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, 1, 1, 'manual', ?, ?)
                """,
                (
                    data["engineer"], data["hostname"], data["client_name"], data["contact_number"],
                    data["location"], data["last_logged_on"], data["os_name"], data["serial_number"],
                    data["hw_model"], appointment_date, data["remark"], data["status"], now, now,
                ),
            )
            ensure_checklist(db, cursor.lastrowid)
            row = db.execute("SELECT * FROM tasks WHERE id = ?", (cursor.lastrowid,)).fetchone()
            result = task_to_dict(db, row)
            _audit(db, "task.created", "task", cursor.lastrowid, {
                "source": "manual",
                "status": data["status"],
                "appointment_date": appointment_date,
            })
    except sqlite3.IntegrityError as exc:
        detail = "A task with this Serial-Number already exists for this engineer" if "serial" in str(exc).lower() else "A task with this Hostname already exists for this engineer"
        raise HTTPException(status_code=409, detail=detail) from exc
    return {"task": result}


@app.put("/api/admin/tasks/{task_id}")
def edit_task(task_id: int, payload: TaskCreate, _auth: None = Depends(require_supervisor)) -> dict:
    data = payload.model_dump()
    try:
        data["appointment_date"] = normalize_date(data["appointment_date"])
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    try:
        with db_session(DATABASE_PATH) as db:
            existing = db.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
            if not existing:
                raise HTTPException(status_code=404, detail="Task not found")
            # Only changed progress fields acquire web ownership.
            for field, flag in (("appointment_date", "date_web_modified"), ("remark", "remark_web_modified"), ("status", "status_web_modified")):
                if data[field] != existing[field]:
                    data[flag] = 1
            data["updated_at"] = utc_now()
            assignments = ", ".join(f"{key} = ?" for key in data)
            db.execute(f"UPDATE tasks SET {assignments} WHERE id = ?", (*data.values(), task_id))
            changed_fields = [
                field for field in (
                    "engineer", "hostname", "client_name", "contact_number", "location",
                    "last_logged_on", "os_name", "serial_number", "hw_model",
                    "appointment_date", "remark", "status",
                )
                if data[field] != existing[field]
            ]
            if changed_fields:
                details = {"fields": changed_fields}
                if "status" in changed_fields:
                    details["status"] = data["status"]
                if "appointment_date" in changed_fields:
                    details["appointment_date"] = data["appointment_date"]
                _audit(db, "task.edited", "task", task_id, details)
            result = task_to_dict(db, db.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone())
    except sqlite3.IntegrityError as exc:
        detail = "A task with this Serial-Number already exists for this engineer" if "serial" in str(exc).lower() else "A task with this Hostname already exists for this engineer"
        raise HTTPException(status_code=409, detail=detail) from exc
    return {"task": result}


@app.delete("/api/admin/tasks/{task_id}")
def delete_task(task_id: int, _auth: None = Depends(require_supervisor)) -> dict:
    with db_session(DATABASE_PATH) as db:
        task = db.execute("SELECT source FROM tasks WHERE id = ?", (task_id,)).fetchone()
        if not task:
            raise HTTPException(status_code=404, detail="Task not found")
    try:
        backup_database(DATABASE_PATH)
    except (OSError, sqlite3.Error) as exc:
        raise HTTPException(status_code=500, detail="Backup failed. No task was deleted; please retry.") from exc
    with db_session(DATABASE_PATH) as db:
        if db.execute("DELETE FROM tasks WHERE id = ?", (task_id,)).rowcount == 0:
            raise HTTPException(status_code=404, detail="Task not found")
        _audit(db, "task.deleted", "task", task_id, {"source": task["source"]})
    return {"message": "Task deleted", "id": task_id}


def _corrections(raw):
    edits = json.loads(raw)
    if not isinstance(edits, dict):
        raise ValueError("Invalid corrections")
    for rows in edits.values():
        if not isinstance(rows, dict):
            raise ValueError("Invalid sheet corrections")
        for fields in rows.values():
            if not isinstance(fields, dict) or any(
                key not in FIELD_MAP.values() or not isinstance(value, str) or len(value)>32767
                for key, value in fields.items()
            ):
                raise ValueError("Invalid row corrections")
    return edits


@app.post("/api/import")
def import_excel(
    file: UploadFile = File(...), _auth: None = Depends(require_supervisor),
    preview: bool = False, corrections: str = Form("{}"), expected: str = Form("")
) -> dict:
    if not file.filename or Path(file.filename).suffix.lower() != ".xlsx":
        raise HTTPException(status_code=400, detail="Please upload an .xlsx file")
    data = file.file.read(10 * 1024 * 1024 + 1)
    if len(data) > 10 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Excel file is too large. Maximum size is 10 MB.")
    try:
        with db_session(DATABASE_PATH) as db:
            result = import_workbook(db, BytesIO(data), file.filename, _corrections(corrections))
            fingerprint = hashlib.sha256(data + corrections.encode() + json.dumps(result).encode()).hexdigest()
            if preview:
                db.rollback()
                result.pop("batch_id")
                return {**result, "expected": fingerprint}
            if expected and expected != fingerprint:
                raise HTTPException(status_code=409, detail="Import results changed. Preview this file again.")
            _audit(db, "import.completed", "import_batch", result["batch_id"], {
                "filename": Path(file.filename).name,
                "inserted": result["inserted"],
                "updated": result["updated"],
                "skipped": result["skipped"],
            })
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except (BadZipFile, KeyError, OSError, EOFError) as exc:
        raise HTTPException(status_code=400, detail="Invalid or corrupted Excel workbook. Please upload a valid .xlsx file.") from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Could not read the Excel workbook. Please check that it is a valid .xlsx file.") from exc
    return {"message": "Import complete", **result}


@app.get("/api/export")
def export_excel(_auth: None = Depends(require_supervisor)):
    with db_session(DATABASE_PATH) as db:
        output = export_workbook(db)
    filename = f"Beyond2U_Deployment_{date.today().isoformat()}.xlsx"
    return StreamingResponse(
        output,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.get("/api/imports")
def list_import_batches(_auth: None = Depends(require_supervisor)) -> dict:
    with db_session(DATABASE_PATH) as db:
        rows = db.execute(
            """
            SELECT h.*, COUNT(t.id) AS linked_task_count
            FROM import_history h
            LEFT JOIN tasks t ON t.import_batch_id = h.id
            GROUP BY h.id
            ORDER BY h.id DESC
            """
        ).fetchall()
    return {"batches": [dict(row) for row in rows]}


@app.get("/api/supervisor/audit-log")
def list_audit_log(
    limit: int = 50,
    _auth: None = Depends(require_supervisor),
) -> dict:
    if not 1 <= limit <= 200:
        raise HTTPException(status_code=422, detail="Limit must be between 1 and 200")
    with db_session(DATABASE_PATH) as db:
        rows = db.execute(
            """
            SELECT id, occurred_at, actor, action, entity_type, entity_id, details_json
            FROM audit_log ORDER BY id DESC LIMIT ?
            """,
            (limit,),
        ).fetchall()
    return {
        "events": [
            {
                **{key: row[key] for key in ("id", "occurred_at", "actor", "action", "entity_type", "entity_id")},
                "details": json.loads(row["details_json"]),
            }
            for row in rows
        ]
    }


@app.get("/api/admin/backups")
def list_backups(_auth: None = Depends(require_supervisor)) -> dict:
    backups = list_database_backups(DATABASE_PATH)
    disk = shutil.disk_usage(DATABASE_PATH.parent)
    return {"backups": backups, "storage": {
        "total": disk.total, "free": disk.free,
        "database": DATABASE_PATH.stat().st_size,
        "backups": sum(item["size_bytes"] for item in backups),
    }}


@app.post("/api/admin/backups/cleanup")
def cleanup_backups(filenames: list[str], days: int, _auth: None = Depends(require_supervisor)):
    if days not in (7, 30, 90) or not filenames:
        raise HTTPException(400, "Choose a retention period and backups.")
    backups = list_database_backups(DATABASE_PATH)
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    valid = [item for item in backups if item["valid"]]
    eligible = {item["filename"] for item in valid[1:] if datetime.fromisoformat(item["created_at"]) < cutoff}
    if not set(filenames) <= eligible:
        raise HTTPException(409, "Backup list changed or protected. Refresh and review again.")
    for filename in set(filenames):
        try:
            resolve_backup_path(DATABASE_PATH, filename).unlink()
        except OSError as exc:
            raise HTTPException(500, "Cleanup interrupted. Refresh to check remaining backups.") from exc
        with db_session(DATABASE_PATH) as db:
            _audit(db, "backup.deleted", "backup", filename)
    return {"deleted": len(set(filenames))}


@app.delete("/api/supervisor/audit-log/{event_id}")
def delete_audit_event(event_id: int, _auth: None = Depends(require_supervisor)) -> dict:
    with db_session(DATABASE_PATH) as db:
        if not db.execute("SELECT 1 FROM audit_log WHERE id=?", (event_id,)).fetchone():
            raise HTTPException(status_code=404, detail="Audit event not found")
    try:
        backup_database(DATABASE_PATH)
    except (OSError, sqlite3.Error) as exc:
        raise HTTPException(status_code=500, detail="Could not create a safety backup; audit event was not deleted") from exc
    with db_session(DATABASE_PATH) as db:
        deleted = db.execute("DELETE FROM audit_log WHERE id=?", (event_id,)).rowcount
        if not deleted:
            raise HTTPException(status_code=404, detail="Audit event not found")
        _audit(db, "audit.deleted", "audit_log", event_id)
    return {"message": "Audit event deleted; a safety backup was created."}


@app.delete("/api/admin/backups/{filename}")
def delete_backup(filename: str, _auth: None = Depends(require_supervisor)) -> dict:
    try:
        backup_path = resolve_backup_path(DATABASE_PATH, filename)
        if not backup_path.is_file():
            raise HTTPException(status_code=404, detail="Backup not found")
        backup_path.unlink()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid backup filename") from exc
    except OSError as exc:
        raise HTTPException(status_code=500, detail="Could not delete the backup") from exc
    with db_session(DATABASE_PATH) as db:
        _audit(db, "backup.deleted", "backup", filename)
    return {"message": "Backup deleted."}


@app.post("/api/admin/backups/{filename}/restore")
def restore_backup(filename: str, _auth: None = Depends(require_supervisor)) -> dict:
    if Path(filename).name != filename:
        raise HTTPException(status_code=400, detail="Invalid backup filename")
    try:
        backup_path = resolve_backup_path(DATABASE_PATH, filename)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    with db_session(DATABASE_PATH) as db:
        actor_row = db.execute(
            "SELECT value FROM app_settings WHERE key='staff_id'"
        ).fetchone()
        actor = actor_row[0] if actor_row else "unknown"
    try:
        safety_backup = restore_database(DATABASE_PATH, backup_path)
        init_db(DATABASE_PATH)
        with db_session(DATABASE_PATH) as db:
            db.execute("DELETE FROM staff_sessions")
            db.execute("DELETE FROM auth_attempts")
            write_audit(
                db,
                actor,
                "backup.restored",
                "backup",
                filename,
                {"safety_backup": safety_backup.name},
            )
    except (OSError, sqlite3.Error, RuntimeError, ValueError) as exc:
        raise HTTPException(
            status_code=400,
            detail=f"Backup restore failed: {exc}",
        ) from exc
    return {
        "message": "Backup restored. Please sign in again.",
        "restored_backup": filename,
        "safety_backup": safety_backup.name,
    }


@app.delete("/api/imports/{batch_id}")
def delete_import_batch(
    batch_id: int, _auth: None = Depends(require_supervisor)
) -> dict:
    with db_session(DATABASE_PATH) as db:
        if not db.execute("SELECT 1 FROM import_history WHERE id = ?", (batch_id,)).fetchone():
            raise HTTPException(status_code=404, detail="Import batch not found")
    try:
        backup_database(DATABASE_PATH)
    except (OSError, sqlite3.Error) as exc:
        raise HTTPException(status_code=500, detail="Backup failed. No data was deleted; please retry.") from exc
    with db_session(DATABASE_PATH) as db:
        batch = db.execute(
            "SELECT * FROM import_history WHERE id = ?", (batch_id,)
        ).fetchone()
        if not batch:
            raise HTTPException(status_code=404, detail="Import batch not found")
        deleted_count = db.execute(
            "SELECT COUNT(*) FROM tasks WHERE import_batch_id = ?", (batch_id,)
        ).fetchone()[0]
        _audit(db, "import_batch.deleted", "import_batch", batch_id, {
            "filename": batch["filename"],
            "deleted_tasks": deleted_count,
        })
        db.execute("DELETE FROM tasks WHERE import_batch_id = ?", (batch_id,))
        db.execute("DELETE FROM import_history WHERE id = ?", (batch_id,))
    return {
        "message": "Import batch deleted",
        "batch_id": batch_id,
        "deleted_tasks": deleted_count,
    }


@app.delete("/api/admin/tasks")
def clear_all_tasks(_auth: None = Depends(require_supervisor)) -> dict:
    try:
        backup_database(DATABASE_PATH)
    except (OSError, sqlite3.Error) as exc:
        raise HTTPException(status_code=500, detail="Backup failed. No data was deleted; please retry.") from exc
    with db_session(DATABASE_PATH) as db:
        deleted_count = db.execute("SELECT COUNT(*) FROM tasks").fetchone()[0]
        _audit(db, "tasks.cleared", "tasks", details={"deleted_tasks": deleted_count})
        db.execute("DELETE FROM tasks")
        db.execute("DELETE FROM import_history")
    return {"message": "All tasks and import batches cleared", "deleted_tasks": deleted_count}


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(STATIC_DIR / "index.html")
