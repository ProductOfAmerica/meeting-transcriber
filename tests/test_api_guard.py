"""Guard: backend/runner.py and backend/asr call these onnx-asr and ONNX
Runtime APIs directly.
A dependency bump (see requirements.in) that drifts any of them must fail
HERE, fast, with a pointer, instead of during a real transcription.
Skipped in environments without the runtime stack (e.g. the build venv).
"""
import inspect
import typing

import pytest

onnx_asr = pytest.importorskip("onnx_asr")
ort = pytest.importorskip("onnxruntime")

from backend import runner  # noqa: E402

POINTER = ("A pinned runtime API drifted. backend/runner.py or backend/asr "
           "relies on it. "
           "Update runner.py, re-pin in requirements.in, regenerate "
           "requirements.lock, then re-run on a real GPU.")


def test_load_functions_take_a_local_path_and_providers():
    for fn in (onnx_asr.load_model, onnx_asr.load_vad):
        params = inspect.signature(fn).parameters
        assert {"path", "providers"} <= set(params), f"{fn.__name__}: {POINTER}"


def test_timestamps_adapter_and_vad_segmenter_exist():
    from onnx_asr import adapters
    from onnx_asr.vad import BaseVad
    assert hasattr(adapters.TextResultsAsrAdapter,
                   "with_timestamps"), POINTER
    params = list(inspect.signature(BaseVad.segment_batch).parameters)
    assert params[1:4] == ["waveforms", "waveforms_len",
                           "sample_rate"], POINTER


def test_runner_vad_options_are_known_to_onnx_asr():
    from onnx_asr import adapters
    known = set(typing.get_type_hints(adapters.VadOptions))
    assert set(runner.VAD_OPTIONS) <= known, POINTER


def test_recognize_takes_a_sample_rate_and_gives_token_times():
    from onnx_asr import adapters
    from onnx_asr.asr import TimestampedResult
    params = inspect.signature(
        adapters.TimestampedResultsAsrAdapter.recognize).parameters
    assert "sample_rate" in params, POINTER
    fields = set(TimestampedResult.__dataclass_fields__)
    assert {"tokens", "timestamps"} <= fields, POINTER


def test_onnxruntime_can_preload_cuda_dlls():
    assert callable(getattr(ort, "preload_dlls", None)), POINTER
