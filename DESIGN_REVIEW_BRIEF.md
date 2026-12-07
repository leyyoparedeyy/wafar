# Beyond2U Portal — Design Review Brief

## Purpose

Review the design and relevant frontend code of the Beyond2U Field Deployment & Appointment Portal and recommend practical improvements. Focus on the visual design, user experience, information architecture, accessibility, and mobile usability. Inspect the provided source files and, if possible, run the app before making recommendations. Do not assume a redesign is required; identify what works as well as what should change.

## System overview

This is an internal field-operations portal for Beyond2u Sdn Bhd. It supports assigning and tracking client device deployment appointments. The main users are:

- **Field engineers**, who view their assigned daily appointments and update work progress.
- **Supervisors**, who manage assignments, monitor progress, and maintain the task list.

The application is a locally hosted web app built with Python/FastAPI, SQLite, HTML, CSS, and vanilla JavaScript. Excel files are used to import and export deployment lists.

## Current functionality

### Engineer view

- Select an engineer and appointment date to see assigned tasks.
- Search that engineer’s tasks.
- View client contact details, appointment date, location, device/host information, OS, model, and last logged-on value.
- Call or WhatsApp the client, copy details, or open the location in Google Maps.
- Change task status, add a remark, reschedule an appointment, and update a field checklist.

### Supervisor view

- View deployment status totals and filter tasks by engineer, date, and status.
- Search tasks and review task details.
- Add a client task manually.
- Import `.xlsx` deployment workbooks and export the current task list to Excel.
- Review import batches and delete tasks associated with a batch.
- Clear all tasks after confirmation; the system creates a database backup before destructive actions.
- Unlock Supervisor controls with a PIN and change the PIN.

### Excel and task behavior

- Imports match existing records by hostname, then serial number.
- New imported tasks begin with Pending status.
- Portal-edited status, remark, and appointment date can be protected from later imports.
- The app checks workbook columns and upload size, validates identifiers, and prevents duplicate serial numbers.

## Current interface and implementation notes

- The interface is a single-page application with **Daily tasks** and **Supervisor** tabs.
- It uses responsive CSS and utility classes, task cards, status summary cards, filters, confirmation dialogs, forms, and toast notifications.
- Tailwind CSS is currently loaded from a CDN.
- The project’s UI files are `static/index.html`, `static/app.js`, and `static/styles.css`.
- API routes and server behavior are primarily in `app/main.py`; task/database behavior is in `app/database.py` and `app/excel_service.py`.
- The source package includes the application code, frontend assets, tests, and dependency list. Database files and Excel workbooks are intentionally excluded because they may contain operational or client data.

## Design review requested

Please inspect the whole user experience and provide a prioritized design review covering:

1. **Visual hierarchy and consistency** — Does the screen make the most important actions and information easy to find? Are colors, typography, spacing, status colors, and controls consistent?
2. **Engineer workflow** — Is it quick and clear to find today’s jobs, contact a client, navigate to the location, update the checklist, and finish or reschedule a task?
3. **Supervisor workflow** — Are monitoring, filtering, adding tasks, importing/exporting, PIN management, batch deletion, and reset actions organized in a sensible way?
4. **Task-card information design** — Is the amount and ordering of client/device information appropriate, especially on a phone? What should be emphasized, collapsed, or hidden?
5. **Mobile and field use** — Can engineers use it one-handed on a phone, outdoors, and with limited bandwidth? Are touch targets and text sizes adequate?
6. **Accessibility and clarity** — Assess keyboard navigation, focus handling, screen-reader labels, color contrast, error messages, confirmation flows, and understandable status/checklist wording.
7. **Privacy-conscious design** — Consider how client names, phone numbers, locations, and device identifiers are displayed and whether the interface should avoid exposing unnecessary information.
8. **Responsive and loading/error states** — Recommend useful empty, loading, slow-network, offline, and API-error states.
9. **Localization** — The intended users may prefer English or Malay. Recommend whether the interface should support both and how to do so consistently.
10. **Prioritization** — Separate critical usability/accessibility issues from optional visual polish.

## Requested response format

Please return:

- A short overall assessment.
- The **top 5 design improvements**, ordered by impact.
- For each improvement: the user problem, a concrete suggested change, and which screen/component it affects.
- Any quick wins that can be implemented without a full redesign.
- A suggested page or task-card layout if the current information architecture should change.
- Any assumptions or questions that need user feedback before implementation.

Keep recommendations specific to this portal and its two user groups. Preserve the existing workflows unless there is a clear reason to change them. Where a design recommendation requires code changes, identify the relevant file(s) and give a small, concrete example or implementation direction. Do not rewrite the entire application. Focus on design and usability; clearly label any technical or security concern that is outside the visual-design scope.
