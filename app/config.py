import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
# Hosts with ephemeral application files can mount persistent storage here.
# Keep the database and its sibling backups directory under the same root.
STORAGE_ROOT = Path(os.getenv("APP_STORAGE_DIR", str(BASE_DIR))).expanduser()
if not STORAGE_ROOT.is_absolute():
    raise ValueError("APP_STORAGE_DIR must be an absolute path")
DATA_DIR = STORAGE_ROOT / "data"
STATIC_DIR = BASE_DIR / "static"
DATABASE_PATH = DATA_DIR / "fieldflow.db"
BRAND_LOGO_STEM = "beyond2u-logo"

# Local defaults can be overridden before starting the server.
SUPERVISOR_PIN = os.getenv("SUPERVISOR_PIN", "1234")
SUPERVISOR_SESSION_HOURS = int(os.getenv("SUPERVISOR_SESSION_HOURS", "8"))
if SUPERVISOR_SESSION_HOURS < 1:
    raise ValueError("SUPERVISOR_SESSION_HOURS must be at least 1")
SUPERVISOR_COOKIE_NAME = "fieldflow_supervisor"
STAFF_ID = os.getenv("STAFF_ID", "Beyond2026")
STAFF_PASSWORD = os.getenv("STAFF_PASSWORD", "Beyond@123")
STAFF_COOKIE_NAME = "b2u_staff"
STAFF_SESSION_SECONDS = 8 * 3600
APP_ENV = os.getenv("APP_ENV", "development").strip().lower()
if APP_ENV not in {"development", "production"}:
    raise ValueError("APP_ENV must be 'development' or 'production'")

COOKIE_SECURE_VALUE = os.getenv("COOKIE_SECURE")
COOKIE_SECURE = (
    COOKIE_SECURE_VALUE.strip().lower() in {"1", "true", "yes", "on"}
    if COOKIE_SECURE_VALUE is not None
    else APP_ENV == "production"
)
if APP_ENV == "production" and not COOKIE_SECURE:
    raise ValueError("COOKIE_SECURE must be enabled in production")

EXCEL_COLUMNS = [
    "ENGINEER",
    "Hostname",
    "Name",
    "Contact numb",
    "Location",
    "Last-Logged-On",
    "OS-Name",
    "Serial-Number",
    "Hw-Model",
    "DATE APP",
    "REMARK",
    "STATUS",
]

STATUSES = [
    "Pending",
    "Appointment Set",
    "In Progress",
    "Completed",
    "Device Not Found",
    "Reschedule",
]

CHECKLIST_ITEMS = [
    ("client_contacted", "Client Contacted"),
    ("appointment_confirmed", "Appointment Confirmed"),
    ("device_verified", "Device Verified / Migrated"),
    ("completed", "Completed"),
]

