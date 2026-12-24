from __future__ import annotations

from datetime import date
from io import BytesIO
import re
import sqlite3
from typing import BinaryIO

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.table import Table, TableStyleInfo

from .config import EXCEL_COLUMNS, STATUSES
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
    "contact no": "Contact numb",
    "contact number (mobile)": "Contact numb",
    "phone number": "Contact numb",
    "phone": "Contact numb",
    "client name": "Name",
    "user name": "Name",
    "serial number": "Serial-Number",
    "engineer name": "ENGINEER",
    "location emailed from user": "Location",
    "last-logged-on-user": "Last-Logged-On",
    "date appointment": "DATE APP",
    "appointment date": "DATE APP",
    "remarks": "REMARK",
}


def _text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def _find_existing(db: sqlite3.Connection, hostname: str, serial: str, engineer: str):
    # A device may have independent tasks for different engineers. Without an
    # engineer, match only if the existing device identifies a single task.
    def find(column: str, value: str):
        if not value:
            return None
        query = f"SELECT * FROM tasks WHERE {column} = ? COLLATE NOCASE"
        params = [value]
        if engineer:
            query += " AND engineer = ? COLLATE NOCASE"
            params.append(engineer)
        rows = db.execute(query, params).fetchall()
        if len(rows) > 1:
            raise ValueError("multiple tasks match this device; provide an engineer to identify the correct task")
        return rows[0] if rows else None

    host_match = find('hostname', hostname)
    serial_match = find('trim(serial_number)', serial.strip())
    if host_match and serial_match and host_match['id'] != serial_match['id']:
        raise ValueError("Hostname and Serial-Number match different tasks for this engineer")
    if serial_match and hostname and serial_match['hostname'] and serial_match['hostname'].casefold() != hostname.casefold():
        raise ValueError("Serial-Number already belongs to another Hostname for this engineer")
    return host_match or serial_match


def _person_key(name: str, phone: str) -> tuple[str, str] | None:
    name_key = " ".join(name.split()).casefold()
    digits = re.sub(r"\D", "", phone)
    if digits.startswith("60"):
        digits = "0" + digits[2:]
    return (name_key, digits) if name_key and digits else None


def _find_without_device(db: sqlite3.Connection, name: str, phone: str, engineer: str):
    key = _person_key(name, phone)
    if not key:
        return None
    query = "SELECT * FROM tasks WHERE trim(coalesce(hostname,''))='' AND trim(coalesce(serial_number,''))=''"
    params = []
    if engineer:
        query += " AND engineer = ? COLLATE NOCASE"
        params.append(engineer)
    candidates = db.execute(query, params).fetchall()
    matches = [row for row in candidates if _person_key(row['client_name'], row['contact_number']) == key]
    if len(matches) > 1:
        raise ValueError("ambiguous name and phone match; please review existing tasks")
    return matches[0] if matches else None


def _sheet_positions(sheet, first):
    canonical = {column.casefold(): column for column in EXCEL_COLUMNS}
    positions = {}
    location_columns = []
    for index, cell in enumerate(first):
        header = _text(cell).casefold()
        column = HEADER_ALIASES.get(header, canonical.get(header))
        if column:
            if column == "Location":
                location_columns.append(index)
                positions.setdefault(column, index)
                continue
            if column in positions:
                raise ValueError(f"Sheet '{sheet.title}': duplicate column {column}")
            positions[column] = index
    return positions, location_columns


def _combined_location(cells, indices):
    """Retain distinct location values, without repeating matching text."""
    values = []
    for index in indices:
        value = _text(cells[index])
        if not value:
            continue
        folded = value.casefold()
        if any(folded in existing.casefold() for existing in values):
            continue
        values = [existing for existing in values if existing.casefold() not in folded]
        values.append(value)
    return "; ".join(values)


def _header(sheet):
    for number, cells in enumerate(sheet.iter_rows(max_row=20, values_only=True), 1):
        positions, locations = _sheet_positions(sheet, cells)
        person = "Name" in positions and "Contact numb" in positions
        device = "Hostname" in positions or "Serial-Number" in positions
        if person or (device and positions.keys() & {"ENGINEER", "DATE APP", "Location"}):
            return number, cells, positions, locations
    return None


def import_workbook(db: sqlite3.Connection, file_obj: BinaryIO, filename: str, corrections=None) -> dict:
    workbook = load_workbook(file_obj, data_only=True, read_only=True)
    try:
        return _sync(db, workbook, filename, corrections or {})
    finally:
        workbook.close()


def _sync(db, workbook, filename, corrections):
    # Ignore known non-appointment tabs; they may contain huge inventory lists.
    # A suitable task sheet must contain identifying headers and at least one
    # scheduling/client field. Never infer a meaning for an unrecognised header.
    ignored = {"migration", "inventory", "updates", "issue", "issues"}
    sheets = []
    excluded = []
    for sheet in workbook.worksheets:
        if sheet.title.strip().casefold() in ignored or sheet.sheet_state != "visible":
            excluded.append(f"{sheet.title}: hidden or non-appointment sheet")
            continue
        header = _header(sheet)
        if header:
            sheets.append((sheet, *header))
        else:
            excluded.append(f"{sheet.title}: no appointment header in first 20 rows")
    if not sheets:
        raise ValueError("No appointment sheet found. Use recognised headers such as Name and Contact number, or Hostname or Serial-Number, plus ENGINEER, DATE APP or Location.")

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
    warnings: list[str] = []
    current_year = date.today().year
    seen_serials: dict[tuple[str, str], tuple[str, str, int]] = {}
    seen_hosts: dict[tuple[str, str], tuple[str, str, int]] = {}
    seen_people: set[tuple[tuple[str, str], str]] = set()
    breakdown, review = [], []
    for sheet, header_row, header_cells, positions, location_columns in sheets:
      before = inserted, updated, skipped
      site = next((s for s in ("Crystal Plaza", "Bangi", "Centre", "Branch")
                   if s.casefold() in sheet.title.casefold()), "")
      recognised = set(positions.values()) | set(location_columns)
      unknown = [_text(value) for index, value in enumerate(header_cells) if _text(value) and index not in recognised]
      if unknown:
          warnings.append(f"{sheet.title}: unrecognised columns not imported: {', '.join(unknown)}")
      if len(location_columns) > 1:
          warnings.append(f"{sheet.title}: multiple Location columns combined; please review the resulting addresses")
      for row_number, cells in enumerate(sheet.iter_rows(min_row=header_row+1, max_col=max(recognised) + 1, values_only=True), start=header_row+1):
        if not any(cells[index] not in (None, "") for index in recognised):
            # Blank formatted rows are not failed client records.
            continue
        raw = {column: cells[positions[column]] if column in positions else None for column in EXCEL_COLUMNS}
        record = {FIELD_MAP[column]: _text(raw[column]) for column in EXCEL_COLUMNS}
        if location_columns:
            record["location"] = _combined_location(cells, location_columns)
        # A repeated placeholder is not a device identity and must never match
        # or conflict with another device's serial number.
        edits = corrections.get(sheet.title, {}).get(str(row_number), {})
        record.update(edits)
        original = record.copy()
        issues = []
        def flag(message):
            if not issues:
                review.append({"sheet": sheet.title, "row": row_number, "fields": original, "issues": issues})
            issues.append(message)

        serial_unknown = record["serial_number"].casefold() == "unknown"
        if serial_unknown:
            record["serial_number"] = ""
        date_is_valid = True
        try:
            record["appointment_date"] = normalize_date(edits.get("appointment_date", raw["DATE APP"]), default_year=current_year)
        except ValueError as exc:
            date_is_valid = False
            record["appointment_date"] = None
            warnings.append(f"{sheet.title} row {row_number}: {exc}; date left unchanged or empty, please review")
            flag(warnings[-1])
        if record["status"] and record["status"] not in STATUSES:
            warnings.append(f"{sheet.title} row {row_number}: unknown status; keeping existing status or Pending")
            flag(warnings[-1])
            record["status"] = ""
        if not record["hostname"] and not record["serial_number"] and not _person_key(record["client_name"], record["contact_number"]):
            errors.append(f"{sheet.title} row {row_number}: provide Hostname, Serial-Number, or both Name and Contact number")
            flag(errors[-1])
            skipped += 1
            continue

        host_key = record["hostname"].casefold()
        serial_key = record["serial_number"].strip().casefold()
        engineer_key = record["engineer"].casefold()
        serial_identity = (serial_key, engineer_key)
        host_identity = (host_key, engineer_key)
        if serial_key and serial_identity in seen_serials:
            previous_sheet, previous_host, previous_row = seen_serials[serial_identity]
            reason = "duplicate task" if host_key and host_key == previous_host else "serial conflicts with another task"
            errors.append(f"{sheet.title} row {row_number}: {reason}; compare with {previous_sheet} row {previous_row}")
            flag(errors[-1])
            skipped += 1
            continue
        if host_key and host_identity in seen_hosts:
            previous_sheet, previous_serial, previous_row = seen_hosts[host_identity]
            if previous_serial and serial_key and previous_serial != serial_key:
                errors.append(f"{sheet.title} row {row_number}: Hostname has conflicting serial numbers; compare with {previous_sheet} row {previous_row}")
                flag(errors[-1])
                skipped += 1
                continue
            errors.append(f"{sheet.title} row {row_number}: duplicate Hostname; compare with {previous_sheet} row {previous_row}")
            flag(errors[-1])
            skipped += 1
            continue
        person_key = _person_key(record["client_name"], record["contact_number"]) if not host_key and not serial_key else None
        person_identity = (person_key, engineer_key) if person_key else None
        if person_identity and person_identity in seen_people:
            errors.append(f"{sheet.title} row {row_number}: repeated name and phone without a device ID; please review")
            flag(errors[-1])
            skipped += 1
            continue
        try:
            existing = _find_existing(db, record["hostname"], record["serial_number"], record["engineer"])
            if person_key:
                existing = _find_without_device(db, record["client_name"], record["contact_number"], record["engineer"])
        except ValueError as exc:
            errors.append(f"{sheet.title} row {row_number}: {exc}; please review")
            flag(errors[-1])
            skipped += 1
            continue
        if serial_key:
            seen_serials[serial_identity] = (sheet.title, host_key, row_number)
        if host_key:
            seen_hosts[host_identity] = (sheet.title, serial_key, row_number)
        if person_identity:
            seen_people.add(person_identity)
        now = utc_now()
        if existing:
            # Imported inventory fields remain fresh; web-owned fields are protected independently.
            values = {
                key: record[key]
                for column, key in FIELD_MAP.items()
                if (column in positions or key in edits) and column not in ("DATE APP", "REMARK", "STATUS")
            }
            if site:
                values["site"] = site
            if not record['engineer'] and existing['engineer']:
                values.pop('engineer', None)
            if serial_unknown and existing["serial_number"]:
                values["serial_number"] = existing["serial_number"]
            if date_is_valid and ("DATE APP" in positions or "appointment_date" in edits) and not existing["date_web_modified"]:
                values["appointment_date"] = record["appointment_date"]
            if ("REMARK" in positions or "remark" in edits) and not existing["remark_web_modified"]:
                values["remark"] = record["remark"]
            if record["status"] and not existing["status_web_modified"]:
                values["status"] = record["status"]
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
                    import_batch_id, source, created_at, updated_at, site
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Pending', ?, 'excel', ?, ?, ?)
                """,
                (
                    record["engineer"], record["hostname"], record["client_name"],
                    record["contact_number"], record["location"], record["last_logged_on"],
                    record["os_name"], record["serial_number"], record["hw_model"],
                    record["appointment_date"], record["remark"], batch_id, now, now, site,
                ),
            )
            ensure_checklist(db, cursor.lastrowid)
            inserted += 1
      breakdown.append({"sheet": sheet.title, "header": header_row, "added": inserted-before[0],
                        "updated": updated-before[1], "skipped": skipped-before[2]})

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
        "errors": errors,
        "warnings": warnings,
        "sheets": [sheet.title for sheet, *_ in sheets],
        "breakdown": breakdown, "excluded": excluded, "review": review,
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
