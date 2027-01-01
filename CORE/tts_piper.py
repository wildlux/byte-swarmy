"""Piper TTS — Text-to-Speech with Italian and English voices.

Usage:
    from CORE.tts_piper import list_voices, speak

    # List available voices
    voices = list_voices()
    for v in voices:
        print(f"{v['name']}: {v['language']} {v['gender']}")

    # Synthesize text with a specific voice
    speak("Ciao mondo", voice_name="it-it-male")
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from piper_tts import PiperVoice

LOGGER = logging.getLogger("byte-swarmy.tts")

# ---------------------------------------------------------------------------
# Directory configuration
# ---------------------------------------------------------------------------

DEFAULT_VOICES_DIR = Path("models/piper")

# ---------------------------------------------------------------------------
# Voice discovery
# ---------------------------------------------------------------------------


def _voice_key(onnx_path: Path) -> Tuple[str, str, str]:
    """Return (language, gender, name) for a voice .onnx file.

    Expected layout:
        models/piper/it-it/it-it-male.onnx
        models/piper/it-it/it-it-male.onnx.json
        models/piper/en-us/en-us-female.onnx
        models/piper/en-us/en-us-female.onnx.json
    """
    path = Path(onnx_path)
    parent = path.parent.name  # e.g. "it-it", "en-us"
    stem = path.stem          # e.g. "it-it-male", "en-us-female"

    # Derive language from parent directory code
    # parent like "it-it" -> "it-IT", "en-us" -> "en-US"
    language = parent.upper()

    # Gender detection from stem suffix
    gender: str
    if stem.endswith("-male") or stem.endswith("-m"):
        gender = "male"
    elif stem.endswith("-female") or stem.endswith("-f"):
        gender = "female"
    else:
        gender = "unknown"

    # Human-readable name: strip language/code suffix
    name = stem.replace("-male", "").replace("-female", "").replace("-m", "").replace("-f", "")

    return language, gender, name


def list_voices(voices_dir: Path = DEFAULT_VOICES_DIR) -> List[Dict[str, str]]:
    """Scan ``voices_dir`` for Piper voice models and return a list of available voices.

    Each returned dict has keys:
        - ``name``: human-readable voice name (e.g. ``"Italian Male"``)
        - ``language``: language code (e.g. ``"it-IT"``)
        - ``gender``: ``"male"``, ``"female"`` or ``"unknown"``
        - ``model_path``: absolute path to the ``.onnx`` file
        - ``config_path``: absolute path to the ``.onnx.json`` file

    If no models are found, an empty list is returned (not an error).
    """
    voices: List[Dict[str, str]] = []

    if not voices_dir.exists():
        LOGGER.debug("Voices directory not found: %s", voices_dir)
        return voices

    # Search for all .onnx files recursively under voices_dir
    for onnx_path in voices_dir.rglob("*.onnx"):
        config_path = onnx_path.with_suffix(".onnx.json")
        if not config_path.exists():
            LOGGER.debug("Config missing for %s, skipping", onnx_path)
            continue

        language, gender, name = _voice_key(onnx_path)
        voices.append({
            "name": name,
            "language": language,
            "gender": gender,
            "model_path": str(onnx_path.resolve()),
            "config_path": str(config_path.resolve()),
        })

    # Sort: Italian first, then English, then alphabetical
    def sort_key(v: Dict[str, str]) -> Tuple[int, str, str]:
        lang = v["language"].lower()
        g = v["gender"].lower()
        n = v["name"].lower()
        # Priority: it > en > others
        prefix = 0 if lang.startswith("it") else (1 if lang.startswith("en") else 2)
        return (prefix, g, n)

    voices.sort(key=sort_key)
    return voices


# ---------------------------------------------------------------------------
# Synthesis
# ---------------------------------------------------------------------------

def speak(
    text: str,
    voice_name: str = "it-it-male",
    voices_dir: Path = DEFAULT_VOICES_DIR,
    output_path: Optional[Path] = None,
) -> list:
    """Synthesize ``text`` with the requested Piper voice.

    The function looks for ``.onnx`` + ``.onnx.json`` files under ``voices_dir``
    matching ``voice_name`` (which can be a full model path, or a simplified
    reference like ``"it-it-male"``).

    Parameters
    ----------
    text:
        Text to synthesize.
    voice_name:
        Voice identifier. Can be:
            - Full path suffix: ``"it-it-male"``, ``"en-us-female"``
            - Partial: any unique prefix that matches one voice.
    voices_dir:
        Directory containing Piper model sub-directories.
    output_path:
        If provided, write the resulting WAV to this path.
        If ``None``, returns ``AudioChunk`` iterable (can be saved with
        ``soundfile`` or played with ``ffplay``).

    Returns
    -------
    ``list[AudioChunk]`` or writes WAV to ``output_path``.
    """
    voices = list_voices(voices_dir)

    # --- resolve the target voice ---
    target: Optional[object] = None
    voice_display = voice_name

    # Exact match on model_path
    for v in voices:
        if v["model_path"] == voice_name:
            target = PiperVoice.load(v["model_path"], v["config_path"])
            voice_display = v["name"]
            break

    # Try prefix match on name
    if target is None:
        for v in voices:
            if voice_name in v["name"] or v["name"].startswith(voice_name):
                target = PiperVoice.load(v["model_path"], v["config_path"])
                voice_display = v["name"]
                break

    # Fallback: first available voice
    if target is None and voices:
        target = PiperVoice.load(voices[0]["model_path"], voices[0]["config_path"])
        voice_display = voices[0]["name"]
        LOGGER.warning(
            "Voice %r not found — using first available: %s",
            voice_name,
            voices[0]["name"],
        )

    if target is None:
        raise RuntimeError("No Piper voice models found. Place .onnx + .json files under models/piper/")

    # --- synthesize ---
    chunks: list = list(target.synthesize(text))

    # --- write output if requested ---
    if output_path is not None:
        import soundfile as sf

        sf.write(str(output_path), chunks)  # type: ignore[arg-type]
        LOGGER.info("Wrote TTS audio to %s", output_path)
    else:
        LOGGER.info("Synthesized %d audio chunk(s) with voice %s", len(chunks), voice_display)

    return chunks


# ---------------------------------------------------------------------------
# CLI entry point (optional)
# ---------------------------------------------------------------------------

def _cli() -> None:
    """Minimal CLI: `python -m CORE.tts_piper 'testo' 'it-it-male' -o output.wav"""  # noqa: E501
    import argparse

    parser = argparse.ArgumentParser(description="Piper TTS quick-synth")
    parser.add_argument("text", help="Text to synthesize")
    parser.add_argument(
        "voice", nargs="?", default="it-it-male", help="Voice name (default: it-it-male)"
    )
    parser.add_argument("-o", "--output", default=None, help="Output WAV path")
    args = parser.parse_args()

    chunks = speak(args.text, args.voice, output_path=Path(args.output) if args.output else None)
    if args.output:
        print(f"Audio scritto in {args.output}")
    else:
        print(f"Chunk generati: {len(chunks)}")


if __name__ == "__main__":
    _cli()
