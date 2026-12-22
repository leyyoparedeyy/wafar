from pathlib import Path

import pytest

from app.railway_start import check_railway_settings


def test_requires_production_and_persistent_volume(monkeypatch, tmp_path):
    monkeypatch.setenv("APP_ENV", "development")
    with pytest.raises(RuntimeError, match="production"):
        check_railway_settings()
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.delenv("RAILWAY_VOLUME_MOUNT_PATH", raising=False)
    monkeypatch.delenv("APP_STORAGE_DIR", raising=False)
    with pytest.raises(RuntimeError, match="volume"):
        check_railway_settings()
    monkeypatch.setenv("RAILWAY_VOLUME_MOUNT_PATH", str(tmp_path))
    monkeypatch.setenv("APP_STORAGE_DIR", str(tmp_path))
    monkeypatch.setattr(Path, "is_mount", lambda self: False)
    with pytest.raises(RuntimeError, match="volume mount"):
        check_railway_settings()
    monkeypatch.setattr(Path, "is_mount", lambda self: True)
    check_railway_settings()
    monkeypatch.setenv("APP_STORAGE_DIR", str(tmp_path / "wrong"))
    with pytest.raises(RuntimeError, match="volume mount"):
        check_railway_settings()
