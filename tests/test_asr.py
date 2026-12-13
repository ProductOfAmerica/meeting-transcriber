"""The speech engines' glue that runs without a GPU."""
import importlib
import inspect

import pytest

from backend import asr, models


@pytest.mark.parametrize("model", list(models.ASR_MODELS.values()),
                         ids=lambda m: m.id)
def test_each_model_reaches_its_engine_with_its_folder_and_options(
        model, monkeypatch, tmp_path):
    seen = {}
    engine = importlib.import_module(f"backend.asr.{model.engine}")
    accepts = inspect.signature(engine.load).parameters
    assert set(dict(model.options)) <= set(accepts) - {"model_dir"}
    monkeypatch.setattr(engine, "load",
                        lambda d, **kw: seen.update(dir=d, options=kw))
    asr.load(model, tmp_path)
    assert seen == {"dir": model.spec.dir(tmp_path),
                    "options": dict(model.options)}
