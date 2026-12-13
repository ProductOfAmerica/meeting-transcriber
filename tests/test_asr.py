"""The speech engines' glue that runs without a GPU."""
import importlib
import inspect

import pytest

from backend import asr, models
from backend.asr import cohere


def _stamp(chunks, unaligned=()):
    return {"text": "", "chunks": [{"text": t, "timestamp": (a, b)}
                                   for t, a, b in chunks],
            "unaligned_words": [{"text": t, "index": i} for t, i in unaligned]}


def test_cohere_words_become_tokens_that_start_words():
    r = cohere._result(_stamp([("Hello", 0.5, 0.9), ("there.", 1.0, 1.4)]))
    assert r.tokens == [" Hello", " there."]
    assert r.timestamps == [0.5, 1.0]


def test_an_untimed_word_starts_where_the_word_before_it_ends():
    r = cohere._result(_stamp([("so", 0.2, 0.4), ("plan.", 1.1, 1.5)],
                              unaligned=[("um", 0), ("the", 2)]))
    assert r.tokens == [" um", " so", " the", " plan."]
    assert r.timestamps == [0.0, 0.2, 0.4, 1.1]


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
