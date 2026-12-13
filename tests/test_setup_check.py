"""What the setup screen asks the backend: whether setup is needed, and
before it offers Install, whether setup's own first checks (the GPU, its
driver, free space) would stop it, and why."""
from types import SimpleNamespace

from backend import app, firstrun


def _frozen(monkeypatch, gpu=None, space=None):
    monkeypatch.setattr(app, "FROZEN", True)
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


def test_source_runs_pick_a_model_without_setups_gpu_floors(monkeypatch):
    monkeypatch.setattr(firstrun, "check_gpu", lambda: 1 / 0)
    monkeypatch.setattr(firstrun, "list_gpus", lambda: [
        {"name": "A", "compute": (6, 1), "vram_mib": 4096, "driver": "1"},
        {"name": "B", "compute": (8, 6), "vram_mib": 4096, "driver": "1"}])
    assert app.Api()._asr_model().id == "cohere-transcribe-2.0"


def test_source_runs_never_see_the_installer():
    api = app.Api()
    assert api.env_status() == {"ready": True}
    assert api.setup_check() == {"reason": None}


def test_a_supported_pc_can_start(monkeypatch):
    _frozen(monkeypatch)
    assert app.Api().setup_check() == {"reason": None}


def test_a_failed_check_answers_with_its_reason(monkeypatch):
    _frozen(monkeypatch, gpu=firstrun.SetupError("No NVIDIA GPU was found."))
    assert app.Api().setup_check() == {"reason": "No NVIDIA GPU was found."}
    _frozen(monkeypatch, space=firstrun.SetupError("The drive is full."))
    assert app.Api().setup_check() == {"reason": "The drive is full."}


def test_setup_quotes_the_free_space_its_check_needs(monkeypatch):
    _frozen(monkeypatch)
    monkeypatch.setattr(app, "LAYOUT", SimpleNamespace(ready=lambda m: False))
    monkeypatch.setattr(firstrun, "space_needed",
                        lambda layout, m: int(17.51 * firstrun._GIB))
    assert app.Api().env_status() == {"ready": False, "space_gb": 18}
    monkeypatch.setattr(app.LAYOUT, "ready", lambda m: True)
    assert app.Api().env_status() == {"ready": True}


def test_an_unexpected_failure_leaves_setup_to_report_it(monkeypatch):
    _frozen(monkeypatch, gpu=PermissionError("denied"))
    assert app.Api().setup_check() == {"reason": None}
