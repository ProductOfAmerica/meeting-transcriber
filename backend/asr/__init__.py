"""Speech recognition engines, one module per kind of model.

Each module has load(model_dir, **options) -> an engine with:

    decode(waveforms) -> one result per 16 kHz float32 waveform, each with
        tokens: strings; a token that starts with a space starts a word
        timestamps: each token's start, in seconds from its waveform's start
    close()            frees the GPU memory the engine holds

backend.models.ASR_MODELS names the engine and options for each model.
Import-safe: an engine imports its libraries inside load().
"""
from __future__ import annotations

import importlib
from pathlib import Path

SAMPLE_RATE = 16000


class NoCuda(Exception):
    """The speech model could not run on the GPU."""


class Unsupported(Exception):
    """This GPU can't run the chosen speech model; the message says why."""


def load(model, models_root):
    """The engine for model (a backend.models.AsrModel) from its folder."""
    engine = importlib.import_module(f"{__name__}.{model.engine}")
    return engine.load(model.spec.dir(Path(models_root)), **dict(model.options))
