"""Models onnx-asr loads (NVIDIA Parakeet among them), on ONNX Runtime with
CUDA."""
from __future__ import annotations

import importlib.util
import os
from pathlib import Path

from . import SAMPLE_RATE, NoCuda


def torch_lib() -> Path:
    spec = importlib.util.find_spec("torch")
    if spec is None or not spec.submodule_search_locations:
        raise NoCuda("PyTorch, which supplies the CUDA libraries, is missing "
                     "from the transcription environment")
    return Path(list(spec.submodule_search_locations)[0]) / "lib"


def ort_sessions(obj, _depth=0, _seen=None) -> list:
    """Every onnxruntime.InferenceSession reachable from an onnx-asr object."""
    import onnxruntime as ort
    seen = set() if _seen is None else _seen
    if id(obj) in seen or _depth > 5:
        return []
    seen.add(id(obj))
    if isinstance(obj, ort.InferenceSession):
        return [obj]
    if isinstance(obj, dict):
        children = list(obj.values())
    elif isinstance(obj, (list, tuple)):
        children = list(obj)
    elif hasattr(obj, "__dict__"):
        children = list(vars(obj).values())
    else:
        children = []
    found = []
    for child in children:
        found += ort_sessions(child, _depth + 1, seen)
    return found


class Engine:
    def __init__(self, model):
        self._model = model.with_timestamps()

    def decode(self, waveforms) -> list:
        return self._model.recognize(list(waveforms), sample_rate=SAMPLE_RATE)

    def close(self) -> None:
        self._model = None


def load(model_dir: Path, *, name: str) -> Engine:
    """name: the model's name in onnx-asr."""
    import onnxruntime as ort
    ort.set_default_logger_severity(3)   # warnings arrive as UTF-16 noise
    # CUDA and cuDNN come from torch's lib folder (see requirements.in).
    # preload_dlls loads the CUDA runtime and cuDNN; cuDNN later looks up
    # NVRTC (also in that folder) by name, so the folder goes on PATH too.
    lib = torch_lib()
    os.environ["PATH"] = str(lib) + os.pathsep + os.environ.get("PATH", "")
    ort.preload_dlls(directory=str(lib))
    import onnx_asr
    # onnx-asr loads an existing model folder without touching the network.
    model = onnx_asr.load_model(name, model_dir,
                                providers=["CUDAExecutionProvider"])
    sessions = ort_sessions(model)
    # ORT always appends the CPU provider; if CUDA failed to start it is
    # missing from the front of the list instead of raising.
    if not sessions or any(s.get_providers()[0] != "CUDAExecutionProvider"
                           for s in sessions):
        raise NoCuda("ONNX Runtime could not start CUDA")
    return Engine(model)
