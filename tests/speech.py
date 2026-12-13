"""Runs pytest in the speech environment first-run setup installed in
%LOCALAPPDATA%\\Transcribe (start .\\run.cmd and press Install first), for the
tests that need the speech runtime:

    .venv-build\\Scripts\\python.exe tests\\speech.py -q tests\\test_api_guard.py tests\\test_runner.py

pytest, pluggy and iniconfig come hash-checked from requirements-build.lock
into .speech-pytest\\, so the environment stays as setup made it. pytest's
other dependencies are pinned in requirements.lock; pip check proves they
agree.
"""
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend import firstrun  # noqa: E402

PYTEST = ROOT / ".speech-pytest"


def main(args) -> int:
    python = firstrun.Layout(firstrun.app_home(), ROOT).venv_python
    if not python.exists():
        sys.exit(f"{python} isn't installed: start .\\run.cmd and press Install.")
    if not (PYTEST / "pytest").is_dir():
        lock = (ROOT / "requirements-build.lock").read_text(encoding="utf-8")
        pins = re.findall(r"^(?:pytest|pluggy|iniconfig)==.*?(?=^\S|\Z)", lock,
                          re.M | re.S)
        if len(pins) != 3:
            sys.exit("expected pytest, pluggy and iniconfig in "
                     "requirements-build.lock")
        with tempfile.TemporaryDirectory() as tmp:
            req = Path(tmp) / "pytest.req"
            req.write_text("".join(pins), encoding="utf-8")
            subprocess.run([python, "-m", "pip", "install",
                            "--disable-pip-version-check", "--no-cache-dir",
                            "--require-hashes", "--no-deps",
                            "--only-binary", ":all:", "--target", PYTEST,
                            "-r", req], check=True)
    env = dict(os.environ, PYTHONPATH=str(PYTEST))
    subprocess.run([python, "-m", "pip", "check",
                    "--disable-pip-version-check"], env=env, check=True)
    return subprocess.run([python, "-m", "pytest", *args], cwd=ROOT,
                          env=env).returncode


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
