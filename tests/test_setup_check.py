"""What the setup screen asks the backend: whether setup is needed, and
before it offers Install, whether setup's own first checks (the GPU, its
driver, free space) would stop it, and why."""
from types import SimpleNamespace

from backend import app, firstrun, models


def _setup_checks(monkeypatch, gpu=None, space=None):
    monkeypatch.setattr(app, "LAYOUT", object())

    def check(exc, result=None):
        def run(*_a, **_k):
            if exc:
                raise exc
            return result
        return run
    monkeypatch.setattr(firstrun, "check_gpu", check(gpu, {
        "name": "RTX", "compute": (8, 6), "vram_mib": 12288,
        "driver": "580.00"}))
    monkeypatch.setattr(firstrun, "check_space", check(space))


def test_source_runs_install_like_the_exe(monkeypatch):
    monkeypatch.setattr(firstrun, "check_gpu", lambda: {
        "name": "RTX", "compute": (8, 6), "vram_mib": 12288,
        "driver": "580.00"})
    status = app.Api().env_status()     # an empty home (tests/conftest.py)
    assert status["ready"] is False and status["space_gb"] > 0


def test_a_supported_pc_can_start(monkeypatch):
    _setup_checks(monkeypatch)
    assert app.Api().setup_check() == {"reason": None}


def test_a_failed_check_answers_with_its_reason(monkeypatch):
    _setup_checks(monkeypatch, gpu=firstrun.SetupError("No NVIDIA GPU was found."))
    assert app.Api().setup_check() == {"reason": "No NVIDIA GPU was found."}
    _setup_checks(monkeypatch, space=firstrun.SetupError("The drive is full."))
    assert app.Api().setup_check() == {"reason": "The drive is full."}


def test_setup_quotes_the_free_space_its_check_needs(monkeypatch):
    _setup_checks(monkeypatch)
    monkeypatch.setattr(app, "LAYOUT", SimpleNamespace(ready=lambda m: False))
    monkeypatch.setattr(firstrun, "space_needed",
                        lambda layout, m: int(17.51 * firstrun._GIB))
    assert app.Api().env_status() == {"ready": False, "space_gb": 18}
    monkeypatch.setattr(app.LAYOUT, "ready", lambda m: True)
    assert app.Api().env_status() == {"ready": True}


def test_an_unexpected_failure_leaves_setup_to_report_it(monkeypatch):
    _setup_checks(monkeypatch, gpu=PermissionError("denied"))
    assert app.Api().setup_check() == {"reason": None}


def test_launch_cleanup_keeps_an_older_model_until_this_one_passed_setup(
        monkeypatch):
    layout = app.LAYOUT                 # an empty home (tests/conftest.py)
    for p in (layout.python_exe, layout.ffmpeg_exe, layout.venv_python):
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"")
    # Up to v0.3.1, .ready named the environment, whichever model passed.
    (layout.env / ".ready").write_text(layout.env.name, encoding="utf-8")
    older = layout.models / "cohere-transcribe-2.0-e317dfd3fbb3"
    for d in (older, models.SILERO.dir(layout.models),
              models.PARAKEET.dir(layout.models)):
        d.mkdir(parents=True)
    monkeypatch.setattr(app, "FROZEN", True)
    monkeypatch.setattr(app.threading, "Thread", lambda target, args, daemon:
                        SimpleNamespace(start=lambda: target(*args)))
    app._launch_housekeeping()          # updated exe, not set up yet
    assert older.is_dir()
    (layout.env / ".ready").write_text(
        models.ASR_MODEL.spec.dir(layout.models).name, encoding="utf-8")
    app._launch_housekeeping()          # set up
    assert not older.exists()
