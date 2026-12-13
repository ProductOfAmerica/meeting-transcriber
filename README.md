<div align="center">

<img src="docs/readme/icon.svg" width="76" alt="">

# Transcribe

**Speaker-labeled transcripts of your Zoom meetings, made on your own GPU.**<br>
Ready to paste into an LLM. Your audio never leaves your PC.

<a href="https://github.com/ProductOfAmerica/meeting-transcriber/releases/latest"><b>Download for Windows</b></a>
&nbsp;·&nbsp; Windows 10 and 11 &nbsp;·&nbsp; NVIDIA GPU &nbsp;·&nbsp; Free and open source

<br>

<img src="docs/readme/transcribe.webp" width="640" alt="Transcribe opens a Zoom meeting, transcribes its four participants and copies the finished transcript">

</div>

## How it works

1. **Choose a recording.** Any recording in a Zoom meeting folder, or a single
   audio or video file.
2. **Transcribe.** Cohere Transcribe 2.0 (English) writes down every word on
   your GPU, and every line is labeled with its speaker. GTX 16 and RTX 20
   series GPUs use NVIDIA's Parakeet TDT 0.6B v2 instead.
3. **Copy.** The transcript is saved as a text file, and **Copy transcript**
   puts it on the clipboard, ready for your LLM.

Everything runs on your own PC and NVIDIA GPU: speech recognition through
PyTorch and ONNX Runtime, and speaker detection for mixed recordings with pyannote's
speaker-diarization-community-1.

## Get started

1. Download **Transcribe.exe** from the [latest release][release].
2. Run it. If Windows SmartScreen appears, choose **More info**, then
   **Run anyway** (the exe is not code-signed).
3. Click **Install**. Setup installs its runtime into
   `%LOCALAPPDATA%\Transcribe` in several minutes (about 7 on a fast
   connection), then transcribes a short test clip on your GPU.
4. Click **Choose a recording**, pick a file, and click **Transcribe**.

Transcripts are saved to `C:\Users\<you>\Transcripts` as
`<recording>.transcript.txt`. Transcribing the same recording again adds
`(2)`, `(3)` and so on instead of replacing it.

## Requirements

- **Windows 10 or 11**, 64-bit, with the Microsoft Edge WebView2 Runtime. It
  is built into Windows 11; if it is missing, Transcribe offers Microsoft's
  download page.
- **An NVIDIA GPU**, GTX 16 or RTX 20 series or newer, with at least 6 GB of
  memory and driver 525 or newer. There is no CPU mode, and 4 GB cards (such
  as the GTX 1650 or many laptop RTX 2050 and 3050 models) and GTX 10 series
  or older cards are not supported.
- **About 18 GB of free disk space** during setup, about 12 GB once installed.
- **An internet connection** for the first-time setup.
- **No administrator rights.** Everything installs into your user profile.

Before it offers to install, Transcribe checks the GPU, its driver and the
free disk space; if something is missing, it says what instead.

## Which recording to pick

**Best: a Zoom meeting with one audio track per participant.** Zoom's local
recording can save a separate audio file for each participant (an option in
Zoom's recording settings), and such a meeting folder has an `Audio Record`
subfolder. Pick any media file in the meeting folder, or a track inside
`Audio Record`: Transcribe finds all the tracks, transcribes each one, and
labels every line with the participant's name. No Hugging Face token is
needed.

**Also supported: one mixed recording.** Pick a single audio or video file
(`.m4a`, `.mp3`, `.wav`, `.mp4` and other common formats). Transcribe detects
who spoke when and labels the speakers `SPEAKER_00`, `SPEAKER_01`, and so on.
This needs a free Hugging Face token.

<details>
<summary><b>Hugging Face token (mixed recordings only)</b></summary>
<br>

The speaker-detection model is free but gated: its authors ask you to accept
their conditions with a Hugging Face account. When you pick a mixed recording,
the recording card walks you through it:

1. **Accept the model's terms** opens the model page. Sign in or create a free
   account, then accept.
2. **Create a read token** opens your Hugging Face token settings. Create a
   token of type Read.
3. Paste the token and click **Save**. Transcribe checks it with Hugging Face
   and stores it in Windows Credential Manager (as `Transcribe/huggingface`).
   It never shows the token again or writes it to its own files or logs.

**Change** replaces the saved token and **Forget the saved token** removes it.
Without a saved token, an `HF_TOKEN` environment variable is used instead.

</details>

<details>
<summary><b>Offline use</b></summary>
<br>

After setup, per-participant recordings work without internet access. A mixed
recording needs internet access the first time only, to download the speaker
model (32 MB) with your token.

</details>

<details>
<summary><b>Saving transcripts in another folder</b></summary>
<br>

Put `{"last_output_dir": "D:\\Transcripts"}` in
`%LOCALAPPDATA%\Transcribe\settings.json` and start Transcribe again.

</details>

<details>
<summary><b>Choosing the speech model</b></summary>
<br>

Transcribe uses Cohere Transcribe 2.0 on RTX 30 series GPUs and newer, and
NVIDIA's Parakeet TDT 0.6B v2 on GTX 16 and RTX 20 series GPUs, which can't
run Cohere Transcribe. To choose, put `{"asr_model": "parakeet-tdt-0.6b-v2"}`
or `{"asr_model": "cohere-transcribe-2.0"}` in
`%LOCALAPPDATA%\Transcribe\settings.json` and start Transcribe again. If the
model isn't downloaded yet, setup runs again to download it.

</details>

<details>
<summary><b>What gets installed, and uninstalling</b></summary>
<br>

Everything goes under `%LOCALAPPDATA%\Transcribe`:

- `runtime\`: a portable Python and ffmpeg
- `envs\`: the Python environment with the speech runtime (PyTorch,
  transformers, ONNX Runtime, pyannote), installed from `requirements.lock` with every package
  checked against its pinned hash
- `models\`: the speech models, checked against pinned hashes: Cohere
  Transcribe and Silero VAD (about 4 GB), or Parakeet and Silero VAD on GTX 16
  and RTX 20 series GPUs (about 2.3 GB)
- `hf\`: the speaker model, after the first mixed recording
- `code\` and `logs\`

Nothing is written next to the exe. A newer `Transcribe.exe` reuses the
environment unless its pinned packages changed, and old folders are removed
automatically.

To uninstall, delete `%LOCALAPPDATA%\Transcribe` and the exe. If you saved a
Hugging Face token, first remove it with **Forget the saved token**, or delete
`Transcribe/huggingface` under Windows Credentials in Credential Manager.

</details>

<details>
<summary><b>Troubleshooting</b></summary>
<br>

- **Setup fails.** The message names the cause when it can: no NVIDIA GPU, an
  unsupported GPU, an old driver, a full disk, a network error. Click
  **Try again**; downloads and installs that finished are skipped. The log is
  in `%LOCALAPPDATA%\Transcribe\logs\setup-*.log`.
- **A transcription fails.** Its log is in
  `%LOCALAPPDATA%\Transcribe\logs\run-*.log`.
- **The GPU runs out of memory.** Transcribe needs at least 6 GB of GPU
  memory. Close other programs that use the GPU, such as games or other AI
  tools, and try again.
- **Hugging Face refuses the speaker model.** Make sure the account that
  created the token accepted the model's terms, then use **Change** to paste
  the token again.
- **WebView2 is missing.** Transcribe offers Microsoft's WebView2 Runtime
  download page; install it, then start Transcribe again.
- **Start over.** Delete `%LOCALAPPDATA%\Transcribe` and run the exe again.

</details>

<details>
<summary><b>Build, run and test from source</b></summary>
<br>

**Build.** Needs Python 3.11 with the Windows `py` launcher (the python.org
installer includes it).

```powershell
git clone https://github.com/ProductOfAmerica/meeting-transcriber.git
cd meeting-transcriber
.\build.cmd
```

On first use, `build.cmd` creates `.venv-build\` from the hashed
`requirements-build.lock`. It then builds `Transcribe.exe` (also copied to the
repo root) and `dist\THIRD_PARTY_LICENSES.txt`. The exe installs its runtime
on first run, like a release build.

**Run from source.** For development. Needs the same Python, a supported GPU
and about 15 GB of disk space.

```powershell
.\run.cmd
```

The first run sets up two environments and downloads the pinned models and
ffmpeg into `models\` and `runtime\`, which takes several minutes; later runs
start right away. The window runs from `.venv-build\`, with the packages the
exe bundles. The speech engine runs from `venv\`, installed from
`requirements.lock` the way the exe's setup installs it. `run.cmd` rebuilds
`venv\` whenever `requirements.lock` changes, so don't install anything else
into it.

A source run keeps `settings.json`, `logs\`, `hf\` and
`transcribe-app-error.log` in the checkout instead of
`%LOCALAPPDATA%\Transcribe`. To see the app's console output, start it with
`.venv-build\Scripts\python.exe -m backend.bootstrap` instead.

**Tests.**

```powershell
.venv-build\Scripts\python.exe -m pytest -q
venv\Scripts\python.exe -m pytest -q tests\test_api_guard.py
```

The tests need no GPU. `tests\test_api_guard.py` checks the pinned speech
runtime's APIs, so it runs in `venv\` (once `run.cmd` has set it up) and is
skipped in `.venv-build\`. The tests point the app's settings, logs, `hf\` and
output folders at temporary folders, so they never touch a source run's files
or your `Transcripts` folder.

</details>

<details>
<summary><b>Maintainer notes</b></summary>
<br>

- `requirements.in` holds the runtime's top-level pins and compiles to the
  hashed `requirements.lock`; `requirements-build.in` holds the build and test
  tools and compiles to `requirements-build.lock`. Each lock starts with the
  `uv` command that produced it.
- `Transcribe.spec` classifies every package in the build lock as shipped or
  build-only and fails the build if build-only code would be bundled. It also
  writes `THIRD_PARTY_LICENSES.txt` and fails if any bundled file has no
  license attribution; license texts the packages do not include are in
  `licenses\`.
- Other pins: the portable Python, ffmpeg, and the GPU, driver and disk
  thresholds in `backend\firstrun.py`; the speech models and the speaker
  model's revision in `backend\models.py`.
- Every push builds and tests on GitHub Actions. To release, push a tag such
  as `v0.1.0`: the workflow creates a draft release with `Transcribe.exe` and
  `THIRD_PARTY_LICENSES.txt`. Run the draft's exe through a fresh install on a
  PC with an NVIDIA GPU, then publish it.

</details>

## License

MIT; see [`LICENSE`](LICENSE). Third-party notices are in
[`NOTICE.md`](NOTICE.md), and each release includes `THIRD_PARTY_LICENSES.txt`
for the components bundled in the exe.

[release]: https://github.com/ProductOfAmerica/meeting-transcriber/releases/latest
