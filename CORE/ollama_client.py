"""
ollama_client.py — ModelClient class
Wrapper sull'API Ollama con rotation automatica dei modelli.
Un solo modello caricato in RAM alla volta (vincolo 4GB).
"""

from __future__ import annotations

import json
import logging

log = logging.getLogger("byte-swarmy")
import time
import urllib.request
import urllib.error
from pathlib import Path
from typing import Optional

from CORE.constants import DEFAULT_NUM_CTX
from CORE.context_governor import fit_prompt


class FirstTokenTimeout(RuntimeError):
    """🆕 F: il modello non ha emesso il primo token entro il watchdog
    ([ollama].first_token_timeout). Errore tipizzato: il chiamante può
    fare fallback su un modello più leggero invece di restare appeso
    fino al timeout pieno del modello (300-600s buttati)."""


class ModelClient:
    """
    Client Ollama con rotation esplicita.

    Vincoli:
    - Un solo modello "attivo" alla volta in RAM.
    - Prima di caricare un nuovo modello, scarica quello precedente (keep_alive=0).
    - Verifica che Ollama sia raggiungibile prima di ogni ciclo.
    """

    def __init__(self, config, logger):
        self.cfg = config
        self.log = logger
        from CORE.provider_adapter import validate_provider_url
        raw_host = config["ollama"]["host"].rstrip("/")
        allow_local = bool(config.get("ollama", {}).get("allow_local_http", True))
        allow_private = bool(config.get("ollama", {}).get("allow_private", False))
        self.host = validate_provider_url(raw_host, allow_local_http=allow_local, allow_private=allow_private)
        self.timeout = config["ollama"]["request_timeout"]
        # 🆕 F: watchdog del primo token (default 60s — deve essere maggiore
        # del load freddo, 8-15s su questa macchina). Copre i casi in cui
        # Ollama non risponde NULLA (model load appeso, prefill bloccato):
        # senza watchdog l'unica via d'uscita è il timeout pieno (300-600s).
        try:
            self.first_token_timeout = float(
                config["ollama"].get("first_token_timeout", 60))
        except (TypeError, ValueError):
            self.first_token_timeout = 60.0
        if self.first_token_timeout <= 0:
            self.first_token_timeout = 0.0  # watchdog disattivato
        self.models_cfg = config["models"]

        self.current_model: Optional[str] = None
        self.last_call_ts: float = 0
        self.llm_tuner = None  # 🆕 TimestralLLMTuner (set by orchestrator)
        self.last_options_used: dict = {}  # 🆕 ultima opzioni usate per model_key

    # ------------------------------------------------------------------
    # API pubblica
    # ------------------------------------------------------------------

    def call(self, model_key: str, prompt: str,
             system: Optional[str] = None,
             max_tokens: Optional[int] = None) -> str:
        """Chiama un modello identificato dalla sua chiave in config (es. 'orchestrator').
        Carica/scarica modelli in automatico per rispettare il vincolo di RAM.
        """
        if model_key not in self.models_cfg:
            raise KeyError(f"unknown model key: {model_key}")

        governed = fit_prompt(
            prompt, system or "", models=self, model_key=model_key,
            output_tokens=max_tokens or 0)
        if not governed.ok:
            raise RuntimeError(
                f"context budget exceeded: {governed.reason}")
        if governed.truncated:
            log.warning("prompt troncato dal Context Governor per %s", model_key)
        prompt, system = governed.prompt, governed.system

        model_cfg = self.models_cfg[model_key]
        model_name = model_cfg["name"]

        # 🆕 Timeout PER MODELLO: i modelli grandi (o le macchine lente)
        # possono superare il default [ollama].request_timeout — la suite
        # T8/T9/T10 col 4B ha bruciato 3 task su "LLM call failed: timed
        # out" a 300 s esatti.
        model_timeout = model_cfg.get("timeout", self.timeout)

        # MCE-4: provider OpenAI-compatible (LM Studio/vLLM/llama.cpp)
        provider = str(model_cfg.get("provider", "ollama") or "ollama").lower()
        if provider in ("openai-compatible", "openai_compatible", "openai"):
            from CORE.provider_adapter import call_openai_compatible
            import os
            base_url = str(model_cfg.get("base_url") or model_cfg.get("host") or "http://localhost:1234")
            api_key = str(model_cfg.get("api_key") or "")
            api_key_env = str(model_cfg.get("api_key_env") or "")
            if not api_key and api_key_env:
                api_key = os.environ.get(api_key_env, "")
            self.current_model = model_name
            self.last_call_ts = time.time()
            self.log.debug(f"calling openai-compatible {model_name} (key={model_key}), prompt_len={len(prompt)}")
            return call_openai_compatible(base_url, model_name, prompt, system=system or "",
                                          timeout=model_timeout, max_tokens=max_tokens or 256,
                                          api_key=api_key).strip()

        # Rotation: scarica il modello precedente se diverso
        if self.current_model is not None and self.current_model != model_name:
            self._unload(self.current_model)

        self.current_model = model_name
        self.last_call_ts = time.time()

        options = self._prepare_chat_options(model_key, model_cfg, max_tokens, None)
        payload = self._build_chat_payload(model_name, model_cfg, prompt, system, options, stream=False)

        self.log.debug(f"calling model {model_name} (key={model_key}), "
                       f"prompt_len={len(prompt)}")

        response = self._post("/api/chat", payload, timeout=model_timeout)
        content = response.get("message", {}).get("content", "").strip()
        self._save_call_metrics(model_key, model_name, response)
        return content

    def warmup(self, model_key: str) -> float:
        """🆕 A: pre-carica un modello in Ollama SENZA generare.

        Comportamento documentato dell'API: una richiesta a /api/generate
        senza prompt fa SOLO il load del modello. Usato all'avvio dell'
        orchestrator (config [hardware].warmup_model) per nascondere il
        load freddo (8-15s) al primo task. Rispetta
        [hardware].keep_alive_sec se impostato.

        Returns:
            secondi impiegati per il load.
        Raises:
            KeyError: chiave modello sconosciuta.
            RuntimeError: Ollama non raggiungibile.
        """
        if model_key not in self.models_cfg:
            raise KeyError(f"unknown model key: {model_key}")
        model_name = self.models_cfg[model_key]["name"]
        payload = {"model": model_name}
        ka = self._explicit_keep_alive()
        if ka is not None:
            payload["keep_alive"] = ka
        t0 = time.time()
        # Timeout di load: almeno 60s anche se request_timeout è basso
        self._post("/api/generate", payload, timeout=max(self.timeout, 60))
        self.current_model = model_name
        self.last_call_ts = time.time()
        elapsed = time.time() - t0
        self.log.info(f"warmup: {model_name} caricato in {elapsed:.1f}s")
        return elapsed

    def _save_call_metrics(self, model_key: str, model_name: str,
                           response: dict) -> None:
        """Estrae metriche dalla response Ollama e le salva su file.
        Ollama include nei campi finali: eval_count, eval_duration,
        prompt_eval_count, load_duration, total_duration.
        """
        try:
            import time as _time
            metrics = {
                "timestamp": _time.time(),
                "model": model_name,
                "model_key": model_key,
                "tokens_in": response.get("prompt_eval_count", 0),
                "tokens_out": response.get("eval_count", 0),
                "ttft_ms": (
                    response.get("load_duration", 0)
                    + response.get("prompt_eval_duration", 0)
                ) / 1e6,
                "total_ms": response.get("total_duration", 0) / 1e6,
                "tokens_per_sec": 0.0,
                "context_used": 0,
            }
            eval_dur_s = response.get("eval_duration", 0) / 1e9
            if eval_dur_s > 0 and metrics["tokens_out"] > 0:
                metrics["tokens_per_sec"] = round(
                    metrics["tokens_out"] / eval_dur_s, 1
                )
            metrics["context_used"] = (
                metrics["tokens_in"] + metrics["tokens_out"]
            )
            mfile = Path("state/last_metrics.json")
            mfile.parent.mkdir(parents=True, exist_ok=True)
            mfile.write_text(json.dumps(metrics, indent=2))
        except Exception as e:
            self.log.debug(f"metrics save failed: {e}")



    def _prepare_chat_options(self, model_key: str, model_cfg: dict, max_tokens, options_override):
        options = self._get_tuned_options(model_key, model_cfg, max_tokens)
        if options_override:
            options.update(options_override)
        # 🆕 Salva le opzioni usate per il rollback "last good config"
        self.last_options_used[model_key] = dict(options)
        return options

    def _build_chat_payload(self, model_name: str, model_cfg: dict, prompt: str,
                            system, options: dict, stream: bool) -> dict:
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        payload = {
            "model": model_name,
            "messages": messages,
            "options": options,
            "stream": bool(stream),
        }
        _think = model_cfg.get("think")
        if _think is not None:
            payload["think"] = bool(_think)
        ka = self._explicit_keep_alive()
        if ka is not None:
            payload["keep_alive"] = ka
        return payload
    def call_streaming(self, model_key: str, prompt: str,
                       system: Optional[str] = None,
                       max_tokens: Optional[int] = None,
                       options_override: Optional[dict] = None):
        """Chiama un modello in streaming mode. Yielda token per token.

        Usage:
            for token in client.call_streaming("worker_coder", prompt, system):
                print(token, end="", flush=True)

        Args:
            options_override: dizionario di opzioni (temperature, seed,
                repeat_penalty, ...) che sovrascrive quelle calcolate
                dinamicamente per questa singola chiamata. Utile per il
                fallback su loop (nuovo seed, temperatura più alta,
                penalità maggiore).
        """
        if model_key not in self.models_cfg:
            raise KeyError(f"unknown model key: {model_key}")

        governed = fit_prompt(
            prompt, system or "", models=self, model_key=model_key,
            output_tokens=max_tokens or 0)
        if not governed.ok:
            raise RuntimeError(
                f"context budget exceeded: {governed.reason}")
        if governed.truncated:
            log.warning("prompt streaming troncato dal Context Governor per %s",
                        model_key)
        prompt, system = governed.prompt, governed.system

        model_cfg = self.models_cfg[model_key]
        model_name = model_cfg["name"]

        # 🆕 Timeout per modello (vedi call()): override da [models.*]
        model_timeout = model_cfg.get("timeout", self.timeout)

        # MCE-4: provider OpenAI-compatible (no streaming nativo, risposta unica)
        provider = str(model_cfg.get("provider", "ollama") or "ollama").lower()
        if provider in ("openai-compatible", "openai_compatible", "openai"):
            from CORE.provider_adapter import call_openai_compatible
            import os
            base_url = str(model_cfg.get("base_url") or model_cfg.get("host") or "http://localhost:1234")
            api_key = str(model_cfg.get("api_key") or "")
            api_key_env = str(model_cfg.get("api_key_env") or "")
            if not api_key and api_key_env:
                api_key = os.environ.get(api_key_env, "")
            self.current_model = model_name
            self.last_call_ts = time.time()
            self.log.debug(f"calling openai-compatible(stream-fallback) {model_name} (key={model_key})")
            text = call_openai_compatible(base_url, model_name, prompt, system=system or "",
                                          timeout=model_timeout, max_tokens=max_tokens or 256,
                                          api_key=api_key).strip()
            if text:
                yield text
            return

        # Rotation: scarica modello precedente se diverso
        if self.current_model is not None and self.current_model != model_name:
            self._unload(self.current_model)
        self.current_model = model_name
        self.last_call_ts = time.time()

        options = self._prepare_chat_options(model_key, model_cfg, max_tokens, options_override)
        payload = self._build_chat_payload(model_name, model_cfg, prompt, system, options, stream=True)

        self.log.debug(f"streaming model {model_name} (key={model_key}), "
                       f"prompt_len={len(prompt)}")

        # Streaming HTTP request
        import urllib.request
        url = f"{self.host}/api/chat"
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            url, data=data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        full_response = []
        metrics_data = {
            "model": model_name, "model_key": model_key,
            "tokens_in": 0, "tokens_out": 0,
            "tokens_per_sec": 0.0, "context_used": 0,
        }
        start_time = time.time()
        first_token_time = None
        # 🆕 F: deadline del watchdog primo token (se disattivato, 0 → mai)
        first_token_deadline = (start_time + self.first_token_timeout
                                if self.first_token_timeout > 0 else 0.0)

        try:
            # 🆕 F: urlopen col timeout del WATCHDOG, non quello pieno del
            # modello — se Ollama non emette nulla entro N secondi (model
            # load appeso, prefill bloccato, GPU thrashing) abortiamo con
            # errore tipizzato invece di restare appesi per 300-600s.
            # Dopo il primo token il timeout pieno viene ripristinato sul
            # socket (_restore_sock_timeout).
            resp_ctx = urllib.request.urlopen(
                req, timeout=self.first_token_timeout or model_timeout)
            with resp_ctx as resp:
                for line in resp:
                    if not line.strip():
                        continue
                    # 🆕 F: watchdog anche a stream aperto (headers arrivati
                    # ma body muta oltre la deadline)
                    if first_token_deadline and first_token_time is None \
                            and time.time() > first_token_deadline:
                        raise FirstTokenTimeout(
                            f"{model_name}: nessun token entro "
                            f"{self.first_token_timeout:.0f}s")
                    try:
                        chunk = json.loads(line.decode("utf-8"))
                    except json.JSONDecodeError:
                        continue

                    # Estrai token
                    if "message" in chunk and "content" in chunk["message"]:
                        token = chunk["message"]["content"]
                        if token:
                            if first_token_time is None:
                                first_token_time = time.time()
                                # 🆕 F: primo token arrivato → ripristina
                                # il timeout pieno del modello per il resto
                                # dello stream (la generazione legittima
                                # NON deve essere limitata dal watchdog).
                                self._restore_sock_timeout(resp, model_timeout)
                            full_response.append(token)
                            metrics_data["tokens_out"] += 1
                            yield token

                    # Fine stream: salva metriche
                    if chunk.get("done", False):
                        eval_count = chunk.get("eval_count", metrics_data["tokens_out"])
                        eval_dur = chunk.get("eval_duration", 0) / 1e9
                        prompt_eval_count = chunk.get("prompt_eval_count", 0)
                        metrics_data["tokens_in"] = prompt_eval_count
                        metrics_data["tokens_out"] = eval_count
                        metrics_data["context_used"] = prompt_eval_count + eval_count
                        if eval_dur > 0 and eval_count > 0:
                            metrics_data["tokens_per_sec"] = round(eval_count / eval_dur, 1)
                        break
        except (TimeoutError, urllib.error.URLError) as e:
            # 🆕 F: timeout PRIMA del primo token = watchdog scattato
            # (socket.timeout è TimeoutError da Python 3.10); URLError con
            # reason di timeout copre il caso connect/read wrappato.
            # A stream già iniziato è il timeout classico → riusa il path
            # generico qui sotto.
            reason = getattr(e, "reason", e)
            if first_token_time is None and isinstance(reason, TimeoutError):
                diag = self._ollama_error_diagnostics(e)
                if diag:
                    self.log.warning(f"ollama diag: {diag}")
                self.log.error(
                    f"watchdog primo token: {model_name} muta da "
                    f"{self.first_token_timeout:.0f}s — abort (fallback possibile)")
                raise FirstTokenTimeout(
                    f"{model_name}: nessun token entro "
                    f"{self.first_token_timeout:.0f}s" + (f" | diag: {diag}" if diag else "")) from e
            diag = self._ollama_error_diagnostics(e)
            if diag:
                self.log.warning(f"ollama diag: {diag}")
            self.log.error(f"streaming failed: {e}" + (f" | diag: {diag}" if diag else ""))
            raise
        except Exception as e:
            diag = self._ollama_error_diagnostics(e)
            if diag:
                self.log.warning(f"ollama diag: {diag}")
            self.log.error(f"streaming failed: {e}" + (f" | diag: {diag}" if diag else ""))
            raise

        # Salva metriche (come call normale)
        self._save_streaming_metrics(model_key, model_name, metrics_data,
                                     start_time, first_token_time)

    @staticmethod
    def _restore_sock_timeout(resp, timeout: float) -> None:
        """🆕 F: ripristina il timeout pieno sul socket HTTP dopo il watchdog
        del primo token (l'urlopen era limitato al solo primo byte).

        Se il socket non è raggiungibile (client HTTP diverso), resta il
        timeout del watchdog: fail-safe — un'assenza di chunk oltre la
        deadline abortisce, mai un hang silenzioso.
        """
        try:
            resp.fp.raw._sock.settimeout(timeout)
        except Exception as e:
            log.debug("ollama: ripristino socket timeout fallito (fail-safe): %s", e)

    def _save_streaming_metrics(self, model_key, model_name, metrics,
                                start_time, first_token_time):
        """Salva metriche streaming su state/last_metrics.json."""
        try:
            metrics["timestamp"] = time.time()
            metrics["ttft_ms"] = (
                (first_token_time - start_time) * 1000 if first_token_time else 0
            )
            metrics["total_ms"] = (time.time() - start_time) * 1000
            metrics["model"] = model_name
            metrics["model_key"] = model_key

            mfile = Path("state/last_metrics.json")
            mfile.parent.mkdir(parents=True, exist_ok=True)
            mfile.write_text(json.dumps(metrics, indent=2))
        except Exception as e:
            self.log.debug(f"streaming metrics save failed: {e}")



    def _hardware_llm_defaults(self) -> dict:
        """Parametri LLM derivati dal profilo hardware (fail-open).

        - ``num_thread``: core fisici (non SMT) per architettura CPU.
        - ``num_gpu``: 0 su CPU-only, -1 (auto) su GPU/unified.
        Sono default: Modelfile e config.toml hanno priorità.
        """
        try:
            from CORE import hardware_detector as hd
            profile = hd.get_profile()
            out: dict = {}
            nt = getattr(profile, "num_thread", 0) or 0
            if not nt:
                nt = hd.recommended_num_threads(profile)
            if nt:
                out["num_thread"] = int(nt)
            placement = getattr(profile, "placement", "") or ""
            if not placement:
                placement = hd.placement_for_strategy(
                    getattr(profile, "strategy", "cpu_only"))
            raw_ng = getattr(profile, "num_gpu", None)
            if raw_ng is None:
                raw_ng = 0 if placement == "cpu" else -1
            out["num_gpu"] = int(raw_ng)
            return out
        except Exception:
            return {}


    def _load_modelfile_params(self, model_name: str) -> dict:
        if not model_name:
            return {}
        try:
            from CORE.ollama_modelfile import get_modelfile_params
            return get_modelfile_params(model_name) or {}
        except Exception:
            return {}
    def _get_tuned_options(self, model_key: str, model_cfg: dict,
                            max_tokens: Optional[int] = None) -> dict:
        """Build options dict, applying TimestralLLMTuner if available.

        The tuner overrides: temperature, top_p, top_k, num_predict, num_ctx,
        repeat_penalty, repeat_last_n — based on current thermal state.

        🆕 Punto di partenza fisso: i PARAMETER effettivi del Modelfile di
        Ollama (se disponibili) hanno priorità sui valori di config.toml.
        L'ottimizzatore può esplorare solo in un intorno limitato attorno a
        questi valori ufficiali.
        """
        # 1) Leggi i PARAMETER effettivi dal Modelfile di Ollama
        model_name = model_cfg.get("name", "")
        modelfile_params = self._load_modelfile_params(model_name)

        options = self._build_base_options(model_cfg, modelfile_params, max_tokens)

        options = self._apply_tuner_options(options, model_key, max_tokens)
        return self._clamp_options(options, model_key)



    def _build_base_options(self, model_cfg: dict, modelfile_params: dict,
                            max_tokens: Optional[int] = None) -> dict:
        # 2) Base di partenza: Modelfile > config.toml > default
        def _pick(key, default=None):
            if key in modelfile_params and modelfile_params[key] is not None:
                return modelfile_params[key]
            if key in model_cfg and model_cfg[key] is not None:
                return model_cfg[key]
            return default

        options = {
            "temperature": _pick("temperature", 0.1),
            "top_p": _pick("top_p", 0.8),
            "top_k": _pick("top_k", 40),
            "repeat_penalty": _pick("repeat_penalty", 1.1),
            "repeat_last_n": _pick("repeat_last_n", 256),
            "num_ctx": _pick("num_ctx", DEFAULT_NUM_CTX),
            "num_predict": max_tokens or _pick("num_predict", 256),
        }
        if "seed" in model_cfg and model_cfg["seed"] is not None:
            options["seed"] = model_cfg["seed"]
        elif "seed" in modelfile_params and modelfile_params["seed"] is not None:
            options["seed"] = modelfile_params["seed"]

        # 🆕 Cycle 66: num_thread passthrough (controllo del calore nei
        # benchmark su hardware senza headroom: meno thread = meno calore).
        # Il tuner NON lo tocca: è un vincolo fisico, non un parametro
        # di esplorazione. Fallback: core fisici dal profilo hardware.
        hw_defaults = self._hardware_llm_defaults()
        nt = _pick("num_thread", hw_defaults.get("num_thread"))
        if nt is not None:
            options["num_thread"] = int(nt)
        # num_gpu: 0 forza CPU, -1 offload automatico. Priorità a
        # Modelfile/config; altrimenti placement derivato dal profilo.
        ng = _pick("num_gpu", hw_defaults.get("num_gpu"))
        if ng is not None:
            options["num_gpu"] = int(ng)
        return options
    def _apply_tuner_options(self, options: dict, model_key: str, max_tokens) -> dict:
        # 🆕 Apply TimestralLLMTuner if available
        if hasattr(self, "llm_tuner") and self.llm_tuner:
            try:
                tuned = self.llm_tuner.get_params(model_key)
                # Override with tuned values (except num_predict if max_tokens was explicit)
                for key in ("temperature", "top_p", "top_k", "num_ctx",
                            "repeat_penalty", "repeat_last_n"):
                    if key in tuned:
                        options[key] = tuned[key]
                # num_predict: use explicit max_tokens if provided, else tuned
                if max_tokens is None:
                    options["num_predict"] = tuned.get("num_predict", options["num_predict"])
            except Exception as e:
                self.log.debug(f"llm_tuner failed (using static config): {e}")
        return options

    def _clamp_int_option(self, value, lo: int, hi: int, default):
        try:
            return max(lo, min(hi, int(value)))
        except (TypeError, ValueError):
            return default
    def _clamp_options(self, options: dict, model_key: str = "") -> dict:
        """Applica clamp di sicurezza alle opzioni del modello.

        Non lasciare mai uscire dall'ottimizzatore:
          - repeat_penalty >= 1.05 (sotto 1.05 il modello tende a ripetere)
          - temperatura > 0 per modelli piccoli (temperatura 0 è deterministica
            ma può incollare il modello su un singolo token in loop)
        I valori sono punti di partenza sicuri; l'ottimizzatore può esplorare
        solo in un intorno limitato.
        """
        clamped = dict(options)
        # Clamp repeat_penalty: minimo 1.05
        if "repeat_penalty" in clamped:
            try:
                clamped["repeat_penalty"] = max(1.05, float(clamped["repeat_penalty"]))
            except (TypeError, ValueError):
                clamped["repeat_penalty"] = 1.15
        # Clamp temperatura: mai 0 per modelli piccoli (Qwen 1.5B/3B)
        if "temperature" in clamped:
            try:
                t = float(clamped["temperature"])
                if t <= 0:
                    t = 0.1
                clamped["temperature"] = max(0.05, min(1.0, t))
            except (TypeError, ValueError):
                clamped["temperature"] = 0.1
        # repeat_last_n sempre attivo e in range sicuro [64, 256]
        if "repeat_last_n" in clamped:
            v = self._clamp_int_option(clamped.get("repeat_last_n"), 64, 256, 256)
            clamped["repeat_last_n"] = 256 if v is None else v
        # num_predict sempre finito
        if "num_predict" in clamped:
            v = self._clamp_int_option(clamped.get("num_predict"), 32, 4096, 512)
            clamped["num_predict"] = 512 if v is None else v
        # num_thread/num_gpu: range fisici validi per Ollama.
        if "num_thread" in clamped:
            v = self._clamp_int_option(clamped.get("num_thread"), 1, 256, None)
            if v is None:
                clamped.pop("num_thread", None)
            else:
                clamped["num_thread"] = v
        if "num_gpu" in clamped:
            try:
                clamped["num_gpu"] = max(-1, int(clamped["num_gpu"]))
            except (TypeError, ValueError):
                clamped.pop("num_gpu", None)
        return clamped

    def embed(self, text: str) -> list:
        """Calcola embedding. Non scarica il modello chat (più leggero)."""
        emb_name = self.models_cfg["embedding"]["name"]
        payload = {"model": emb_name, "prompt": text}
        response = self._post("/api/embeddings", payload)
        return response.get("embedding", [])

    def unload_all(self) -> None:
        """Scarica tutti i modelli (chiamato prima di shutdown)."""
        if self.current_model:
            self._unload(self.current_model)
            self.current_model = None

    def is_available(self) -> bool:
        """Verifica che Ollama sia raggiungibile."""
        try:
            urllib.request.urlopen(
                f"{self.host}/api/tags",
                timeout=5,
            ).read()
            return True
        except Exception:
            return False

    def list_models(self) -> list:
        """Lista modelli disponibili localmente."""
        try:
            data = json.loads(
                urllib.request.urlopen(
                    f"{self.host}/api/tags", timeout=5
                ).read()
            )
            return [m["name"] for m in data.get("models", [])]
        except Exception as e:
            self.log.error(f"cannot list models: {e}")
            return []

    # ------------------------------------------------------------------
    # Utility interne
    # ------------------------------------------------------------------

    def _explicit_keep_alive(self) -> Optional[int]:
        """keep_alive da [hardware].keep_alive_sec SOLO se impostato esplicito.

        Con "auto" (default) NON mandiamo il campo: Ollama applica il suo
        default (~300s di retention tra richieste stesso-modello). Mandare
        keep_alive=0 (profilo cpu_only) a ogni richiesta scaricherebbe il
        modello DOPO ogni call: il task successivo stesso-modello pagherebbe
        di nuovo il load (8-15s) — regressione, non ottimizzazione.
        L'override esplicito in config vince e viene rispettato.
        """
        try:
            ka = self.cfg.get("hardware", {}).get("keep_alive_sec", "auto")
            if ka != "auto":
                return max(0, int(ka))
        except (TypeError, ValueError):
            pass
        return None

    def _unload(self, model_name: str) -> None:
        """Scarica o mantiene un modello in RAM in base al profilo hardware.

        Comportamento:
          - Hardware tradizionale (cpu_only, VRAM dedicata piccola): keep_alive=0
            → scarica subito per liberare RAM (comportamento originale)
          - Memoria unificata Apple Silicon ≥16GB: keep_alive=300-600s
            → mantiene il modello in RAM per riuso rapido
          - NVIDIA/AMD con VRAM ≥20GB: keep_alive=300s
            → mantiene su VRAM dedicata
          - Override manuale da CONFIG/config.toml [hardware].keep_alive_sec
        """
        if not model_name:
            return
        # Determina keep_alive dal profilo hardware o dal config
        try:
            from CORE.hardware_detector import get_keep_alive_override
            keep_alive = get_keep_alive_override(getattr(self, "cfg", None))
        except Exception:
            keep_alive = 0  # fallback: scarica subito (comportamento originale)
        try:
            payload = {
                "model": model_name,
                "messages": [],
                "keep_alive": keep_alive,
            }
            self._post("/api/chat", payload, timeout=30)
            if keep_alive > 0:
                self.log.debug(f"unloaded {model_name} (keep_alive={keep_alive}s — resterà in RAM)")
            else:
                self.log.debug(f"unloaded {model_name} (keep_alive=0 — scaricato subito)")
        except Exception as e:
            self.log.warning(f"failed to unload {model_name}: {e}")

    def _ollama_error_diagnostics(self, err: Exception | None = None) -> str:
        """Diagnostica rapida read-only per errori Ollama (fail-open)."""
        try:
            import shutil, subprocess
            parts = []
            ps_lines = []
            try:
                r = subprocess.run(["ollama", "ps"], capture_output=True, text=True, timeout=5)
                ps_lines = (r.stdout or r.stderr or "").strip().splitlines()[:3]
                if ps_lines:
                    parts.append("ollama_ps=" + " | ".join(ps_lines))
            except Exception:
                pass
            gpu_line = ""
            if shutil.which("nvidia-smi"):
                try:
                    r = subprocess.run(
                        ["nvidia-smi", "--query-gpu=memory.used,memory.total,utilization.gpu,temperature.gpu", "--format=csv,noheader,nounits"],
                        capture_output=True, text=True, timeout=5)
                    gpu = (r.stdout or "").strip().splitlines()[:1]
                    if gpu:
                        gpu_line = gpu[0]
                        parts.append("gpu=" + gpu_line)
                except Exception:
                    pass
            ctx = self.cfg.get("ollama", {}).get("context_length") or ""
            if ctx:
                parts.append(f"cfg_ctx={ctx}")

            # Suggerimento comando rapido (copy/paste)
            msg = str(err or "").lower()
            fix = "ollama ps && nvidia-smi --query-gpu=memory.used,memory.total,utilization.gpu --format=csv,noheader"
            if "unreachable" in msg or "connection refused" in msg:
                fix = "sudo systemctl restart ollama && ollama ps"
            elif "timed out" in msg or "timeout" in msg:
                fix = "ollama ps && nvidia-smi --query-gpu=memory.used,memory.total,utilization.gpu --format=csv,noheader && echo 'se spill CPU/GPU: riduci num_ctx (es. 8192)'"
            elif "context" in msg or "too long" in msg:
                fix = "ollama ps && echo 'riduci num_ctx nel task/config (es. 8192/4096) oppure usa modello con ctx maggiore'"
            elif "out of memory" in msg or "cuda" in msg or "vram" in msg:
                fix = "ollama ps && ollama stop $(ollama ps | awk 'NR==2{print $1}') && nvidia-smi"
            parts.append("fix_cmd=" + fix)
            return "; ".join(parts)
        except Exception:
            return ""

    def _post(self, endpoint: str, payload: dict, timeout: Optional[int] = None) -> dict:
        url = f"{self.host}{endpoint}"
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            url, data=data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        t = timeout or self.timeout
        try:
            with urllib.request.urlopen(req, timeout=t) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", errors="replace")
            diag = self._ollama_error_diagnostics(e)
            if diag:
                self.log.warning(f"ollama diag: {diag}")
            raise RuntimeError(f"Ollama HTTP {e.code}: {body[:500]}" + (f" | diag: {diag}" if diag else ""))
        except urllib.error.URLError as e:
            diag = self._ollama_error_diagnostics(e)
            if diag:
                self.log.warning(f"ollama diag: {diag}")
            raise RuntimeError(f"Ollama unreachable: {e}" + (f" | diag: {diag}" if diag else ""))
