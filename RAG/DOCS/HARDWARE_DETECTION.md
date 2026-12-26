# Hardware Detection — BYTE-SWARMY

Auto-rilevamento hardware per ottimizzare Worker paralleli, keep_alive modelli,
contesto (`num_ctx`) e parametri LLM (`num_thread`, `num_gpu`) su CPU **ARM /
Intel / AMD** e GPU **Apple / NVIDIA / AMD-ATI / Intel**, con fallback Linux
basato su `/proc/cpuinfo`, `lscpu` e `/sys/class/drm`.

## Architettura

```
Avvio byte-swarmy
       ↓
[CORE/hardware_detector.py] — detect()
       ↓
Rileva CPU (arch/vendor/modello/core fisici/thread per core)
Rileva GPU (Apple Metal, NVIDIA CUDA, AMD ROCm, Intel iGPU/Arc)
Fallback Linux senza tool proprietari: lscpu, /proc/cpuinfo, /sys/class/drm
       ↓
Deriva margini RAM/VRAM, strategia (STRATEGIES), placement,
num_thread (core fisici), num_gpu/keep_alive, tier e budget
       ↓
[CORE/context_budget.py] — usa i margini del profilo per num_ctx/KV cache
[CORE/ollama_client.py] — usa keep_alive e default num_thread/num_gpu
[tools/crea_agenti_op.py, tools/sync_modelfiles.py] — propagano il profilo
       ↓
[GUI/hardware_panel.py] — mostra profilo, CPU/GPU vendor/fonte e parametri LLM
```

## Profili e strategie supportati

| # | Hardware | RAM/VRAM | Strategia | Workers | Keep alive | Modelli in RAM |
|---|----------|----------|-----------|---------|------------|----------------|
| 1 | Apple M3/M4 Max | ≥32GB unified | `unified_parallel` | 4 | 600s | 4 |
| 2 | Apple M1/M2/M3 base | 16GB unified | `unified_light` | 2 | 300s | 2 |
| 3 | NVIDIA RTX 4090 | ≥20GB VRAM | `nvidia_dual` | 2 | 300s | 2 |
| 4 | NVIDIA RTX 3060/4060 | 8-20GB VRAM | `nvidia_cpu_split` | 2 | 60s | 2 |
| 5 | NVIDIA entry-level | 4-8GB VRAM e modello in VRAM | `nvidia_light` | 1 | 120s | 1 |
| 6 | AMD Radeon RX 7800+ | ≥16GB VRAM | `amd_dual` | 2 | 300s | 2 |
| 7 | AMD/ATI entry-level | 4-16GB VRAM e modello piccolo | `amd_light` | 1 | 120s | 1 |
| 8 | Solo CPU / Intel iGPU / fallback | any | `cpu_only` | 1 | 0s | 1 |

### Rilevamento CPU (ARM / Intel / AMD)

| Dato | Fonte primaria | Fallback |
|------|----------------|----------|
| Architettura (`x86_64`, `arm64`, `armv7l`, …) | `lscpu --json` | `/proc/cpuinfo`, `platform.machine()` |
| Vendor (`intel`, `amd`, `arm`, `apple`, …) | `lscpu` Vendor ID | `/proc/cpuinfo` (`vendor_id`/`CPU implementer`), modello/`platform.processor()` |
| Modello CPU | `lscpu` Model name | `/proc/cpuinfo`, chip Apple da `system_profiler` |
| Core fisici e thread/core | `lscpu` Core(s) per socket × Socket(s), Thread(s) per core | conteggio `core id`/`physical id` di `/proc/cpuinfo`, poi logici / thread-per-core |
| Core logici | `lscpu` CPU(s) | `/proc/cpuinfo`, `os.cpu_count()` |

`num_thread` viene derivato dai **core fisici** (non dai thread logici SMT),
con minimo 1: su Intel i7-7700HQ (4 core fisici, 8 logici) → `num_thread=4`.

### Rilevamento GPU e fallback Linux

| Vendor / backend | Fonte primaria | Fallback Linux |
|------------------|----------------|----------------|
| Apple Silicon (`apple_metal`) | `system_profiler` (macOS) | — |
| NVIDIA (`nvidia_cuda`) | `nvidia-smi` | `/sys/class/drm/card*/device` con PCI vendor `0x10de` |
| AMD/ATI (`amd_rocm`) | `rocm-smi` | `/sys/class/drm/card*/device` con PCI vendor `0x1002` e `mem_info_vram_total` |
| Intel iGPU/Arc (`intel_gpu`) | — | `/sys/class/drm/card*/device` con PCI vendor `0x8086` (visibilità; strategia conservativa CPU) |

Se NVIDIA è presente, una iGPU Intel secondaria (es. `card1` Intel + `card2`
NVIDIA) viene registrata in `profile.raw_data["secondary_gpus"]` e
`profile.raw_data["intel_gpu"]` senza sovrascrivere la GPU primaria. Se una GPU
NVIDIA/AMD viene vista via sysfs ma senza VRAM dedicata leggibile, il profilo
emette un warning e resta su `cpu_only` (conservativo).

## Parametri LLM derivati dal profilo

| Parametro | Come viene derivato | Chi lo usa |
|-----------|---------------------|------------|
| `num_thread` | core fisici CPU (fallback logici / thread-per-core, min 1) | `HardwareProfile`, `budget`, `ollama_client` (default), `sync_modelfiles` |
| `placement` | `unified` (Apple), `gpu` (dual/light), `gpu+cpu` (`nvidia_cpu_split`), `cpu` (CPU-only/Intel iGPU) | `HardwareProfile`, `budget`, GUI |
| `num_gpu` | `0` su CPU-only, `-1` (offload automatico) su GPU/unified | `HardwareProfile`, `budget`, `ollama_client` (default), Modelfile CPU-only |
| `ram_margin_gb` / `ram_runtime_factor` | derivati da piattaforma e memoria unificata (default Linux dedicato: 2.5 GB × 1.2; Windows: 3.5 GB × 1.2; unificata: 4.0 GB × 1.2) | `compute_capacity`, `context_budget` |
| `vram_margin_gb` / `vram_headroom_factor` | default dedicato 1.0 GB × 0.85; unificata 0.0 GB × 0.85 | `compute_capacity`, `context_budget`, selezione strategia |
| `num_ctx` | `context_budget.evaluate_context_fit` con architettura/pesi reali e margini del profilo | `crea_agenti_op.py`, `sync_modelfiles.py`, orchestratore |
| `keep_alive_sec` | tabella `STRATEGIES` (0/60/120/300/600) | `HardwareProfile`, `ollama_client` |

Priorità delle opzioni inviate a Ollama: **Modelfile > config.toml > default dal
profilo hardware**. I margini sono campi del profilo (`HardwareProfile` o dict),
quindi possono essere sovrascritti senza cambiare costanti globali.

## Strategie dettagliate

### `unified_parallel` — Apple Silicon ≥32GB
**Quando**: Mac M1/M2/M3/M4 Max o Ultra con 32GB+ memoria unificata.
**Comportamento**: 4 Worker paralleli, 4 modelli caricati simultaneamente in
RAM unificata (zero context switch), keep_alive 10 minuti.
**Vantaggio**: bandwidth 400 GB/s permette context switch istantanei (~100ms
vs 5s su PCIe).

### `unified_light` — Apple Silicon 16GB
**Quando**: Mac base (M1/M2/M3) con 16GB memoria unificata.
**Comportamento**: 2 Worker paralleli, 2 modelli simultanei, keep_alive 5 min.
**Limitazione**: RAM limitata non permette 4 modelli grandi simultanei.

### `nvidia_dual` — NVIDIA ≥20GB VRAM
**Quando**: RTX 4090 (24GB), RTX 5090 (32GB), A100 (40-80GB), H100 (80GB).
**Comportamento**: 2 Worker su GPU, 2 modelli su VRAM dedicata, keep_alive 5 min.
**Limitazione**: VRAM dedicata richiede copy via PCIe (~20 GB/s) ma una volta
caricati i modelli, l'inference è velocissimo.

### `nvidia_cpu_split` — NVIDIA 8-20GB VRAM
**Quando**: RTX 3060 (12GB), RTX 4060 (8GB), RTX 4070 (12GB).
**Comportamento**: 1 Worker su GPU + 1 Worker su CPU, keep_alive breve (60s).
**Strategia**: sfrutta GPU per inference veloce e CPU per task paralleli.

### `nvidia_light` — NVIDIA 4-8GB VRAM
**Quando**: GPU entry-level (es. GTX 1050 4GB) e modello configurato che entra
in VRAM utile (`vram_total_gb - vram_margin_gb`).
**Comportamento**: 1 Worker su GPU, 1 modello, keep_alive 120s.

### `amd_dual` — AMD/ATI ≥16GB VRAM
**Quando**: Radeon RX 7800 XT (16GB), RX 7900 XTX (24GB), Instinct MI250/MI300.
**Comportamento**: 2 Worker su GPU AMD, 2 modelli su VRAM, keep_alive 5 min.
**Requisito**: ROCm installato e `rocm-smi` disponibile nel PATH; in assenza di
ROCm il rilevamento usa il fallback sysfs (`0x1002`), con strategia limitata
dalla VRAM leggibile.

### `amd_light` — AMD/ATI 4-16GB VRAM
**Quando**: GPU AMD con 4-16GB VRAM e modello che entra in VRAM utile.
**Comportamento**: 1 Worker su GPU, 1 modello, keep_alive 120s.

### `cpu_only` — Solo CPU / Intel iGPU / fallback
**Quando**: nessuna GPU utilizzabile, GPU nota ma senza VRAM leggibile, Apple
con <16GB, oppure solo iGPU Intel.
**Comportamento**: 1 Worker, 1 modello alla volta, keep_alive 0 (scarica subito
per liberare RAM), `num_gpu=0` come default.
**Fallback**: è il default sicuro quando il rilevamento fallisce.

## File coinvolti

| File | Ruolo |
|------|-------|
| `CORE/hardware_detector.py` | Rilevamento CPU/GPU + strategia + parametri derivati (modulo principale) |
| `CORE/context_budget.py` | Fit `num_ctx` con architettura/pesi e margini del profilo |
| `CORE/ollama_client.py` | `keep_alive`, default `num_thread`/`num_gpu` da profilo; Modelfile/config hanno priorità |
| `CORE/ollama_modelfile.py` | Parse `PARAMETER` inclusi `num_thread` e `num_gpu` |
| `CORE/llm_tuner.py` | Override profili tuner isolati per istanza (copia di `PROFILES`) |
| `tools/crea_agenti_op.py` | `compute_ctx`/`build_plan` con profilo completo e margini reali |
| `tools/sync_modelfiles.py` | Modelfile con `num_thread` da core fisici e `num_gpu 0` su CPU-only |
| `GUI/settings_store.py` | `_detect_gpu` via profilo (Apple/NVIDIA/AMD, fallback sysfs) |
| `GUI/hardware_panel.py` | Pannello GUI "Hardware & Modelli" nella Plancia |
| `GUI/control_center.py` | Card "🖥️ Hardware & Modelli" nella Plancia |
| `CONFIG/config.toml` | Sezione `[hardware]` con mode=auto o override manuali |

## Configurazione

### Modalità auto (default, raccomandata)
```toml
[hardware]
mode = "auto"
```
byte-swarmy rileva l'hardware al boot e applica la strategia ottimale.

### Override manuale
```toml
[hardware]
mode = "manual"
worker_count = 2
keep_alive_sec = 300
strategy = "unified_light"
```
Utile per testing o per forzare una strategia specifica. Con
`keep_alive_sec = "auto"` (default) vale il valore derivato dal profilo
hardware/strategia (`STRATEGIES`); un intero esplicito (es. `300`, oppure `0`
per scaricare subito su CPU-only) vince sul profilo.

## API Python

```python
from CORE.hardware_detector import detect, get_profile, get_keep_alive_override

# Rileva una volta (cached)
profile = get_profile()
print(profile.gpu_type)             # "apple_metal" | "nvidia_cuda" | "amd_rocm" | "intel_gpu" | "none"
print(profile.gpu_vendor)           # "apple" | "nvidia" | "amd" | "intel" | "none"
print(profile.gpu_source)           # "system_profiler" | "nvidia-smi" | "rocm-smi" | "sysfs" | ""
print(profile.memory_unified)       # True per Apple Silicon
print(profile.cpu_vendor)           # "intel" | "amd" | "arm" | "apple" | ...
print(profile.cpu_arch)             # "x86_64" | "arm64" | "armv7l" | ...
print(profile.cpu_physical_cores)   # core fisici (senza SMT)
print(profile.cpu_threads_per_core) # thread per core
print(profile.num_thread)           # thread consigliati per Ollama
print(profile.placement)            # "cpu" | "gpu" | "unified" | "gpu+cpu"
print(profile.num_gpu)              # 0 = CPU-only, -1 = offload automatico
print(profile.ram_margin_gb, profile.vram_margin_gb)
print(profile.strategy)             # "unified_parallel" | ...
print(profile.worker_count)         # 1-4
print(profile.keep_alive_sec)       # 0-600
print(profile.summary)              # one-line summary

# Budget effettivo (tier + strategia + parametri derivati)
print(profile.budget)

# Forza refresh (es. dopo aver collegato GPU esterna)
profile = get_profile(force_refresh=True)

# Keep alive per ModelClient (tiene conto di config override)
keep_alive = get_keep_alive_override(config)
```

## CLI di test

```bash
# Rileva e mostra profilo
python -m CORE.hardware_detector

# Output JSON
python -m CORE.hardware_detector --json

# Mostra dati grezzi di rilevamento
python -m CORE.hardware_detector --verbose
```

## Test offline

Il modulo è coperto da test offline (mock di probe e file temporanei, nessuna
rete/LLM):

- `tests/test_hardware_generalization.py` — CPU ARM/Intel/AMD (`lscpu`,
  `/proc/cpuinfo`, fallback piattaforma), GPU NVIDIA/AMD-ATI/Intel con fallback
  sysfs, doppia GPU Intel+NVIDIA, margini, `num_thread`/`num_gpu`/`placement`,
  `context_budget` con margini, `ollama_client`, Modelfile, tuner isolato,
  `sync_modelfiles`, GUI.
- `tests/test_hardware_tiers.py`, `tests/test_hardware_strategy.py`,
  `tests/test_hardware_panel.py`, `tests/test_hardware_npu.py`,
  `tests/test_hardware_decision.py`.
- `tests/test_context_budget.py`, `tests/test_crea_agenti_op.py`.

Esempio di test con mock:
```python
from unittest.mock import patch, MagicMock
from CORE import hardware_detector as hd

with patch('platform.system', return_value='Darwin'), \
     patch('subprocess.run') as mock_run:
    mock_run.return_value = MagicMock(
        returncode=0,
        stdout='Chip: Apple M3 Max\nMemory: 64 GB\n',
        stderr='',
    )
    profile = hd.detect()
    assert profile.gpu_type == 'apple_metal'
    assert profile.strategy == 'unified_parallel'
    assert profile.worker_count == 4
```

## Estensioni future

1. **Distribuzione multi-GPU**: oltre alla registrazione delle GPU secondarie
   (es. Intel iGPU + NVIDIA), distribuire modelli su più VRAM (NVLink/multi-GPU)
2. **Apple Ultra**: rilevare M1/M2/M3 Ultra (2 chip, 800 GB/s bandwidth)
3. **Dynamic rebalancing**: monitorare RAM/VRAM in tempo reale e ridurre
   worker_count se la memoria si satura
4. **Ollama ps integration**: leggere `ollama ps` per vedere quali modelli sono
   già caricati e ottimizzare keep_alive di conseguenza
5. **User override GUI**: pannello per cambiare strategia senza editare config

## Troubleshooting

### "GPU type: none" ma ho una GPU
- **Apple**: assicurati che `system_profiler` sia nel PATH (default su macOS)
- **NVIDIA**: installa `nvidia-smi` (pacchetto `nvidia-utils` su Linux); senza
  `nvidia-smi` il fallback Linux legge `/sys/class/drm` (`0x10de`) ma la VRAM
  può non essere disponibile → strategia conservativa CPU
- **AMD/ATI**: installa ROCm (`rocm-smi` nel PATH) per VRAM/backend completo;
  senza ROCm il fallback Linux legge `/sys/class/drm` (`0x1002`) e
  `mem_info_vram_total`
- **Intel iGPU/Arc**: visibile in `/sys/class/drm` (`0x8086`) e nel profilo come
  `intel_gpu`, ma la strategia resta `cpu_only` (nessun offload garantito)

### Thermal Routing (M4 — Fase 8)
Il routing per complessità consulta lo stato termico prima di scegliere il modello heavy:
- Se CPU ≥ 75°C o GPU ≥ 80°C → l'heavy viene evitato, si resta sul base.
- Lezione della suite comparativa: il 4B muore di throttling (300s timeout), il 3B regge.
- Campione fresco da `state/timestral_history.json` (GUI, <120s) o lettura diretta `/sys` (CLI).
- Fail-open: se la lettura termica fallisce, l'heavy parte comunque.
- Configurabile: `[complexity_routing] thermal_guard = true/false`.

### Strategy sbagliata
Forza manualmente in `CONFIG/config.toml`:
```toml
[hardware]
mode = "manual"
strategy = "unified_parallel"  # o altra strategia valida
```

### Cambio hardware a runtime
Click su "🔄 Rileva hardware di nuovo" nel pannello GUI, oppure riavvia byte-swarmy.
Il rilevamento è cached nella sessione, ma `force_refresh=True` rilancia.
