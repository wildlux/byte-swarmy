"""
config_model.py — Configurazione tipizzata con dataclass.

Motivazione: oggi `config.toml` viene caricato come dizionario grezzo e passato
in giro come `config["ollama"]["host"]`, `config["paths"]["project_root"]`,
ecc. È facile sbagliare una chiave e ottenere `KeyError` in runtime.

Questo modulo fornisce:
  - Dataclass tipizzate per le sezioni di config più usate (ollama, paths,
    security, orchestrator, thermal, timing, routing, safety).
  - `load_typed_config(path)` — legge il TOML e popola le dataclass.
  - `to_dict()` su ogni dataclass per retrocompatibilità con il codice che
    aspetta ancora un dict.

Nessun modulo esistente è obbligato a migrare subito: il modulo serve come
fonte tipizzata per il nuovo codice e per la migrazione graduale.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from CORE.constants import OLLAMA_HOST, DEFAULT_NUM_CTX

log = logging.getLogger("byte-swarmy")

# Python 3.11+ ha tomllib, fallback a tomli
try:
    import tomllib  # type: ignore
except ImportError:  # pragma: no cover
    try:
        import tomli as tomllib  # type: ignore
    except ImportError:
        tomllib = None  # type: ignore


def _load_toml(path: Path) -> dict:
    if tomllib is None:
        raise RuntimeError("serve Python 3.11+ o `pip install tomli` per leggere TOML")
    with open(path, "rb") as f:
        return tomllib.load(f)


# ═══════════════════════════════════════════════════════════════════
# Dataclass per sezione
# ═══════════════════════════════════════════════════════════════════


@dataclass
class OllamaConfig:
    host: str = OLLAMA_HOST
    request_timeout: int = 300


@dataclass
class ModelConfig:
    name: str = ""
    provider: str = "ollama"
    base_url: str = ""
    temperature: float = 0.1
    top_p: float = 0.8
    top_k: int = 40
    repeat_penalty: float = 1.1
    repeat_last_n: int = 256
    num_ctx: int = 2048
    num_predict: int = 256
    seed: Optional[int] = None
    enabled: bool = True


@dataclass
class ModelsConfig:
    orchestrator: ModelConfig = field(default_factory=ModelConfig)
    planner: ModelConfig = field(default_factory=ModelConfig)
    worker_coder: ModelConfig = field(default_factory=ModelConfig)
    worker_general: ModelConfig = field(default_factory=ModelConfig)
    embedding: ModelConfig = field(default_factory=ModelConfig)
    extra: Dict[str, ModelConfig] = field(default_factory=dict)


@dataclass
class ThermalConfig:
    enabled: bool = True
    sample_interval: int = 30
    history_max: int = 2880
    temp_cold: float = 50.0
    temp_warm: float = 65.0
    temp_hot: float = 80.0
    temp_critical: float = 90.0
    gpu_temp_warm: float = 80.0
    gpu_temp_hot: float = 85.0
    gpu_temp_critical: float = 95.0
    cpu_pause_threshold: float = 0.95


@dataclass
class TimingConfig:
    orchestrator_tick: int = 30
    worker_tick: int = 60
    health_check: int = 300
    git_snapshot: int = 999999
    memory_compaction: int = 3600
    backup_complete: int = 86400
    model_unload_idle: int = 120


@dataclass
class SafetyConfig:
    sandbox_enabled: bool = True
    max_attempts: int = 10
    max_consecutive_failures: int = 3
    cooldown_after_failure: int = 120
    swap_threshold: float = 0.95
    disk_free_threshold: int = 1000000000
    max_log_size: int = 10000000
    heartbeat_timeout: int = 300
    max_tasks_per_agent_per_hour: int = 20
    memory_compaction_threshold: int = 50


@dataclass
class SecurityConfig:
    enabled: bool = True
    max_output_chars: int = 10000
    max_file_size_write: int = 2000000
    max_file_size_bytes: int = 50000000
    max_memory_mb: int = 1536


@dataclass
class RoutingConfig:
    confidence_threshold: float = 0.65
    max_files_per_task: int = 8
    max_file_size_readable: int = 50000
    timeout_bash: int = 30
    worker_coder_keywords: List[str] = field(default_factory=list)
    worker_general_keywords: List[str] = field(default_factory=list)


@dataclass
class OrchestratorConfig:
    """B1 (2026-11-22): parametri dell'orchestratore tipizzati.

    `best_of_n=1` mantiene il comportamento storico; valori >1 abilitano
    il gate-giudice deterministico (primo candidato che passa il gate).
    Il valore è clampato a 1..8 per evitare run LLM many-shot non voluti.
    """
    max_task_retries: int = 3
    retry_cooldown_sec: int = 30
    sticky_models: bool = True
    best_of_n: int = 1


@dataclass
class FastLaneConfig:
    """🆕 Cycle 64: corsia veloce (single-shot) per task con UN solo file target.

    Riusa il prompt del benchmark "naked" (quello che ha battuto il loop
    ReAct: 50% primo colpo in ~14s contro 12.5% in ~192s) invece del loop
    ReAct. Le difese deterministiche restano attive perché già dentro
    ToolSet.write_file (AST scanner, safe path, runtime verifier, rollback):
    il benchmark ha mostrato che costano poco, mentre gli strati LLM
    (ReAct multi-step, correction loop, audit) sono quelli che rallentano.
    Default conservativo enabled=False: la corsia esiste ma NON cambia il
    comportamento finché il benchmark di validazione non la conferma
    (regola "measure, don't add"). Attivazione: [fast_lane] enabled=true.
    """
    enabled: bool = False
    max_task_chars: int = 600      # oltre: probabile task multi-step
    max_tokens: int = 1500         # come il benchmark naked
    max_attempts: int = 2          # 1 colpo + 1 retry con l'errore specifico


@dataclass
class PathsConfig:
    project_root: str = "./project"
    state_dir: str = "./state"
    tasks_dir: str = "./tasks"
    logs_dir: str = "./logs"
    backups_dir: str = "./backups"
    git_dir: str = "./project"


@dataclass
class LoggingConfig:
    level: str = "DEBUG"
    file: str = "./logs/byte-swarmy.log"


@dataclass
class DecisionModelConfig:
    name: str = ""
    enabled: bool = False
    temperature: float = 0.1
    num_ctx: int = DEFAULT_NUM_CTX


@dataclass
class DecisionModelsConfig:
    active: str = ""
    extra: Dict[str, DecisionModelConfig] = field(default_factory=dict)


@dataclass
class GenericTaskPlannerConfig:
    enabled: bool = True
    max_subtasks: int = 8
    max_tokens: int = 1500
    system_prompt: str = ""


@dataclass
class HardwareConfig:
    mode: str = "auto"
    worker_count: Optional[int] = None
    keep_alive_sec: Optional[int] = None
    strategy: Optional[str] = None


@dataclass
class AuditGatesConfig:
    enabled: bool = False
    mode: str = "advisory"
    target: str = "auto"
    categories: List[str] = field(default_factory=list)


@dataclass
class SMLBestConfig:
    """Configurazione ottimizzata per modelli SML (Small Language Models, <= 7B).

    Valori determinati empiricamente tramite test su 20 modelli Ollama <= 7B.
    Modelli promossi: qwen2.5:1.5b, qwen2.5-coder:1.5b, phi3:mini, qwen3:1.7b,
    qwen2.5-coder:3b, llama3.2:latest, phi3:3.8b, granite4:1b, translategemma:4b,
    qwen2.5vl:3b, llama3.2:3b, codellama:7b.

    Regola FSM (Finite State Machine) nel system prompt:
    - TENERE la tabella degli stati piccola (3-5 stati, 3-4 transizioni)
    - Usare etichette semplici (S0, S1, S2)
    - Mettere la tabella PRIMA delle istruzioni nel system prompt
    """
    temperature: float = 0.1
    num_ctx: int = 2048
    num_predict: int = 512
    repeat_penalty: float = 1.15
    seed: int = 42
    modello_consigliato: str = "qwen2.5:1.5b"
    system_prompt_versione: str = "v3.1"
    fsm_max_stati: int = 5
    fsm_max_transizioni: int = 4

@dataclass
class GUISettingsConfig:
    """Preferenze GUI utente."""
    icon_text_position: str = "below"  # below | above | right | left | icons_only
    theme: str = "dark"                # dark | light
    zoom_level: int = 100              # percentuale 50-200
    font_size: int = 11                # dimensione font base


@dataclass
class LLMTunerConfig:
    fast: Dict[str, Any] = field(default_factory=dict)
    normal: Dict[str, Any] = field(default_factory=dict)
    slow: Dict[str, Any] = field(default_factory=dict)
    pause: Dict[str, Any] = field(default_factory=dict)


# ═══════════════════════════════════════════════════════════════════
# Config root
# ═══════════════════════════════════════════════════════════════════


@dataclass
class AppConfig:
    ollama: OllamaConfig = field(default_factory=OllamaConfig)
    models: ModelsConfig = field(default_factory=ModelsConfig)
    thermal: ThermalConfig = field(default_factory=ThermalConfig)
    timing: TimingConfig = field(default_factory=TimingConfig)
    safety: SafetyConfig = field(default_factory=SafetyConfig)
    security: SecurityConfig = field(default_factory=SecurityConfig)
    routing: RoutingConfig = field(default_factory=RoutingConfig)
    orchestrator: OrchestratorConfig = field(default_factory=OrchestratorConfig)
    fast_lane: FastLaneConfig = field(default_factory=FastLaneConfig)
    paths: PathsConfig = field(default_factory=PathsConfig)
    logging: LoggingConfig = field(default_factory=LoggingConfig)
    decision_models: DecisionModelsConfig = field(
        default_factory=DecisionModelsConfig
    )
    generic_task_planner: GenericTaskPlannerConfig = field(
        default_factory=GenericTaskPlannerConfig
    )
    hardware: HardwareConfig = field(default_factory=HardwareConfig)
    audit_gates: AuditGatesConfig = field(default_factory=AuditGatesConfig)
    llm_tuner: LLMTunerConfig = field(default_factory=LLMTunerConfig)
    sml_best: SMLBestConfig = field(default_factory=SMLBestConfig)
    gui: GUISettingsConfig = field(default_factory=GUISettingsConfig)
    raw: Dict[str, Any] = field(default_factory=dict)  # TOML grezzo per usi estesi


def _parse_model_config(sub: dict) -> ModelConfig:
    return ModelConfig(
        name=sub.get("name", ""),
        provider=str(sub.get("provider", "ollama") or "ollama"),
        base_url=str(sub.get("base_url", "") or ""),
        temperature=float(sub.get("temperature", 0.1)),
        top_p=float(sub.get("top_p", 0.8)),
        top_k=int(sub.get("top_k", 40)),
        repeat_penalty=float(sub.get("repeat_penalty", 1.1)),
        repeat_last_n=int(sub.get("repeat_last_n", 256)),
        num_ctx=int(sub.get("num_ctx", 2048)),
        num_predict=int(sub.get("num_predict", 256)),
        seed=sub.get("seed"),
        enabled=bool(sub.get("enabled", True)),
    )


def _parse_timing_section(ti: dict) -> TimingConfig:
    if not isinstance(ti, dict):
        ti = {}
    return TimingConfig(
        orchestrator_tick=int(ti.get("orchestrator_tick", 30)),
        worker_tick=int(ti.get("worker_tick", 60)),
        health_check=int(ti.get("health_check", 300)),
        git_snapshot=int(ti.get("git_snapshot", 999999)),
        memory_compaction=int(ti.get("memory_compaction", 3600)),
        backup_complete=int(ti.get("backup_complete", 86400)),
        model_unload_idle=int(ti.get("model_unload_idle", 120)),
    )


def _parse_safety_section(sa: dict) -> SafetyConfig:
    if not isinstance(sa, dict):
        sa = {}
    return SafetyConfig(
        sandbox_enabled=bool(sa.get("sandbox_enabled", True)),
        max_attempts=int(sa.get("max_attempts", 10)),
        max_consecutive_failures=int(sa.get("max_consecutive_failures", 3)),
        cooldown_after_failure=int(sa.get("cooldown_after_failure", 120)),
        swap_threshold=float(sa.get("swap_threshold", 0.95)),
        disk_free_threshold=int(sa.get("disk_free_threshold", 1000000000)),
        max_log_size=int(sa.get("max_log_size", 10000000)),
        heartbeat_timeout=int(sa.get("heartbeat_timeout", 300)),
        max_tasks_per_agent_per_hour=int(sa.get("max_tasks_per_agent_per_hour", 20)),
        memory_compaction_threshold=int(sa.get("memory_compaction_threshold", 50)),
    )


def _parse_security_section(se: dict) -> SecurityConfig:
    if not isinstance(se, dict):
        se = {}
    return SecurityConfig(
        enabled=bool(se.get("enabled", True)),
        max_output_chars=int(se.get("max_output_chars", 10000)),
        max_file_size_write=int(se.get("max_file_size_write", 2000000)),
        max_file_size_bytes=int(se.get("max_file_size_bytes", 50000000)),
        max_memory_mb=int(se.get("max_memory_mb", 1536)),
    )



def _parse_routing_section(ro: dict) -> RoutingConfig:
    if not isinstance(ro, dict):
        ro = {}
    dk = ro.get("direct_keywords", {}) if isinstance(ro.get("direct_keywords"), dict) else {}
    return RoutingConfig(
        confidence_threshold=float(ro.get("confidence_threshold", 0.65)),
        max_files_per_task=int(ro.get("max_files_per_task", 8)),
        max_file_size_readable=int(ro.get("max_file_size_readable", 50000)),
        timeout_bash=int(ro.get("timeout_bash", 30)),
        worker_coder_keywords=list(dk.get("worker_coder", [])),
        worker_general_keywords=list(dk.get("worker_general", [])),
    )


def _parse_orchestrator_section(oc: dict) -> OrchestratorConfig:
    if not isinstance(oc, dict):
        oc = {}
    return OrchestratorConfig(
        max_task_retries=int(oc.get("max_task_retries", 3)),
        retry_cooldown_sec=int(oc.get("retry_cooldown_sec", 30)),
        sticky_models=bool(oc.get("sticky_models", True)),
        best_of_n=min(8, max(1, int(oc.get("best_of_n", 1)))),
    )


def _parse_fast_lane_section(fl: dict) -> FastLaneConfig:
    if not isinstance(fl, dict):
        fl = {}
    return FastLaneConfig(
        enabled=bool(fl.get("enabled", False)),
        max_task_chars=int(fl.get("max_task_chars", 600)),
        max_tokens=int(fl.get("max_tokens", 1500)),
        max_attempts=int(fl.get("max_attempts", 2)),
    )


def _parse_paths_section(pa: dict) -> PathsConfig:
    if not isinstance(pa, dict):
        pa = {}
    return PathsConfig(
        project_root=str(pa.get("project_root", "./project")),
        state_dir=str(pa.get("state_dir", "./state")),
        tasks_dir=str(pa.get("tasks_dir", "./tasks")),
        logs_dir=str(pa.get("logs_dir", "./logs")),
        backups_dir=str(pa.get("backups_dir", "./backups")),
        git_dir=str(pa.get("git_dir", "./project")),
    )




def _parse_generic_task_planner_section(gp: dict) -> GenericTaskPlannerConfig:
    if not isinstance(gp, dict):
        gp = {}
    return GenericTaskPlannerConfig(
        enabled=bool(gp.get("enabled", True)),
        max_subtasks=int(gp.get("max_subtasks", 8)),
        max_tokens=int(gp.get("max_tokens", 1500)),
        system_prompt=str(gp.get("system_prompt", "")),
    )


def _parse_hardware_section(hw: dict) -> HardwareConfig:
    if not isinstance(hw, dict):
        hw = {}
    hw_keep_alive = hw.get("keep_alive_sec")
    if isinstance(hw_keep_alive, str) and hw_keep_alive.strip().lower() == "auto":
        hw_keep_alive = None
    return HardwareConfig(
        mode=str(hw.get("mode", "auto")),
        worker_count=hw.get("worker_count"),
        keep_alive_sec=hw_keep_alive,
        strategy=hw.get("strategy"),
    )
def _parse_decision_models_section(dm: dict) -> DecisionModelsConfig:
    if not isinstance(dm, dict):
        dm = {}
    dmc = DecisionModelsConfig(active=str(dm.get("active", "")))
    for key, sub in dm.items():
        if key == "active" or not isinstance(sub, dict):
            continue
        dmc.extra[key] = DecisionModelConfig(
            name=str(sub.get("name", "")),
            enabled=bool(sub.get("enabled", False)),
            temperature=float(sub.get("temperature", 0.1)),
            num_ctx=int(sub.get("num_ctx", DEFAULT_NUM_CTX)),
        )
    return dmc
def _parse_logging_section(lg: dict) -> LoggingConfig:
    if not isinstance(lg, dict):
        lg = {}
    return LoggingConfig(
        level=str(lg.get("level", "DEBUG")),
        file=str(lg.get("file", "./logs/byte-swarmy.log")),
    )
def _parse_thermal_section(th: dict) -> ThermalConfig:
    thresholds = th.get("thresholds", {}) if isinstance(th, dict) else {}
    if not isinstance(th, dict):
        th = {}
    if not isinstance(thresholds, dict):
        thresholds = {}
    return ThermalConfig(
        enabled=bool(th.get("enabled", True)),
        sample_interval=int(th.get("sample_interval", 30)),
        history_max=int(th.get("history_max", 2880)),
        temp_cold=float(thresholds.get("temp_cold", 50.0)),
        temp_warm=float(thresholds.get("temp_warm", 65.0)),
        temp_hot=float(thresholds.get("temp_hot", 80.0)),
        temp_critical=float(thresholds.get("temp_critical", 90.0)),
        gpu_temp_warm=float(thresholds.get("gpu_temp_warm", 80.0)),
        gpu_temp_hot=float(thresholds.get("gpu_temp_hot", 85.0)),
        gpu_temp_critical=float(thresholds.get("gpu_temp_critical", 95.0)),
        cpu_pause_threshold=float(thresholds.get("cpu_pause_threshold", 0.95)),
    )



def _parse_ollama_section(o: dict, default: OllamaConfig) -> OllamaConfig:
    if not isinstance(o, dict):
        return default
    return OllamaConfig(
        host=o.get("host", default.host),
        request_timeout=int(o.get("request_timeout", default.request_timeout)),
    )
def _parse_models_section(m: dict) -> ModelsConfig:
    models_cfg = ModelsConfig()
    for key in ("orchestrator", "planner", "worker_coder", "worker_general", "embedding"):
        sub = m.get(key, {})
        if not isinstance(sub, dict):
            sub = {}
        models_cfg.__dict__[key] = _parse_model_config(sub)
    # modelli extra non mappati
    for key, sub in m.items():
        if key not in ("orchestrator", "planner", "worker_coder", "worker_general", "embedding"):
            if isinstance(sub, dict):
                models_cfg.extra[key] = _parse_model_config(sub)
    return models_cfg



def _apply_typed_sections(config: AppConfig, get_section) -> None:
    """Popola le sezioni tipizzate principali (fail-open per sezione)."""
    config.ollama = _parse_ollama_section(get_section("ollama"), config.ollama)
    config.models = _parse_models_section(get_section("models"))
    config.thermal = _parse_thermal_section(get_section("thermal"))
    config.timing = _parse_timing_section(get_section("timing"))
    config.safety = _parse_safety_section(get_section("safety"))
    config.security = _parse_security_section(get_section("security"))
def load_typed_config(path: str | Path = "CONFIG/config.toml") -> AppConfig:
    """Carica ``config.toml`` e popola le dataclass tipizzate.

    Se il file non esiste o TOML non è disponibile, ritorna una
    ``AppConfig`` con tutti i default.
    """
    config = AppConfig()
    p = Path(path)
    if not p.exists():
        return config
    try:
        data = _load_toml(p)
    except Exception as e:
        log.warning("config_model: caricamento TOML fallito (%s): %s", p, e)
        return config

    config.raw = data

    def _get(section: str, default: dict = None) -> dict:
        return data.get(section, default or {})

    _apply_typed_sections(config, _get)

    # routing
    config.routing = _parse_routing_section(_get("routing"))
    # orchestrator
    config.orchestrator = _parse_orchestrator_section(_get("orchestrator") or {})
    # fast lane
    config.fast_lane = _parse_fast_lane_section(_get("fast_lane"))
    # paths
    config.paths = _parse_paths_section(_get("paths"))
    # logging
    config.logging = _parse_logging_section(_get("logging"))

    # decision_models
    config.decision_models = _parse_decision_models_section(_get("decision_models"))

    # generic_task_planner
    config.generic_task_planner = _parse_generic_task_planner_section(_get("generic_task_planner"))
    # hardware
    config.hardware = _parse_hardware_section(_get("hardware"))

    # audit_gates
    ag = _get("audit.gates") if isinstance(_get("audit.gates"), dict) else {}
    config.audit_gates = AuditGatesConfig(
        enabled=bool(ag.get("enabled", False)),
        mode=str(ag.get("mode", "advisory")),
        target=str(ag.get("target", "auto")),
        categories=list(ag.get("categories", [])),
    )

    # llm_tuner
    lt = _get("llm_tuner")
    config.llm_tuner = LLMTunerConfig(
        fast=dict(lt.get("fast", {})) if isinstance(lt, dict) else {},
        normal=dict(lt.get("normal", {})) if isinstance(lt, dict) else {},
        slow=dict(lt.get("slow", {})) if isinstance(lt, dict) else {},
        pause=dict(lt.get("pause", {})) if isinstance(lt, dict) else {},
    )

    # sml_best (valori ottimizzati per modelli <= 7B)
    sb = _get("sml_best")
    config.sml_best = SMLBestConfig(
        temperature=float(sb.get("temperature", SMLBestConfig.temperature)),
        num_ctx=int(sb.get("num_ctx", SMLBestConfig.num_ctx)),
        num_predict=int(sb.get("num_predict", SMLBestConfig.num_predict)),
        repeat_penalty=float(sb.get("repeat_penalty", SMLBestConfig.repeat_penalty)),
        seed=int(sb.get("seed", SMLBestConfig.seed)),
        modello_consigliato=str(sb.get("modello_consigliato", SMLBestConfig.modello_consigliato)),
        system_prompt_versione=str(sb.get("system_prompt_versione", SMLBestConfig.system_prompt_versione)),
        fsm_max_stati=int(sb.get("fsm_max_stati", SMLBestConfig.fsm_max_stati)),
        fsm_max_transizioni=int(sb.get("fsm_max_transizioni", SMLBestConfig.fsm_max_transizioni)),
    )

    # gui (preferenze interfaccia)
    g = _get("gui")
    config.gui = GUISettingsConfig(
        icon_text_position=str(g.get("icon_text_position", GUISettingsConfig.icon_text_position)),
        theme=str(g.get("theme", GUISettingsConfig.theme)),
        zoom_level=int(g.get("zoom_level", GUISettingsConfig.zoom_level)),
        font_size=int(g.get("font_size", GUISettingsConfig.font_size)),
    )

    return config


__all__ = [
    "AppConfig", "OllamaConfig", "ModelsConfig", "ModelConfig",
    "ThermalConfig", "TimingConfig", "SafetyConfig", "SecurityConfig",
    "RoutingConfig", "PathsConfig", "LoggingConfig",
    "DecisionModelsConfig", "DecisionModelConfig",
    "GenericTaskPlannerConfig", "HardwareConfig", "AuditGatesConfig",
    "LLMTunerConfig", "SMLBestConfig", "GUISettingsConfig", "load_typed_config",
]
