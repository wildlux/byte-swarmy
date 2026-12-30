"""CORE/stt.py — trascrizione audio locale con fallback backend/CLI.

Ordine backend:
1. faster_whisper (se installato nel venv GUI)
2. Vosk (se modulo + modello locale presenti)
3. whisper.cpp CLI (whisper-cli + modello ggml locale, con conversione
   ffmpeg in WAV 16 kHz mono per supportare m4a/webm/ecc.)

Tutto gira in sottoprocesso/thread chiamante, senza shell e con timeout.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
import wave
from pathlib import Path

_TIMESTAMP_RE = re.compile(r"\[[^\]]*-->[^\]]*\]")


def _find_whisper_cli() -> str | None:
    env = os.environ.get("BYTESWARMY_WHISPER_CLI") or os.environ.get("WHISPER_CLI")
    if env and Path(env).is_file() and os.access(env, os.X_OK):
        return env
    found = shutil.which("whisper-cli")
    if found:
        return found
    home = Path.home()
    candidates = [
        home / ".prismalux" / "whisper.cpp" / "build" / "bin" / "whisper-cli",
        home / "whisper.cpp" / "build" / "bin" / "whisper-cli",
        Path("/usr/local/bin/whisper-cli"),
        Path("/usr/bin/whisper-cli"),
    ]
    for path in candidates:
        if path.is_file() and os.access(path, os.X_OK):
            return str(path)
    return None


def _find_whisper_model() -> str | None:
    env = (os.environ.get("BYTESWARMY_WHISPER_MODEL")
           or os.environ.get("WHISPER_MODEL"))
    if env and Path(env).is_file():
        return env
    home = Path.home()
    dirs = [
        home / ".prismalux" / "Frameworks" / "whisper" / "models",
        home / ".prismalux" / "whisper" / "models",
        home / ".cache" / "whisper",
        home / ".local" / "share" / "whisper.cpp" / "models",
        Path("/usr/share/whisper.cpp/models"),
    ]
    preferred = [
        "ggml-base.bin", "ggml-small.bin", "ggml-tiny.bin",
        "ggml-base.en.bin", "ggml-tiny.en.bin",
    ]
    for directory in dirs:
        for name in preferred:
            candidate = directory / name
            if candidate.is_file():
                return str(candidate)
    for directory in dirs:
        if directory.is_dir():
            for candidate in sorted(directory.glob("ggml-*.bin")):
                if candidate.is_file():
                    return str(candidate)
    return None


def _find_ffmpeg() -> str | None:
    env = os.environ.get("BYTESWARMY_FFMPEG")
    if env and Path(env).is_file() and os.access(env, os.X_OK):
        return env
    found = shutil.which("ffmpeg")
    if found:
        return found
    for path in ("/usr/bin/ffmpeg", "/usr/local/bin/ffmpeg"):
        candidate = Path(path)
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return path
    return None


def _ensure_wav(path: Path, tmpdir: str) -> Path:
    """Converte l'audio in WAV 16 kHz mono; usa l'originale se già wav senza ffmpeg."""
    ffmpeg = _find_ffmpeg()
    if ffmpeg:
        out = Path(tmpdir) / "audio.wav"
        cmd = [
            ffmpeg, "-y", "-v", "error", "-i", str(path),
            "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", str(out),
        ]
        try:
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError("ffmpeg timeout durante la conversione") from exc
        if res.returncode != 0 or not out.is_file():
            detail = (res.stderr or res.stdout or "").strip().splitlines()
            reason = detail[-1] if detail else f"exit {res.returncode}"
            raise RuntimeError(f"conversione audio fallita: {reason}")
        return out
    if path.suffix.lower() == ".wav":
        return path
    raise RuntimeError("ffmpeg non trovato per convertire l'audio")


def _clean_whisper_output(text: str) -> str:
    lines = []
    for line in (text or "").splitlines():
        cleaned = _TIMESTAMP_RE.sub("", line).strip()
        if cleaned:
            lines.append(cleaned)
    return " ".join(lines).strip()


def _try_faster_whisper(path: Path) -> str:
    from faster_whisper import WhisperModel
    model = WhisperModel("tiny", device="cpu", compute_type="int8")
    segments, _info = model.transcribe(str(path), beam_size=1)
    return " ".join((seg.text or "").strip() for seg in segments).strip()


def _try_vosk(path: Path) -> str:
    from vosk import Model, KaldiRecognizer
    model_env = os.environ.get("BYTESWARMY_VOSK_MODEL") or os.environ.get("VOSK_MODEL")
    model_path = Path(model_env) if model_env else Path.home() / ".cache" / "vosk" / "model"
    if not model_path.exists():
        raise RuntimeError("modello Vosk non trovato in ~/.cache/vosk/model")
    with tempfile.TemporaryDirectory(prefix="bswarm-stt-") as tmpdir:
        wav_path = _ensure_wav(path, tmpdir)
        wf = wave.open(str(wav_path), "rb")
        try:
            rec = KaldiRecognizer(Model(str(model_path)), wf.getframerate())
            parts = []
            while True:
                data = wf.readframes(4000)
                if len(data) == 0:
                    break
                if rec.AcceptWaveform(data):
                    parts.append(json.loads(rec.Result()).get("text", ""))
            parts.append(json.loads(rec.FinalResult()).get("text", ""))
        finally:
            wf.close()
    return " ".join(p for p in parts if p).strip()


def _try_whisper_cli(path: Path) -> str:
    cli = _find_whisper_cli()
    if not cli:
        raise RuntimeError("whisper-cli non trovato")
    model = _find_whisper_model()
    if not model:
        raise RuntimeError("modello whisper.cpp (ggml-*.bin) non trovato")
    with tempfile.TemporaryDirectory(prefix="bswarm-stt-") as tmpdir:
        wav_path = _ensure_wav(path, tmpdir)
        cmd = [cli, "-m", model, "-f", str(wav_path), "-l", "it", "-nt"]
        try:
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError("whisper-cli timeout") from exc
        if res.returncode != 0:
            detail = (res.stderr or res.stdout or "").strip().splitlines()
            reason = detail[-1] if detail else f"exit {res.returncode}"
            raise RuntimeError(f"whisper-cli fallito: {reason}")
        text = _clean_whisper_output(res.stdout or res.stderr or "")
    if not text:
        raise RuntimeError("whisper-cli non ha prodotto testo")
    return text


def transcribe_audio(path: str) -> str:
    """Trascrive un file audio usando il primo backend disponibile."""
    audio = Path(path)
    if not audio.is_file() or audio.stat().st_size == 0:
        raise RuntimeError("file audio mancante o vuoto")
    errors = []
    for name, backend in (
        ("faster_whisper", _try_faster_whisper),
        ("vosk", _try_vosk),
        ("whisper-cli", _try_whisper_cli),
    ):
        try:
            text = (backend(audio) or "").strip()
        except Exception as exc:
            errors.append(f"{name}: {exc}")
            continue
        if text:
            return text
        errors.append(f"{name}: testo vuoto")
    detail = " | ".join(errors)
    raise RuntimeError(
        "Nessun backend STT disponibile "
        "(installa faster_whisper nel venv, configura Vosk o whisper-cli): "
        + detail
    )
