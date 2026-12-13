"""What the setup screen asks the backend: whether setup is needed, and
before it offers Install, whether setup's own first checks (the GPU, its
driver, free space) would stop it, and why."""
from types import SimpleNamespace

from backend import app, firstrun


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
