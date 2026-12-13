"""Pinned speech-model files: exact repo revision and sha256 for every file.

Import-safe. `fetch(root, ...)` downloads each model into a temporary
sibling folder, verifies every file, then renames the folder into place, so a
model folder that exists is complete. The file lists are the files each
model's loader opens: onnx-asr's in fp32, and transformers' for Cohere
(traced, then loaded from a folder holding only those). From source, python
-m backend.devsetup fetches them into the repo.

ASR_MODELS lists the speech recognition models in order of preference; a
job uses settings.json's asr_model, else the first one the GPU can run.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from . import fetch as _fetch
from . import fsutil


@dataclass(frozen=True)
class ModelSpec:
    name: str
    repo: str
    revision: str
    files: tuple            # ((filename, sha256), ...)
    size: int               # bytes, all files together (the Hub's listing)

    def dir(self, root) -> Path:
        return Path(root) / f"{self.name}-{self.revision[:12]}"

    def partial(self, root) -> Path:
        """Where fetch() gathers the files until all of them verify."""
        return Path(root) / f".{self.dir(root).name}.partial"

    def url(self, filename: str) -> str:
        return (f"https://huggingface.co/{self.repo}/resolve/"
                f"{self.revision}/{filename}")


PARAKEET = ModelSpec(
    name="parakeet-tdt-0.6b-v2",
    repo="istupakov/parakeet-tdt-0.6b-v2-onnx",       # CC-BY-4.0
    revision="0bbb45a3365852604aef28b538a8f066f4ccaa85",
    files=(
        ("config.json",
         "666903c76b9798caf2c210afd4f6cd60b08a8dbf9800ec8d7a3bc0d2148ac466"),
        ("vocab.txt",
         "ec182b70dd42113aff6c5372c75cac58c952443eb22322f57bbd7f53977d497d"),
        ("decoder_joint-model.onnx",
         "cbb52a07bd70ab5b67f8439d4b3cd8704b18467b4430bcacb5adabe154b8d191"),
        ("encoder-model.onnx",
         "3987bcd28175d829d12888a996a84e8f62a0e374d9ffd640662c1515adc679d3"),
        ("encoder-model.onnx.data",
         "4dab7362d4874d85965045b1e41b2d61dd2cc0fb25671a7f6b3dc47bf120cc41"),
    ),
    size=2512992566)

SILERO = ModelSpec(
    name="silero-vad",
    repo="istupakov/silero-vad-onnx",                 # MIT
    revision="b3e3ee3cce4c11ceb63b1a0b229d916069c1ddf6",
    files=(
        ("config.json",
         "1094039d370c82889582ba739a3d1caac5754c8b3a17a66a534200c9f72086e2"),
        ("silero_vad.onnx",
         "1a153a22f4509e292a94e67d6f9b85e8deb25b4988682b7e174c65279d8788e3"),
    ),
    size=2327554)

COHERE = ModelSpec(
    name="cohere-transcribe-2.0",
    repo="CohereLabs/cohere-transcribe-2.0",          # Apache-2.0
    revision="e317dfd3fbb332e2478a9d8f6672a5a73731ce6b",
    files=(
        ("alignment_tokenizer/tokenizer.json",
         "f8cc0473d6eddf38289a2084c3a12bbf211911ff95819fe5f3ee43c113bb1587"),
        ("alignment_tokenizer/tokenizer_config.json",
         "0c661b8af99274bf302673793b8e85ae90050d330a8be42cf121f61c64c75f68"),
        ("chat_template.jinja",
         "54a355aeca36937a3152140f93316847497717c68bdcbd534ec0db154812746c"),
        ("config.json",
         "ef82fbeab78cb16d616784ca68a0b718c1fefde75bb22de1703fb7a9fa006a68"),
        ("generation_config.json",
         "66f1c7bee7c16a0ec29b660a9c178693aa3aebc527b5b49491eae5485f947bf4"),
        ("model.safetensors",
         "fa297096a0ca09110b7d21c89a8987ed5e8bfbd377809221dd45f0da11319e30"),
        ("processor_config.json",
         "c6b8badb39b4621af0348edf9c2fca088ff178d8b6e664933c5023ced493b773"),
        ("special_tokens_map.json",
         "d385b32b139031cd70ae6d5010b6ad47803e4e5e672418a8e2a10353eddb09bf"),
        ("tokenizer.json",
         "e1d0e811976d86979b8d4320d26b52c626b45588b1d9bb39846613bdb054fee5"),
        ("tokenizer_config.json",
         "9acb489676f6933e83f121cb0974d1f055b283dca5b7bf7c99cc647c7942abc3"),
    ),
    size=4298293756)


@dataclass(frozen=True)
class AsrModel:
    """A speech recognition model: its pinned files and the backend.asr
    engine module that runs it, with that module's load() options."""
    id: str                 # settings.json asr_model, backend.runner --asr-model
    label: str              # how the transcript names it
    engine: str
    spec: ModelSpec
    options: tuple = ()     # ((name, value), ...)
    min_compute: tuple = (7, 5)     # CUDA compute capability


ASR_MODELS = {m.id: m for m in (
    # Right in 35 places where the two models wrote different words, against
    # Parakeet's 13, in a blind listening test on five of the user's meetings.
    # Its word times gave 98.6% of words the speaker WhisperX gave them on a
    # 4-speaker meeting, as Parakeet's did (both measured 2026-12-12).
    # bfloat16 weights: native from compute capability 8.0 (RTX 30 series).
    AsrModel(id="cohere-transcribe-2.0", label="Cohere Transcribe 2.0",
             engine="cohere", spec=COHERE, options=(("language", "en"),),
             min_compute=(8, 0)),
    AsrModel(id="parakeet-tdt-0.6b-v2", label="NVIDIA Parakeet TDT 0.6B v2",
             engine="onnxasr", spec=PARAKEET,
             options=(("name", "nemo-parakeet-tdt-0.6b-v2"),)),
)}


def choose_asr(setting, compute) -> AsrModel:
    """The model a job uses: setting (settings.json's asr_model) if it is
    set, else the first in ASR_MODELS a GPU of compute capability compute
    (major, minor) can run. Raises ValueError for a setting that names no
    model, or one this GPU can't run."""
    if setting:
        if not isinstance(setting, str) or setting not in ASR_MODELS:
            raise ValueError(
                "settings.json names an unknown speech model, "
                f"{json.dumps(setting)}. "
                "Use one of " + ", ".join(ASR_MODELS) + ", or remove "
                "asr_model to let Transcribe choose.")
        model = ASR_MODELS[setting]
        if tuple(compute) < model.min_compute:
            raise ValueError(
                f"settings.json picks {model.label}, which this GPU (compute "
                f"capability {compute[0]}.{compute[1]}) can't run: it needs "
                f"{model.min_compute[0]}.{model.min_compute[1]} or newer. "
                "Remove asr_model to let Transcribe choose.")
        return model
    return next(m for m in ASR_MODELS.values()
                if tuple(compute) >= m.min_compute)


def specs(asr_model) -> tuple:
    """The model folders a job with asr_model needs."""
    return (asr_model.spec, SILERO)


# Every folder a job could need; setup keeps them all.
ALL = tuple(dict.fromkeys([m.spec for m in ASR_MODELS.values()] + [SILERO]))

# Speaker diarization for mixed recordings: gated, so the runner downloads it
# on first use with the user's Hugging Face token. Pinned to the commit that
# was main on 2026-09-26; its config.yaml loads only the repo's own
# segmentation, embedding and plda folders, so this pins all of it.
DIARIZATION_MODEL = "pyannote/speaker-diarization-community-1"
DIARIZATION_REVISION = "3533c8cf8e369892e6b79ff1bf80f7b0286a54ee"


def present(root, asr_model) -> bool:
    return all(spec.dir(root).is_dir() for spec in specs(asr_model))


def fetch(root, wanted, *, on_file=None, on_pct=None, cancelled=None) -> None:
    """Download the models in wanted (ModelSpecs) that are missing under root.
    on_file(spec, filename) runs before each file; on_pct(0-100) reports
    that file's progress; cancelled() -> bool stops the download."""
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    for spec in wanted:
        final = spec.dir(root)
        if final.is_dir():
            continue
        # Kept across attempts: a file in it is verified, and a .part in it
        # continues where an interrupted download stopped.
        tmp = spec.partial(root)
        for filename, sha in spec.files:
            if (tmp / filename).is_file():
                continue
            if on_file:
                on_file(spec, filename)
            _fetch.download(spec.url(filename), tmp / filename, sha,
                            on_pct, cancelled)
        fsutil.move_into_place(tmp, final)
