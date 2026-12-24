# Beyond2U — Field Deployment & Appointment Portal

This is the internal Beyond2u Sdn Bhd portal for field deployment appointments, engineer checklists, client rollouts, and Excel assignment management. Phase 1 remains limited to appointments and tasks; the backend stays modular so an Attendance module can be added later.

## What is included

- Engineer daily view filtered by engineer and appointment date
- Fast status and remark updates, phone/WhatsApp actions, and a saved four-step checklist
- Rescheduling that moves a task from the old date to the new date immediately
- PIN-protected Supervisor controls with an HttpOnly session cookie and manual lock
- Database-backed, revocable staff/Supervisor sessions with production Secure-cookie enforcement
- Supervisor dashboard with live status totals and engineer/date/status/search filters
- Smart `.xlsx` upsert using `Hostname`, then `Serial-Number` as fallback
- Protection for status, remark, and appointment date changes made in the web app
- Clean Excel export in the required 12-column layout
- Manual client creation and a lightweight local SQLite database
- Import-batch history with per-batch deletion and a confirmed full reset
- Supervisor audit log for sign-ins, task changes, imports, and administrative actions
- Verified SQLite backup listing and restore with a pre-restore safety snapshot

## Project structure

```text
app/
  auth.py            # Staff and revocable Supervisor session verification
  config.py          # Shared statuses, columns, paths, and environment settings
  database.py        # SQLite schema, migrations, and connection helpers
  date_utils.py      # Excel/text date normalization
  excel_service.py   # Smart import and formatted export
  main.py            # FastAPI routes
  schemas.py         # API validation models
static/
  index.html         # Responsive application shell
  app.js             # UI interactions and API calls
  styles.css         # Custom components and mobile styling
  beyond2u-logo.*    # Optional uploaded/custom Beyond2U logo
tests/
  test_core.py       # Date, authentication, sync, batch, and export tests
data/                # Contains fieldflow.db
```

## Run locally (Windows PowerShell)

1. Open PowerShell in this project folder.

2. Create a virtual environment if the `venv` folder does not already exist, then install its dependencies:

   ```powershell
   py -m venv venv
   .\venv\Scripts\python.exe -m pip install -r requirements.txt
   ```

3. Start the development server using the same environment:

   ```powershell
   .\venv\Scripts\python.exe -m uvicorn app.main:app --reload
   ```

4. Open [http://127.0.0.1:8000](http://127.0.0.1:8000). This HTTP command is for development on the same computer only. Do not send real client data or credentials over HTTP or an untrusted Wi-Fi network.

5. Sign in with the shared staff ID and password, select an engineer or **All engineers**, and choose an appointment date or **All dates**. To import a workbook, open **Supervisor** and enter the Supervisor PIN.

The stylesheet is served locally. Task data and Excel processing remain local.

## HTTPS deployment

For production, deploy behind a TLS-terminating reverse proxy such as Caddy, or configure Uvicorn with a trusted certificate and private key. Do not commit certificate/key files to the project. The browser must use the HTTPS URL; the application sets both authentication cookies as `Secure` when `COOKIE_SECURE=true`.

Before production startup:

- Change the shared staff credentials and Supervisor PIN using the app while still in development, or set strong non-default `STAFF_ID`, `STAFF_PASSWORD`, and `SUPERVISOR_PIN` values when initializing a new database.
- Production startup rejects the built-in default credentials and requires secure cookies.
- Store the certificate and private key outside the project folder and restrict access to the private key.

Example direct Uvicorn TLS setup in PowerShell (the certificate must be valid and trusted by the devices that will use the portal):

```powershell
$env:APP_ENV = "production"
$env:COOKIE_SECURE = "true"
$env:TLS_CERT_FILE = "C:\certs\fullchain.pem"
$env:TLS_KEY_FILE = "C:\certs\private-key.pem"
.\venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8443 --ssl-certfile $env:TLS_CERT_FILE --ssl-keyfile $env:TLS_KEY_FILE
```

Open `https://YOUR-DOMAIN:8443`. For a LAN-only setup, use a certificate trusted by each phone/computer; a self-signed certificate will show browser warnings and should not be bypassed for real client data. If using a reverse proxy, configure HTTPS and HTTP-to-HTTPS redirection at the proxy, keep Uvicorn bound to localhost, and set `APP_ENV=production` and `COOKIE_SECURE=true`. Do not trust arbitrary forwarded-protocol headers from untrusted network clients.

## Staff access

The initial shared credentials are **Staff ID:** `Beyond2026` and **Password:** `Beyond@123`. These are local setup defaults; change them before using real client data. The first time the database is initialized, you can instead set `$env:STAFF_ID` and `$env:STAFF_PASSWORD` before starting the server. These environment values are only used for initial setup; later changes are stored in SQLite.

Staff can view all engineers or filter to one engineer, including on **All dates**, so colleagues can assist one another. A signed-in Supervisor can unlock the Supervisor tab using the PIN and open **Settings → Shared staff access** to view the current staff ID and change the ID and password. The password must be 8–128 printable characters, and it is stored as a salted PBKDF2 hash rather than readable text. The ID is stored in SQLite so the Supervisor can view it. Updating either credential invalidates all server sessions; staff must then use the new credentials. A device that is offline may still show data already loaded in its browser until it reconnects or its browser session is cleared.

Shared credentials do not identify individual staff or restrict staff to their own tasks. For network use, protect access with HTTPS and a trusted network or VPN; plain HTTP does not encrypt credentials or client data. Cached jobs are available during an active browser session, but reconnecting to the server is required to verify sign-in after a page reload.

## Supervisor PIN and session

The default Supervisor PIN is `1234`. Change it before real use by setting it in the same PowerShell window before first database setup, or change it in **Supervisor → Settings** while using a development instance:

```powershell
$env:SUPERVISOR_PIN = "choose-a-new-pin"
.\venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

The staff and Supervisor sessions use random opaque tokens; only token hashes are stored in SQLite. Cookies are HttpOnly and SameSite strict. In development over HTTP, the Secure cookie flag is off; in production it is on and cannot be disabled. Supervisor sessions expire after eight hours by default and are revoked when locked, when credentials/PIN are changed, or after a database restore. The PIN is never stored in the browser. Change the duration with `SUPERVISOR_SESSION_HOURS`, for example:

```powershell
$env:SUPERVISOR_SESSION_HOURS = "2"
```

Excel import, export, manual client creation, batch deletion, restore, and the full reset API require an unlocked Supervisor session. Engineer task updates remain available to signed-in staff.

To change the PIN, unlock Supervisor and use **Change Supervisor PIN**. Enter the current PIN and a different new PIN of 4–64 printable characters. The new PIN is stored in SQLite as a salted PBKDF2 hash and persists across restarts; once set, it takes precedence over the initial environment PIN. Changing the PIN revokes all unlocked Supervisor sessions; unlock Supervisor again to continue.

## Beyond2U logo

Place the company logo at `static/beyond2u-logo.png` or `static/beyond2u-logo.jpg` in the project root (this project serves `static/`, not `app/static/`). Refresh the browser to display it. The portal shows a wordmark when no image is present.

## Excel rules

Uploads must be readable `.xlsx` files no larger than 10 MB. A device can have separate tasks for different engineers. For the same engineer, non-empty hostname and serial numbers must be unique (case-insensitive; serial numbers ignore surrounding spaces). Conflicting or ambiguous rows are skipped and listed for review; other safe rows are imported.

The export always uses these 12 columns in this exact order:

```text
ENGINEER, Hostname, Name, Contact numb, Location, Last-Logged-On,
OS-Name, Serial-Number, Hw-Model, DATE APP, REMARK, STATUS
```

- Imports read recognised headers in any order across visible task sheets. Known inventory, migration, updates and issue sheets are ignored. Common aliases such as `Contact number`, `Location emailed from user`, and `DATE APPOINTMENT` are supported.
- If a task sheet has multiple recognised Location columns, distinct values are combined and an import warning asks the supervisor to review the resulting addresses. Other duplicate recognised headers still require correction to avoid mixing identities.
- Rows need a `Hostname`, a real `Serial-Number`, or both `Name` and `Contact number`. Missing optional columns are left blank for new tasks and do not erase existing fields. Unrecognised headers cannot be mapped automatically.
- Existing records match by engineer and `Hostname` (case-insensitive), falling back to engineer and `Serial-Number`. The same device with a different engineer creates a separate task. If the engineer is missing and several existing tasks match, the row is skipped for review rather than guessing. Rows without device IDs use name, phone and engineer against records that also have no device identifier.
- New rows always start with `Pending`, even if the source sheet has another status.
- Imported client and device fields are refreshed on later imports.
- `STATUS`, `REMARK`, and `DATE APP` are refreshed only until that field is edited in the Beyond2U portal. Later imports preserve web-edited values.
- Yearless values such as `3-Dec` use the current calendar year. Excel date cells and common ISO/numeric formats are accepted.
- If a date cannot be understood, the row is imported with no date (or keeps its previous date) and a warning is shown. Review and set the date manually before filtering by day.
- The first startup after this change backs up an older database before updating its device-uniqueness indexes. If the backup fails, migration is stopped without deleting tasks.
- Exported dates use ISO `YYYY-MM-DD` to avoid ambiguous day/month ordering.

## Test adding clients by Excel re-import

1. Unlock **Supervisor** and import `Dummy_Deployment_List_100.xlsx`.
2. In the Engineer view, change one existing task's status, remark, checklist, or appointment date.
3. Open a copy of the workbook in Excel and add a client row using the same 12 columns. Give it a unique `Hostname` or `Serial-Number`.
4. Save the copy as `.xlsx`, return to **Supervisor**, and import it.
5. The new client appears as `Pending`. The existing task keeps the status, remark, checklist, and rescheduled date changed in the portal.

Every successful upload creates an import batch. Existing matched tasks remain linked to the batch that first inserted them; only genuinely new rows are linked to the new re-import batch.

The import summary and batch list show the batch ID, filename, timestamp, and added, updated, and skipped counts. Checklist items and web-edited status, remark, and date are kept in SQLite across re-imports. Manual entries are tagged `manual` with their creation timestamp; imported entries are tagged `excel` and linked to their originating batch. The Supervisor source filter and manual count help track these entries. Earlier unlinked records whose origin cannot be verified are labelled as source unknown rather than being guessed.

## Delete an Excel import batch

After unlocking Supervisor, use **Imported Excel batches**:

- **Delete** removes tasks first inserted by that batch and removes its history entry. Manual tasks and tasks originating from other batches remain.
- A re-import that only updated existing rows may show zero current linked tasks. Deleting that batch removes its history without deleting existing tasks.
- **Clear all tasks** requires two confirmations and removes all imported tasks, manual tasks, checklists, and import history.
- A Supervisor can edit a task's details or delete an individual task from its card. Individual deletion requires confirmation and creates a backup first. A later Excel import containing a deleted task can add it again.

## Audit log and restore backups

Supervisor → **Settings** shows the 100 most recent audit events and database backups.

- The audit log records successful/failed sign-ins, Supervisor unlock/lock and PIN changes, task create/edit/update/delete actions, imports, batch deletion, full reset, and restore.
- Task audit entries include changed field names, status/date changes, and checklist changes. Remark contents and client phone/location details are not recorded.
- The portal uses a shared staff login, so audit entries identify the shared Staff ID, not the individual person who used it.
- Before destructive actions or a restore, a timestamped backup is created. Only verified backups are offered for restore.
- Restoring first creates a safety backup of the current database, validates and migrates the chosen snapshot, then restores it and signs all staff out. Sign in again after restoration.
- Keep the `backups/` directory protected: backups contain client data and credential hashes. Periodically test restore using a safe copy of the database.

## Run tests

```powershell
.\venv\Scripts\python.exe -m pytest -q
```

## Local data

### Task files

Open a task's details to upload and download multiple reports. Signed-in staff
and unlocked Supervisors can view task attachments. Supported extensions are
PDF, JPG, JPEG, PNG, DOC, DOCX, XLS and XLSX. Each file is limited to 10 MB;
each upload accepts up to 10 files and 25 MB in total. Files are downloaded as
attachments, not served publicly. The portal checks extensions and size but does
not scan for malware; only open files from trusted staff.
Staff can clear an unuploaded selection or delete an uploaded file after a
confirmation. Any signed-in staff member can delete any task file because the
portal uses a shared staff account; a database backup is made before deletion.

Files are stored inside SQLite and included in database backups and restores.
Deleting a task or its import batch also removes its files from the live database;
the existing safety backup retains them. This increases database/backup sizes.
Shared staff accounts do not identify the individual uploader. These changes
apply to the local FastAPI portal, not the unfinished Netlify prototype.

Before a batch deletion, individual task deletion, full reset, or restore, a timestamped SQLite backup is created in the project’s `backups/` directory. If backup creation fails, the destructive action is stopped. Backups contain client data and credential hashes, so keep them protected.

The SQLite database is `data/fieldflow.db`. The app automatically migrates the earlier Phase 1 schema and links the existing 100-row import when its stored count matches the unlinked tasks. The original Excel workbook is never modified; exports download as a new file.

Interactive API documentation is available at [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs) while the server is running.
