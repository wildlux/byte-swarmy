# -*- coding: utf-8 -*-
"""Allineamento config runtime/tool ai modelli realmente configurati.

Test offline (zero LLM/rete):
- `CONFIG/tool_settings.json` deve puntare allo stesso modello di
  `[models.worker_coder]` e alla stessa finestra del Modelfile (non al
  vecchio `qwen3-8b-32k` non installato);
- `Orchestrator._resolve_actor_model` usa il modello esplicito di
  actors.json e, se manca, il default derivato dal peso (non un unico
  fallback fisso).
"""
from __future__ import annotations

import json
import os
import re
import sys
import tomllib
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _tool_settings() -> dict:
    return json.loads((ROOT / "CONFIG" / "tool_settings.json").read_text())


def test_tool_settings_allineato_a_worker_coder_e_modelfile():
    cfg = tomllib.loads((ROOT / "CONFIG" / "config.toml").read_text())
    wc = cfg["models"]["worker_coder"]
    ts = _tool_settings()
    raw = json.dumps(ts)
    assert "qwen3-8b-32k" not in raw

    providers = ts["modelProviders"]["openai"]
    assert len(providers) == 1
    entry = providers[0]
    assert entry["id"] == wc["name"]
    assert ts["model"]["name"] == wc["name"]

    modelfile = (
        ROOT / "ModelFiles" / "Modelfile-qwen25coder3b-16k"
    ).read_text()
    match = re.search(r"PARAMETER\s+num_ctx\s+(\d+)", modelfile)
    assert match, "num_ctx mancante nel Modelfile"
    assert entry["generationConfig"]["contextWindowSize"] == int(match.group(1))
    assert int(wc["num_ctx"]) <= entry["generationConfig"]["contextWindowSize"]
    assert (entry["generationConfig"]["samplingParams"]["max_tokens"]
            == int(wc["num_predict"]))


def test_resolve_actor_model_esplicito_da_actors_json(monkeypatch, tmp_path):
    from CORE.orchestrator import Orchestrator
    from GUI import actors_panel

    actors = tmp_path / "actors.json"
    actors.write_text(json.dumps({
        "llm": {"model": "modello-llm-test", "weight": "heavy"},
        "decision_model": {"model": "modello-decision-test",
                           "weight": "medium"},
        "timestral": {"weight": "heavy"},
    }))
    monkeypatch.setattr(actors_panel, "ACTORS_FILE", str(actors))
    orch = object.__new__(Orchestrator)

    assert orch._resolve_actor_model("llm") == "modello-llm-test"
    assert (orch._resolve_actor_model("decision_model")
            == "modello-decision-test")
    # Timestral non ha modello esplicito: resta light anche se heavy.
    assert orch._resolve_actor_model("timestral") == "qwen2.5:0.5b"


def test_resolve_actor_model_fallback_per_peso(monkeypatch, tmp_path):
    from CORE.constants import weight_default_model
    from CORE.orchestrator import Orchestrator
    from GUI import actors_panel

    actors = tmp_path / "actors.json"
    actors.write_text(json.dumps({
        "llm": {"model": "", "weight": "light"},
        "decision_model": {"model": "", "weight": "medium"},
    }))
    monkeypatch.setattr(actors_panel, "ACTORS_FILE", str(actors))
    orch = object.__new__(Orchestrator)

    assert (orch._resolve_actor_model("llm")
            == weight_default_model("llm", "light"))
    assert (orch._resolve_actor_model("decision_model")
            == weight_default_model("decision_model", "medium"))
