"""The speech model registry and which model a job gets."""
import importlib

import pytest

from backend import models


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


def test_the_model_jobs_use_is_one_the_runner_accepts():
    assert models.ASR_MODELS[models.ASR_MODEL.id] is models.ASR_MODEL
