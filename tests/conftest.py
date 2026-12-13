"""Tests never touch the developer's own Transcribe folders. backend.app fixes
its paths at import: the install, settings.json, logs and hf sit in
%LOCALAPPDATA%\\Transcribe, and transcripts go to ~/Transcripts."""
import pytest

try:
    from backend import app, firstrun
except ImportError:         # the speech environment has no pywebview
    app = None


@pytest.fixture(autouse=True)
def _no_dev_folders(tmp_path, monkeypatch):
    if app is None:
        return
    home = tmp_path / "app-home"
    layout = firstrun.Layout(home, app.BUNDLE)
    monkeypatch.setattr(app, "LAYOUT", layout)
    monkeypatch.setattr(app, "VENV", layout.env)
    monkeypatch.setattr(app, "MODELS", layout.models)
    monkeypatch.setattr(app, "FFMPEG", layout.ffmpeg_exe)
    monkeypatch.setattr(app, "SETTINGS", home / "settings.json")
    monkeypatch.setattr(app, "LOGS", home / "logs")
    monkeypatch.setattr(app, "HF_HOME", home / "hf")
    monkeypatch.setattr(app, "OUT_DIR", tmp_path / "app-transcripts")
