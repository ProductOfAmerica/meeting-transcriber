"""Cohere Transcribe models through transformers on torch, with CUDA."""
from __future__ import annotations

import gc
from pathlib import Path
from types import SimpleNamespace

from . import NoCuda, Unsupported


def _result(stamp) -> SimpleNamespace:
    """One waveform's words as tokens and start times. A word the aligner
    couldn't time (it lists them; none did in 3,418 segments of the test
    meetings) starts where the word before it ends."""
    unaligned = {u["index"]: u["text"] for u in stamp["unaligned_words"]}
    timed = iter(stamp["chunks"])
    tokens, starts, last = [], [], 0.0
    for i in range(len(stamp["chunks"]) + len(unaligned)):
        if i in unaligned:
            tokens.append(" " + unaligned[i])
            starts.append(last)
        else:
            chunk = next(timed)
            tokens.append(" " + chunk["text"])
            starts.append(float(chunk["timestamp"][0]))
            last = float(chunk["timestamp"][1])
    return SimpleNamespace(tokens=tokens, timestamps=starts)


class Engine:
    def __init__(self, model_dir: Path, language: str):
        import torch
        from transformers import AutoModelForSpeechSeq2Seq, AutoProcessor
        if not torch.cuda.is_available():
            raise NoCuda("PyTorch could not use CUDA")
        # The weights are bfloat16, which GPUs before compute capability 8.0
        # (RTX 30 series) only emulate.
        if not torch.cuda.is_bf16_supported(including_emulation=False):
            raise Unsupported(
                f"{torch.cuda.get_device_name(0)} can't run Cohere Transcribe, "
                "which needs an NVIDIA RTX 30 series GPU or newer.")
        self.language = language
        # A local folder: transformers reads it without the network.
        self.proc = AutoProcessor.from_pretrained(model_dir)
        self.model = AutoModelForSpeechSeq2Seq.from_pretrained(
            model_dir, dtype=torch.bfloat16).to("cuda").eval()

    def decode(self, waveforms) -> list:
        import torch
        waveforms = list(waveforms)
        inputs = self.proc.apply_transcription_request(
            waveforms, language=self.language, transcript_mode="verbatim").to(
                self.model.device, dtype=self.model.dtype)
        with torch.inference_mode():
            out = self.model.generate(**inputs, return_alignment_logits=True)
        # The processor splits audio over 35 s into chunks; the index joins
        # them back into one text per waveform.
        chunks = inputs["audio_chunk_index"]
        texts = self.proc.decode(out.sequences, skip_special_tokens=True,
                                 audio_chunk_index=chunks)
        stamps = self.proc.align_word_timestamps(
            texts, out.alignment_logits, inputs["attention_mask"],
            language=self.language, audio_chunk_index=chunks)
        if not len(texts) == len(stamps) == len(waveforms):
            raise RuntimeError(f"Cohere Transcribe gave {len(texts)} texts "
                               f"for {len(waveforms)} segments")
        return [_result(s) for s in stamps]

    def close(self) -> None:
        import torch
        self.model = self.proc = None
        gc.collect()
        torch.cuda.empty_cache()


def load(model_dir: Path, *, language: str) -> Engine:
    """language: the code the model is told the speech is in."""
    return Engine(model_dir, language)
