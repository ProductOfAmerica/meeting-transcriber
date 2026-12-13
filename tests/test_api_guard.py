"""Guard: backend/runner.py and backend/asr call these onnx-asr, ONNX Runtime,
transformers and torch APIs directly.
A dependency bump (see requirements.in) that drifts any of them must fail
HERE, fast, with a pointer, instead of during a real transcription.
Skipped in environments without the runtime stack (e.g. the build venv).
"""
import inspect
import typing

import pytest

onnx_asr = pytest.importorskip("onnx_asr")
ort = pytest.importorskip("onnxruntime")
torch = pytest.importorskip("torch")
transformers = pytest.importorskip("transformers")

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


def test_cohere_loads_through_the_auto_classes():
    from transformers.models.auto import modeling_auto, processing_auto
    assert modeling_auto.MODEL_FOR_SPEECH_SEQ_2_SEQ_MAPPING_NAMES.get(
        "cohere_asr_v2") == "CohereAsrV2ForConditionalGeneration", POINTER
    assert processing_auto.PROCESSOR_MAPPING_NAMES.get(
        "cohere_asr_v2") == "CohereAsrV2Processor", POINTER


def test_cohere_processor_transcribes_and_times_words():
    from transformers import CohereAsrV2Processor as P
    params = inspect.signature(P.apply_transcription_request).parameters
    assert {"audio", "language", "transcript_mode"} <= set(params), POINTER
    assert "audio_chunk_index" in inspect.signature(P.decode).parameters,         POINTER
    params = list(inspect.signature(P.align_word_timestamps).parameters)
    assert params[1:6] == ["transcriptions", "alignment_logits",
                           "attention_mask", "language",
                           "audio_chunk_index"], POINTER


def test_cohere_generate_returns_alignment_logits():
    from transformers.models.cohere_asr_v2 import modeling_cohere_asr_v2 as m
    fields = set(m.CohereAsrV2GenerateOutput.__dataclass_fields__)
    assert {"sequences", "alignment_logits"} <= fields, POINTER


def test_torch_tells_native_bfloat16_from_emulated():
    params = inspect.signature(torch.cuda.is_bf16_supported).parameters
    assert "including_emulation" in params, POINTER


def test_torchaudio_still_aligns_for_cohere():
    # Cohere's processor times words with these; torchaudio 2.9 removes them.
    from torchaudio import functional
    assert callable(getattr(functional, "forced_align", None)), POINTER
    assert callable(getattr(functional, "merge_tokens", None)), POINTER
