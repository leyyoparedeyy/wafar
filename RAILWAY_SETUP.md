# Railway setup (FastAPI + SQLite)

This project can run the existing Python app on Railway without the unfinished
Netlify rewrite. Review Railway's current plan and volume charges before use.

1. Connect the private GitHub repository to Railway as a service.
2. Attach a persistent volume to that service at `/var/beyond2u`. Set the
   service start command to `python -m app.railway_start` and the healthcheck
   path to `/api/health`. This command refuses to start if a real volume is not
   mounted at the configured storage path. Configure these settings on the
   Railway service; legacy `railway.toml` configuration is deprecated.
3. Set the following service variables privately in Railway:
   - `APP_ENV=production`
   - `APP_STORAGE_DIR=/var/beyond2u`
   - `COOKIE_SECURE=true`
   - `STAFF_ID`: a non-default ID, 3–64 printable characters
   - `STAFF_PASSWORD`: a strong, non-default password, 8–128 printable characters
   - `SUPERVISOR_PIN`: a non-default PIN, 4–64 printable characters
4. Deploy and generate the service's HTTPS domain in Railway's networking
   settings. Test login, task updates, attachments, Excel and backup with dummy
   records before using real data.

Do not put credentials in Git, chat, screenshots, or a public repository.
Environment credentials initialize a new database; staff credentials and a PIN
changed through the portal are stored in SQLite and survive a restart.

The volume stores `/var/beyond2u/data/fieldflow.db` and
`/var/beyond2u/backups/`. Task attachments are stored in SQLite. Backups on the
same volume are not an independent disaster backup; keep protected copies
elsewhere and verify restoration. The existing local database and attachments
are ignored by Git and do not automatically transfer to Railway. Do not transfer
real client data without company authorization.

The HTTPS URL is publicly reachable. A shared staff ID and password do not
identify individual staff or restrict their access to a subset of tasks. Have
company IT review access, backups, and usage limits before using real client data.
