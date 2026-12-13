"""Transcribes audio on the GPU with a model from backend.models.ASR_MODELS,
after Silero VAD finds the speech; for a mixed recording, labels speakers
with pyannote. Emits a structured progress stream.

Spawned by backend.pipeline, one process per job:

    python -m backend.runner --mode {pertrack|mono} --audio A [--audio B ...]
        --out-dir T --models-root D --asr-model ID [--ffmpeg F]

pertrack takes one --audio per participant; mono takes exactly one. The
model folders are the ones backend.models names under --models-root.

Protocol: one compact JSON object per stdout line (flushed):
  {"ev":"phase","phase":P}              load_model | transcribe |
                                        load_diarize | diarize
  {"ev":"pct","phase":P,"pct":f}        0-100, throttled to integer steps
  {"ev":"input","i":k,"n":N}            starting input k of N (1-based)
  {"ev":"result","i":k,"json":path}     words for input k written to path
  {"ev":"done"}
  {"ev":"error","code":C,"msg":text}    C: no_cuda | hf_gate | oom | other

Result JSON: {"words": [{"word", "start", "end"[, "speaker"]}, ...],
"duration": seconds}. Words carry a speaker only in mono.

Import-safe: numpy, onnx_asr, torch, pyannote and the engines' libraries
load inside functions, so the protocol and the pure helpers are
unit-testable without a GPU.
"""
from __future__ import annotations

import argparse
import gc
import itertools
import json
import math
import os
import re
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

from . import asr, models
from .asr import SAMPLE_RATE, NoCuda, Unsupported
from .models import DIARIZATION_MODEL, DIARIZATION_REVISION
from .transcript import FILLERS

# Voice activity detection feeding the model. onnx-asr's defaults (30 ms pad,
# split at every 100 ms pause) cut speech off at segment edges: on a real
# 35-minute two-track meeting (measured 2026-09-25) they dropped audio holding
# 68 words WhisperX transcribed; these values dropped audio holding 12.
VAD_OPTIONS = {"speech_pad_ms": 200, "min_silence_duration_ms": 500,
               "max_speech_duration_s": 30}
# Segments the model decodes at a time: Parakeet peaked at about 3.8 GB of
# GPU memory at 2 (measured 2026-09-25).
BATCH_SIZE = 2

# onnx-asr gives each token's start time only. A word ends at its last token's
# start plus this slack (the 75th percentile of the gap to WhisperX-aligned
# word ends on the same meeting, 4,355 matched words), capped by the next
# word's start and the segment end.
WORD_END_SLACK = 0.18
# How far outside a forced-cut overlap to look for repeated words (seconds).
_OVERLAP_SLOP = 0.5

# Decoded alone, a short VAD segment gives the model little to go on: in
# crosstalk it can miss words it hears once it has the audio around them. So
# a segment of at most RETRY_MAX_S whose speech (the segment less its VAD
# padding) has RETRY_HOLE_S or more with no word is decoded again with
# RETRY_CONTEXT_S of audio on each side. The retry's words that start in the
# segment, or up to RETRY_EDGE_S before it (context shifts a word's time a
# little), replace the first pass if more of them aren't fillers. On a real
# 30-minute two-person meeting (measured 2026-09-27) that brought back three
# phrases said over the other person, and three more in its mixed recording,
# for about 4 s more; two other meetings came out word for word the same.
RETRY_MAX_S = 6.0
RETRY_HOLE_S = 0.6
RETRY_CONTEXT_S = 2.0
RETRY_EDGE_S = 0.2

_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class HfGate(Exception):
    """Hugging Face refused the gated diarization model."""


class BadAudio(Exception):
    """ffmpeg could not decode an input file."""


def gate_error(exc) -> bool:
    """True if exc (or what it wraps) is Hugging Face refusing access."""
    try:
        from huggingface_hub.errors import (GatedRepoError, HfHubHTTPError,
                                            RepositoryNotFoundError)
    except ImportError:
        return False
    seen = set()
    while exc is not None and id(exc) not in seen:
        seen.add(id(exc))
        if isinstance(exc, (GatedRepoError, RepositoryNotFoundError)):
            return True
        if isinstance(exc, HfHubHTTPError):
            status = getattr(getattr(exc, "response", None), "status_code",
                             None)
            if status in (401, 403):
                return True
        exc = exc.__cause__ or exc.__context__
    return False


def emit(obj) -> None:
    try:
        sys.stdout.write(json.dumps(obj) + "\n")
        sys.stdout.flush()
    except OSError:
        pass  # parent is gone (cancel or crash); the job object ends us next


def emit_phase(phase: str) -> None:
    emit({"ev": "phase", "phase": phase})


def make_pct_emitter(phase: str):
    """cb(float 0-100) -> {"ev":"pct"} events, one per rounded integer."""
    last = [-1]

    def cb(p):
        try:
            v = float(p)
        except (TypeError, ValueError):
            return
        if not math.isfinite(v):
            return
        r = round(v)
        if r != last[0]:
            last[0] = r
            emit({"ev": "pct", "phase": phase, "pct": v})

    return cb


def ffmpeg_cmd(ffmpeg, path) -> list:
    """Decode any media file to 16 kHz mono signed 16-bit PCM on stdout."""
    return [str(ffmpeg), "-nostdin", "-threads", "0", "-i", str(path),
            "-f", "s16le", "-ac", "1", "-acodec", "pcm_s16le",
            "-ar", str(SAMPLE_RATE), "-"]


def load_audio(ffmpeg, path):
    proc = subprocess.run(ffmpeg_cmd(ffmpeg, path), capture_output=True,
                          creationflags=_NO_WINDOW)
    if proc.returncode != 0:
        detail = proc.stderr.decode("utf-8", "replace").strip()
        raise BadAudio(
            f"Transcribe couldn't read {Path(path).name}. The file may be "
            "damaged, or not an audio or video recording. (ffmpeg: "
            + (detail.splitlines()[-1] if detail else
               f"exit code {proc.returncode}") + ")")
    import numpy as np
    return np.frombuffer(proc.stdout, np.int16).astype(np.float32) / 32768.0


def _norm(word: str) -> str:
    return re.sub(r"[^a-z0-9']", "", word.lower())


def words_from_segments(segments) -> list:
    """Words with absolute times from decoded VAD segments.

    Each segment has start, end, tokens, and timestamps (token start times
    relative to the segment). A token that begins with a space starts a new
    word. Silero VAD splits speech longer than max_speech_duration_s with a
    padded overlap, so both chunks can transcribe the words at the cut, with
    slightly different times. The words at the start of the later chunk that
    repeat the end of the earlier one (by text) are dropped.
    """
    words = []
    prev_end = None
    for seg in segments:
        start, end = float(seg.start), float(seg.end)
        seg_words = []
        for tok, t in zip(seg.tokens or (), seg.timestamps or ()):
            at = start + float(t)
            if not seg_words or tok.startswith(" "):
                seg_words.append({"word": tok.strip(), "start": at, "last": at})
            else:
                seg_words[-1]["word"] += tok
                seg_words[-1]["last"] = at
        seg_words = [w for w in seg_words if _norm(w["word"])]
        if prev_end is not None and start < prev_end:     # forced-cut overlap
            tail = [_norm(w["word"]) for w in words
                    if w["start"] >= start - _OVERLAP_SLOP]
            head = [_norm(w["word"]) for w in seg_words
                    if w["start"] <= prev_end + _OVERLAP_SLOP]
            k = next((k for k in range(min(len(tail), len(head)), 0, -1)
                      if tail[-k:] == head[:k]), 0)
            seg_words = seg_words[k:]
        for i, w in enumerate(seg_words):
            nxt = seg_words[i + 1]["start"] if i + 1 < len(seg_words) else end
            words.append({"word": w["word"], "start": round(w["start"], 3),
                          "end": round(min(nxt, w["last"] + WORD_END_SLACK,
                                           end), 3)})
        prev_end = end
    words.sort(key=lambda w: w["start"])
    return words


def _hole(seg, words) -> float:
    """Longest stretch of a segment's speech, its VAD padding left out, that
    none of its words covers (seconds)."""
    pad = VAD_OPTIONS["speech_pad_ms"] / 1000
    lo, hi = seg.start + pad, seg.end - pad
    longest, at = 0.0, lo
    for w in words:
        longest = max(longest, min(w["start"], hi) - at)
        at = max(at, w["end"])
    return max(longest, hi - at)


def _content_words(words) -> int:
    return sum(_norm(w["word"]) not in FILLERS for w in words)


def _with_context(engine, audio, seg):
    """A segment decoded again with RETRY_CONTEXT_S of audio on each side,
    as a segment of its own: whole words that start in it (see RETRY_EDGE_S).
    """
    a = max(0, round((seg.start - RETRY_CONTEXT_S) * SAMPLE_RATE))
    b = min(len(audio), round((seg.end + RETRY_CONTEXT_S) * SAMPLE_RATE))
    (res,) = engine.decode([audio[a:b]])
    shift = a / SAMPLE_RATE - seg.start
    tokens, stamps, keep = [], [], False
    for i, (tok, t) in enumerate(zip(res.tokens or (), res.timestamps or ())):
        t = float(t) + shift                  # now relative to the segment
        if i == 0 or tok.startswith(" "):     # a word starts here
            keep = -RETRY_EDGE_S <= t < seg.end - seg.start
        if keep:
            tokens.append(tok)
            stamps.append(t)
    return SimpleNamespace(start=seg.start, end=seg.end, tokens=tokens,
                           timestamps=stamps)


def retry_short_segments(engine, audio, segments) -> list:
    """segments, each short one with a hole in its words replaced by its
    decode with context when that has more words that aren't fillers."""
    out = list(segments)
    for k, seg in enumerate(segments):
        if seg.end - seg.start > RETRY_MAX_S:
            continue
        # The pieces of a forced cut overlap; words_from_segments pairs them.
        if ((k > 0 and seg.start < segments[k - 1].end)
                or (k + 1 < len(segments) and segments[k + 1].start < seg.end)):
            continue
        words = words_from_segments([seg])
        if _hole(seg, words) < RETRY_HOLE_S:
            continue
        again = _with_context(engine, audio, seg)
        if (_content_words(words_from_segments([again]))
                > _content_words(words)):
            out[k] = again
    return out


def classify(exc) -> tuple:
    """(code, user-facing message) for a failure."""
    text = str(exc)
    if isinstance(exc, NoCuda):
        return "no_cuda", (
            "This app needs an NVIDIA GPU, and the speech model could not "
            "start on it. Update your NVIDIA driver from nvidia.com and try "
            "again. (" + text + ")")
    if isinstance(exc, (BadAudio, Unsupported)):
        return "other", text
    if isinstance(exc, HfGate):
        return "hf_gate", (
            "Hugging Face refused the speaker-detection model. On the "
            "recording card, check the Hugging Face token (Change) and that "
            "its account accepted the conditions at huggingface.co/"
            + DIARIZATION_MODEL + ". (" + text + ")")
    low = text.lower()
    if ("outofmemory" in type(exc).__name__.lower() or "out of memory" in low
            or "failed to allocate memory" in low):
        return "oom", (
            "The GPU ran out of memory. Transcribe needs at least 6 GB of GPU "
            "memory; close other programs that use the GPU, such as games or "
            "other AI tools, and try again. (" + text + ")")
    return "other", f"{type(exc).__name__}: {text}"


def parse_args(argv):
    ap = argparse.ArgumentParser(prog="backend.runner")
    ap.add_argument("--mode", required=True, choices=("pertrack", "mono"))
    ap.add_argument("--audio", required=True, action="append")
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--models-root", required=True)
    ap.add_argument("--asr-model", required=True,
                    choices=sorted(models.ASR_MODELS))
    ap.add_argument("--ffmpeg", default="ffmpeg")
    return ap.parse_args(argv)


class Vad:
    """Silero VAD on the CPU, with VAD_OPTIONS."""

    def __init__(self, vad_dir: Path):
        import onnxruntime as ort
        ort.set_default_logger_severity(3)   # warnings arrive as UTF-16 noise
        import onnx_asr
        self._vad = onnx_asr.load_vad("silero", vad_dir,
                                      providers=["CPUExecutionProvider"])

    def spans(self, audio):
        """(start, end) sample ranges of speech, found as they are needed."""
        import numpy as np
        return next(iter(self._vad.segment_batch(
            audio[None, :], np.array([len(audio)], dtype=np.int64),
            SAMPLE_RATE, **VAD_OPTIONS)))


def _diarize(audio) -> list:
    """(start, end, speaker) turns, one speaker at a time, from pyannote."""
    import torch
    from pyannote.audio import Pipeline
    try:
        # Downloads go under HF_HOME, which the app points into its own home.
        pipeline = Pipeline.from_pretrained(
            DIARIZATION_MODEL, revision=DIARIZATION_REVISION,
            token=os.environ.get("HF_TOKEN"))
    except Exception as exc:
        if gate_error(exc):
            raise HfGate(str(exc)) from exc
        raise
    if pipeline is None:
        raise HfGate(f"could not load {DIARIZATION_MODEL}")
    pipeline.to(torch.device("cuda"))
    emit_phase("diarize")
    pct = make_pct_emitter("diarize")

    def hook(step_name, step_artifact=None, file=None, total=None,
             completed=None):
        # "embeddings" is the long step that reports completed/total.
        if step_name == "embeddings" and total:
            pct(100.0 * (completed or 0) / total)

    output = pipeline({"waveform": torch.from_numpy(audio)[None],
                       "sample_rate": SAMPLE_RATE}, hook=hook)
    return [(seg.start, seg.end, speaker) for seg, _, speaker in
            output.exclusive_speaker_diarization.itertracks(yield_label=True)]


def decode_spans(engine, audio, spans, duration) -> list:
    """Segments (start, end, tokens, timestamps) for speech spans (sample
    ranges), decoded BATCH_SIZE at a time."""
    pct = make_pct_emitter("transcribe")
    segments = []
    spans = iter(spans)
    while batch := list(itertools.islice(spans, BATCH_SIZE)):
        results = engine.decode([audio[a:b] for a, b in batch])
        for (a, b), res in zip(batch, results, strict=True):
            segments.append(SimpleNamespace(
                start=a / SAMPLE_RATE, end=b / SAMPLE_RATE,
                tokens=list(res.tokens or ()),
                timestamps=list(res.timestamps or ())))
        if duration:
            pct(min(100.0, 100.0 * segments[-1].end / duration))
    return segments


def _transcribe(engine, audio, spans, duration) -> list:
    """Words for speech spans."""
    emit_phase("transcribe")
    segments = decode_spans(engine, audio, spans, duration)
    return words_from_segments(retry_short_segments(engine, audio, segments))


def _run(args) -> None:
    if args.mode == "mono" and len(args.audio) != 1:
        raise ValueError("mono takes exactly one --audio")
    root = Path(args.models_root)
    vad = Vad(models.SILERO.dir(root))
    emit_phase("load_model")
    engine = asr.load(models.ASR_MODELS[args.asr_model], root)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    n = len(args.audio)
    for i, path in enumerate(args.audio, 1):
        emit({"ev": "input", "i": i, "n": n})
        audio = load_audio(args.ffmpeg, path)
        duration = len(audio) / SAMPLE_RATE
        words = _transcribe(engine, audio, vad.spans(audio), duration)
        if args.mode == "mono":
            engine.close()              # free the GPU before diarization
            engine = None
            gc.collect()
            emit_phase("load_diarize")
            from .transcript import assign_speakers
            words = assign_speakers(words, _diarize(audio))
        result = {"words": words, "duration": round(duration, 3)}
        js = out_dir / f"{i:03d}.json"
        js.write_text(json.dumps(result), encoding="utf-8")
        emit({"ev": "result", "i": i, "json": str(js)})
    emit({"ev": "done"})


def main(argv=None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    try:
        _run(args)
    except Exception as exc:  # surface everything to the UI as one error
        code, msg = classify(exc)
        emit({"ev": "error", "code": code, "msg": msg})
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
