"""test_stt.py — trascrizione audio: fallback backend e aggancio GUI."""
from __future__ import annotations

import importlib.util
import os
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PyQt6.QtWidgets import QApplication, QLineEdit, QPushButton  # noqa: E402

import CORE.stt as stt  # noqa: E402
import GUI.stt_worker as stt_worker_mod  # noqa: E402
import GUI.chat_panel as chat_panel_mod  # noqa: E402
from GUI.cc_shell import ShellMixin  # noqa: E402
from GUI.chat_panel import ChatPanel  # noqa: E402


def test_clean_whisper_output_rimuove_timestamp():
    raw = (
        "[00:00:00.000 --> 00:00:04.640]   ciao mondo\n"
        "[00:00:04.640 --> 00:00:05.000] seconda riga\n"
    )
    assert stt._clean_whisper_output(raw) == "ciao mondo seconda riga"


def test_transcribe_audio_usa_fallback_whisper_cli(tmp_path, monkeypatch):
    audio = tmp_path / "voce.m4a"
    audio.write_bytes(b"audio-finto")
    monkeypatch.setattr(stt, "_try_faster_whisper",
                        lambda _p: (_ for _ in ()).throw(ImportError("no")))
    monkeypatch.setattr(stt, "_try_vosk",
                        lambda _p: (_ for _ in ()).throw(RuntimeError("no model")))
    monkeypatch.setattr(stt, "_try_whisper_cli",
                        lambda p: "  testo trascritto  ")
    assert stt.transcribe_audio(str(audio)) == "testo trascritto"


def test_transcribe_audio_errore_esplicito_se_assenti(tmp_path, monkeypatch):
    audio = tmp_path / "voce.m4a"
    audio.write_bytes(b"audio-finto")
    for name in ("_try_faster_whisper", "_try_vosk", "_try_whisper_cli"):
        monkeypatch.setattr(
            stt, name,
            lambda _p, n=name: (_ for _ in ()).throw(RuntimeError(n + " assente")))
    with pytest.raises(RuntimeError, match="Nessun backend STT disponibile") as exc:
        stt.transcribe_audio(str(audio))
    assert "whisper-cli" in str(exc.value)


def test_whisper_cli_costruisce_comando_e_legge_output(tmp_path, monkeypatch):
    audio = tmp_path / "voce.m4a"
    audio.write_bytes(b"audio-finto")
    seen = {}

    def fake_run(cmd, **kwargs):
        seen["cmd"] = cmd
        seen["kwargs"] = kwargs
        return SimpleNamespace(
            returncode=0,
            stdout="[00:00:00.000 --> 00:00:01.000]  buongiorno\n",
            stderr="",
        )

    monkeypatch.setattr(stt, "_find_whisper_cli", lambda: "/fake/whisper-cli")
    monkeypatch.setattr(stt, "_find_whisper_model", lambda: "/fake/ggml-base.bin")
    monkeypatch.setattr(stt, "_ensure_wav",
                        lambda p, tmpdir: Path(tmpdir) / "audio.wav")
    monkeypatch.setattr(stt.subprocess, "run", fake_run)

    assert stt._try_whisper_cli(audio) == "buongiorno"
    cmd = seen["cmd"]
    assert cmd[0] == "/fake/whisper-cli"
    assert cmd[1:4] == ["-m", "/fake/ggml-base.bin", "-f"]
    assert cmd[4].endswith("audio.wav")
    assert cmd[5:] == ["-l", "it", "-nt"]
    assert seen["kwargs"]["capture_output"] is True
    assert seen["kwargs"]["timeout"] == 180


class _FakeSignal:
    def __init__(self):
        self.slots = []

    def connect(self, slot):
        self.slots.append(slot)

    def emit(self, *args):
        for slot in list(self.slots):
            slot(*args)


class _FakeWorker:
    started = []

    def __init__(self, path):
        self.path = path
        self.done = _FakeSignal()
        self.error = _FakeSignal()
        self.finished = _FakeSignal()

    def start(self):
        self.started.append(self)

    def deleteLater(self):
        pass


class _DummyShell(ShellMixin):
    def __init__(self):
        self.cmd_input = QLineEdit()
        self.record_cmd_btn = QPushButton("🎙️")
        self.logs = []
        self.log_viewer = SimpleNamespace(append=self.logs.append)


def test_cc_shell_trascrizione_inserisce_nel_cmd_input(monkeypatch, qapp):
    _FakeWorker.started = []
    monkeypatch.setattr(stt_worker_mod, "TranscribeWorker", _FakeWorker)
    shell = _DummyShell()
    shell._start_cmd_transcription("/tmp/voce.m4a")
    assert len(_FakeWorker.started) == 1
    worker = _FakeWorker.started[0]
    assert worker.path == "/tmp/voce.m4a"
    assert not shell.record_cmd_btn.isEnabled()
    assert any("Trascrizione in corso" in line for line in shell.logs)

    worker.done.emit("  accendi le luci  ")
    assert shell.cmd_input.text() == "accendi le luci"
    assert shell.record_cmd_btn.isEnabled()
    assert any("Trascrizione inserita" in line for line in shell.logs)

    shell.record_cmd_btn.setEnabled(False)
    worker.error.emit("modello mancante")
    assert shell.record_cmd_btn.isEnabled()
    assert any("Trascrizione fallita: modello mancante" in line
               for line in shell.logs)


def test_chat_panel_on_transcribed_inserisce_nel_campo(monkeypatch, qapp):
    monkeypatch.setattr(ChatPanel, "_reload_models", lambda self: None)
    monkeypatch.setattr(ChatPanel, "_refresh_history_list", lambda self: None)
    monkeypatch.setattr(ChatPanel, "_load_bubble_actions_align",
                        lambda self: "right")
    monkeypatch.setattr(ChatPanel, "_fill_context_lists", lambda self: None)
    monkeypatch.setattr(ChatPanel, "_update_auto_previews", lambda self: None)
    monkeypatch.setattr(chat_panel_mod.chat_ctx, "load_auto_skill",
                        lambda: False)
    monkeypatch.setattr(chat_panel_mod.chat_ctx, "load_auto_tool",
                        lambda: False)
    panel = ChatPanel()
    try:
        panel._on_transcribed("  testo dettato  ")
        assert panel.input_field.text() == "testo dettato"
        panel._on_transcribe_error("backend assente")
        text = panel.output.document().toPlainText()
        assert "Trascrizione fallita: backend assente" in text
    finally:
        panel.deleteLater()
        QApplication.instance().processEvents()


def test_gui3_command_bar_trascrizione_inserisce_nel_cmd_input(qapp, monkeypatch):
    module_path = ROOT / "byte_swarmy_gui_3_original.py"
    spec = importlib.util.spec_from_file_location("bswarm_gui3_stt_test",
                                                   module_path)
    mod = importlib.util.module_from_spec(spec)
    old_cwd = os.getcwd()
    try:
        spec.loader.exec_module(mod)
    finally:
        os.chdir(old_cwd)

    _FakeWorker.started = []
    monkeypatch.setattr(stt_worker_mod, "TranscribeWorker", _FakeWorker)
    dummy = SimpleNamespace(
        cmd_input=QLineEdit(),
        record_cmd_btn=QPushButton("🎙️"),
        statuses=[],
    )
    dummy._status = dummy.statuses.append
    dummy._on_cmd_transcribed = (
        lambda text: mod.Main._on_cmd_transcribed(dummy, text))
    dummy._on_cmd_transcribe_error = (
        lambda err: mod.Main._on_cmd_transcribe_error(dummy, err))
    mod.Main._start_cmd_transcription(dummy, "/tmp/cmd.m4a")
    worker = _FakeWorker.started[0]
    assert not dummy.record_cmd_btn.isEnabled()
    worker.done.emit("comando vocale")
    assert dummy.cmd_input.text() == "comando vocale"
    assert dummy.record_cmd_btn.isEnabled()
    assert any("Trascrizione inserita" in s for s in dummy.statuses)
