from __future__ import annotations

from datetime import date
from io import BytesIO
import sqlite3
from typing import BinaryIO

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.table import Table, TableStyleInfo

from .config import EXCEL_COLUMNS
from .database import ensure_checklist, utc_now
from .date_utils import normalize_date


FIELD_MAP = {
    "ENGINEER": "engineer",
    "Hostname": "hostname",
    "Name": "client_name",
    "Contact numb": "contact_number",
    "Location": "location",
    "Last-Logged-On": "last_logged_on",
    "OS-Name": "os_name",
    "Serial-Number": "serial_number",
    "Hw-Model": "hw_model",
    "DATE APP": "appointment_date",
    "REMARK": "remark",
    "STATUS": "status",
}

# Common labels used in the original deployment spreadsheet. Export always
# retains the canonical 12-column format.
HEADER_ALIASES = {
    "contact number": "Contact numb",
    "last-logged-on-user": "Last-Logged-On",
    "date appointment": "DATE APP",
}


def _text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def _find_existing(db: sqlite3.Connection, hostname: str, serial: str):
    row = None
    if hostname:
        row = db.execute(
            "SELECT * FROM tasks WHERE hostname = ? COLLATE NOCASE", (hostname,)
        ).fetchone()
    if row is None and serial:
        row = db.execute(
            "SELECT * FROM tasks WHERE trim(serial_number) = ? COLLATE NOCASE ORDER BY id LIMIT 1", (serial.strip(),)
        ).fetchone()
        if row and hostname and row["hostname"] and row["hostname"].casefold() != hostname.casefold():
            raise ValueError(f"Serial-Number '{serial}' already belongs to hostname '{row['hostname']}'")
    return row


def import_workbook(db: sqlite3.Connection, file_obj: BinaryIO, filename: str) -> dict:
    workbook = load_workbook(file_obj, data_only=True, read_only=True)
    # Workbooks may open on an inventory worksheet with thousands of unrelated
    # rows. Prefer the explicit appointment sheet when one is supplied.
    appointment_sheets = [sheet for sheet in workbook.worksheets if sheet.title.strip().casefold() == "appointment"]
    if len(appointment_sheets) > 1:
        raise ValueError("More than one APPOINTMENT worksheet was found. Please keep only one.")
    sheet = appointment_sheets[0] if appointment_sheets else workbook.active
    headers = [_text(cell.value) for cell in next(sheet.iter_rows(min_row=1, max_row=1))]
    while headers and not headers[-1]:
        headers.pop()
    canonical_by_name = {column.casefold(): column for column in EXCEL_COLUMNS}
    headers = [HEADER_ALIASES.get(header.casefold(), canonical_by_name.get(header.casefold(), header)) for header in headers]
    positions = {}
    for index, header in enumerate(headers):
        if header in EXCEL_COLUMNS:
            if header in positions:
                raise ValueError(f"Duplicate Excel column: {header}. Please keep only one of each required column.")
            positions[header] = index
    missing = [column for column in EXCEL_COLUMNS[:-1] if column not in positions]
    if missing:
        raise ValueError("Missing Excel columns: " + ", ".join(missing) + ". STATUS is optional. Please check the header row.")
    has_status = "STATUS" in positions

    batch_cursor = db.execute(
        """
        INSERT INTO import_history(
            filename, imported_at, record_count, inserted_count, updated_count, skipped_count
        ) VALUES (?, ?, 0, 0, 0, 0)
        """,
        (filename, utc_now()),
    )
    batch_id = batch_cursor.lastrowid
    inserted = updated = skipped = 0
    errors: list[str] = []
    current_year = date.today().year
    seen_serials: set[str] = set()
    for row_number, cells in enumerate(sheet.iter_rows(min_row=2, max_col=len(headers), values_only=True), start=2):
        if not any(cells[index] not in (None, "") for index in positions.values()):
            # Blank formatted rows are not failed client records.
            continue
        raw = {column: cells[positions[column]] if column in positions else None for column in EXCEL_COLUMNS}
        record = {FIELD_MAP[column]: _text(raw[column]) for column in EXCEL_COLUMNS}
        # A repeated placeholder is not a device identity and must never match
        # or conflict with another device's serial number.
        serial_unknown = record["serial_number"].casefold() == "unknown"
        if serial_unknown:
            record["serial_number"] = ""
        try:
            record["appointment_date"] = normalize_date(raw["DATE APP"], default_year=current_year)
        except ValueError as exc:
            errors.append(f"Row {row_number}: {exc}")
            skipped += 1
            continue
        if not record["hostname"] and not record["serial_number"]:
            errors.append(f"Row {row_number}: missing Hostname and Serial-Number")
            skipped += 1
            continue

        serial_key = record["serial_number"].strip().casefold()
        if serial_key and serial_key in seen_serials:
            raise ValueError(f"Row {row_number}: duplicate Serial-Number '{record['serial_number']}' in workbook")
        if serial_key:
            seen_serials.add(serial_key)

        existing = _find_existing(db, record["hostname"], record["serial_number"])
        if record["serial_number"]:
            owner = db.execute("SELECT id FROM tasks WHERE trim(serial_number) = ? COLLATE NOCASE", (record["serial_number"].strip(),)).fetchone()
            if owner and (not existing or owner["id"] != existing["id"]):
                raise ValueError(f"Row {row_number}: Serial-Number '{record['serial_number']}' belongs to another task")
        now = utc_now()
        if existing:
            # Imported inventory fields remain fresh; web-owned fields are protected independently.
            values = {
                key: record[key]
                for key in (
                    "engineer", "hostname", "client_name", "contact_number", "location",
                    "last_logged_on", "os_name", "serial_number", "hw_model",
                )
            }
            if serial_unknown and existing["serial_number"]:
                values["serial_number"] = existing["serial_number"]
            if not existing["date_web_modified"]:
                values["appointment_date"] = record["appointment_date"]
            if not existing["remark_web_modified"]:
                values["remark"] = record["remark"]
            if has_status and not existing["status_web_modified"]:
                values["status"] = record["status"] or "Pending"
            assignments = ", ".join(f"{key} = ?" for key in values)
            db.execute(
                f"UPDATE tasks SET {assignments}, updated_at = ? WHERE id = ?",
                (*values.values(), now, existing["id"]),
            )
            ensure_checklist(db, existing["id"])
            updated += 1
        else:
            cursor = db.execute(
                """
                INSERT INTO tasks(
                    engineer, hostname, client_name, contact_number, location, last_logged_on,
                    os_name, serial_number, hw_model, appointment_date, remark, status,
                    import_batch_id, source, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Pending', ?, 'excel', ?, ?)
                """,
                (
                    record["engineer"], record["hostname"], record["client_name"],
                    record["contact_number"], record["location"], record["last_logged_on"],
                    record["os_name"], record["serial_number"], record["hw_model"],
                    record["appointment_date"], record["remark"], batch_id, now, now,
                ),
            )
            ensure_checklist(db, cursor.lastrowid)
            inserted += 1

    db.execute(
        """
        UPDATE import_history
        SET record_count = ?, inserted_count = ?, updated_count = ?, skipped_count = ?
        WHERE id = ?
        """,
        (inserted + updated, inserted, updated, skipped, batch_id),
    )
    return {
        "batch_id": batch_id,
        "filename": filename,
        "inserted": inserted,
        "updated": updated,
        "skipped": skipped,
        "errors": errors[:20],
    }


def export_workbook(db: sqlite3.Connection) -> BytesIO:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Deployment List"
    sheet.append(EXCEL_COLUMNS)

    rows = db.execute("SELECT * FROM tasks ORDER BY appointment_date, engineer, client_name").fetchall()
    for item in rows:
        sheet.append([
            item["engineer"], item["hostname"], item["client_name"], item["contact_number"],
            item["location"], item["last_logged_on"], item["os_name"], item["serial_number"],
            item["hw_model"], item["appointment_date"], item["remark"], item["status"],
        ])

    header_fill = PatternFill("solid", fgColor="0F766E")
    for cell in sheet[1]:
        cell.font = Font(color="FFFFFF", bold=True)
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center", vertical="center")
    sheet.freeze_panes = "A2"
    widths = [18, 22, 26, 18, 42, 18, 24, 20, 34, 14, 35, 22]
    for index, width in enumerate(widths, start=1):
        sheet.column_dimensions[chr(64 + index)].width = width
    for row in sheet.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)
    if rows:
        table = Table(displayName="DeploymentTasks", ref=f"A1:L{len(rows) + 1}")
        table.tableStyleInfo = TableStyleInfo(name="TableStyleMedium4", showRowStripes=True, showFirstColumn=False, showLastColumn=False)
        sheet.add_table(table)
    sheet.auto_filter.ref = f"A1:L{max(1, len(rows) + 1)}"

    output = BytesIO()
    workbook.save(output)
    output.seek(0)
    return output
