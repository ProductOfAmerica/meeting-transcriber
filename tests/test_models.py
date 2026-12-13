"""The speech model registry and which model a job gets."""
import importlib

import pytest

from backend import firstrun, models

PARAKEET = models.ASR_MODELS["parakeet-tdt-0.6b-v2"]


def test_every_model_names_an_engine_that_loads_without_its_libraries():
    for m in models.ASR_MODELS.values():
        engine = importlib.import_module(f"backend.asr.{m.engine}")
        assert callable(engine.load), m.id
        assert all(len(pair) == 2 for pair in m.options), m.id


def test_every_folder_a_job_needs_is_kept_by_setup():
    for m in models.ASR_MODELS.values():
        assert set(models.specs(m)) <= set(models.ALL)
        assert models.SILERO in models.specs(m)


def test_pinned_files_are_listed_once_with_a_sha256():
    for spec in models.ALL:
        names = [f for f, _ in spec.files]
        assert len(names) == len(set(names)), spec.name
        assert all(len(h) == 64 for _, h in spec.files), spec.name


def test_parakeet_on_every_gpu_setup_accepts():
    assert models.choose_asr("", firstrun.MIN_COMPUTE) is PARAKEET
    assert models.choose_asr("", (12, 0)) is PARAKEET


def test_the_setting_wins_and_an_unknown_one_says_what_to_use():
    assert models.choose_asr("parakeet-tdt-0.6b-v2", (12, 0)) is PARAKEET
    with pytest.raises(ValueError) as e:
        models.choose_asr("whisper", (8, 6))
    assert '"whisper"' in str(e.value)
    assert all(m in str(e.value) for m in models.ASR_MODELS)


def test_a_setting_this_gpu_cant_run_is_refused_before_any_download():
    with pytest.raises(ValueError, match="needs 7.5 or newer"):
        models.choose_asr("parakeet-tdt-0.6b-v2", (7, 0))
    assert models.choose_asr("parakeet-tdt-0.6b-v2", (8, 6)) is PARAKEET


def test_a_setting_that_is_not_a_string_is_an_unknown_model():
    with pytest.raises(ValueError, match="unknown speech model"):
        models.choose_asr(["parakeet-tdt-0.6b-v2"], (8, 6))


def test_setup_reports_an_unknown_setting_as_a_setup_error():
    with pytest.raises(firstrun.SetupError):
        firstrun.choose_asr("whisper", {"compute": (8, 6)})
