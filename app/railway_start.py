"""Fail closed if the Railway deployment lacks its persistent storage."""

import os
from pathlib import Path

import uvicorn


def check_railway_settings() -> None:
    if os.getenv("APP_ENV", "").strip().lower() != "production":
        raise RuntimeError("Railway requires APP_ENV=production.")
    mount_value = os.getenv("RAILWAY_VOLUME_MOUNT_PATH", "").strip()
    storage_value = os.getenv("APP_STORAGE_DIR", "").strip()
    if not mount_value or not storage_value:
        raise RuntimeError("Attach a Railway volume and set APP_STORAGE_DIR to its mount path.")
    mount = Path(mount_value)
    storage = Path(storage_value)
    if not mount.is_absolute() or not storage.is_absolute():
        raise RuntimeError("The Railway volume and APP_STORAGE_DIR must use absolute paths.")
    if mount.resolve() != storage.resolve() or not mount.is_mount():
        raise RuntimeError("APP_STORAGE_DIR must point to the attached Railway volume mount.")


def main() -> None:
    check_railway_settings()
    uvicorn.run("app.main:app", host="0.0.0.0", port=int(os.environ.get("PORT", "8000")))


if __name__ == "__main__":
    main()
