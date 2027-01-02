# -*- coding: utf-8 -*-
"""Mixin ToolSet: web fetch/search + mini RAG fonti locali (offline-first)."""

from __future__ import annotations

import time
import urllib.error
import urllib.request


class _SSRFRedirectValidator(urllib.request.HTTPRedirectHandler):
    """Blocca redirect verso host privati/loopback (SSRF via redirect).

    urllib segue i redirect di default: senza ri-validazione un URL pubblico
    può reindirizzare verso 127.0.0.1/169.254.169.254 e la risposta interna
    torna al worker.
    """

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        try:
            from urllib.parse import urlparse
            host = (urlparse(str(newurl)).hostname or "").lower()
        except Exception:
            host = ""
        ok, _why = ToolWebMixin._ssrf_host_ok(host)
        if not ok:
            raise urllib.error.URLError(f"redirect blocked (SSRF): {newurl}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class ToolWebMixin:
    @staticmethod
    def _ssrf_host_ok(host: str) -> tuple[bool, str]:
        """True se l'host non è privato/loopback/link-local (anti-SSRF).

        Riusa la stessa validazione del client MCP (_is_ssrf_host), DNS
        rebinding check incluso; fallback minimale se mcp_client non è
        importabile.
        """
        h = str(host or "").strip().lower()
        if not h:
            return False, "empty host"
        try:
            from CORE.mcp_client import MCPClient
            if MCPClient._is_ssrf_host(h):
                return False, f"private/loopback host not allowed: {h}"
            return True, ""
        except Exception:
            import ipaddress
            if (h in {"localhost", "localhost.localdomain",
                      "metadata.google.internal"}
                    or h.endswith(".local") or h.endswith(".internal")):
                return False, f"private/loopback host not allowed: {h}"
            try:
                ip = ipaddress.ip_address(h)
                if (ip.is_private or ip.is_loopback or ip.is_link_local
                        or ip.is_reserved or ip.is_multicast
                        or ip.is_unspecified):
                    return False, f"private/loopback host not allowed: {h}"
            except ValueError:
                pass  # hostname: la validazione DNS resta a mcp_client
            return True, ""

    def _web_allowed(self, url: str) -> tuple[bool, str]:
        try:
            from urllib.parse import urlparse
            p = urlparse(str(url or ""))
            dom = (p.netloc or "").lower()
            allow = self.cfg.get("security", {}).get("web_allowed_domains", [])
            if allow:
                allow = [str(x).lower() for x in allow if str(x).strip()]
                if not any(dom == a or dom.endswith("." + a) for a in allow):
                    return False, f"domain not allowed: {dom}"
            # rate limit semplice
            now = time.time()
            rl = getattr(self, "_web_last_ts", [])
            window = int(self.cfg.get("security", {}).get("web_rate_window_s", 60) or 60)
            max_calls = int(self.cfg.get("security", {}).get("web_rate_max_calls", 20) or 20)
            rl = [x for x in rl if now - x < window]
            if len(rl) >= max_calls:
                self._web_last_ts = rl
                return False, f"rate limit exceeded ({len(rl)}/{max_calls} in {window}s)"
            rl.append(now)
            self._web_last_ts = rl
            return True, ""
        except Exception as e:
            return False, str(e)

    def web_fetch(self, url: str, max_bytes: int = 20000) -> str:
        """Scarica una URL http/https (sola lettura, limite dimensione)."""
        try:
            enabled = bool(self.cfg.get("security", {}).get("web_fetch_enabled", False))
            if not enabled:
                return "ERROR: web_fetch disabled by config (security.web_fetch_enabled=false)"
            import urllib.request
            from urllib.parse import urlparse
            u = str(url or "").strip()
            p = urlparse(u)
            if p.scheme not in ("http", "https"):
                return "ERROR: only http/https URLs are allowed"
            if not p.netloc:
                return "ERROR: invalid URL"
            # SECURITY (anti-SSRF): niente host privati/loopback/link-local.
            ok_host, why_host = self._ssrf_host_ok(p.hostname)
            if not ok_host:
                return f"ERROR: web_fetch blocked: {why_host}"
            ok_dom, why = self._web_allowed(u)
            if not ok_dom:
                return f"ERROR: web_fetch blocked: {why}"
            max_bytes = max(1024, min(int(max_bytes or 20000), 200000))
            req = urllib.request.Request(u, headers={"User-Agent": "byte-swarmy/1.0"})
            # SECURITY: i redirect vengono ri-validati (SSRF via redirect).
            opener = urllib.request.build_opener(_SSRFRedirectValidator)
            with opener.open(req, timeout=15) as resp:
                raw = resp.read(max_bytes + 1)
                ctype = resp.headers.get("Content-Type", "")
            truncated = len(raw) > max_bytes
            if truncated:
                raw = raw[:max_bytes]
            text = raw.decode("utf-8", errors="replace")
            suffix = "\n[...truncated...]" if truncated else ""
            return f"URL: {u}\nContent-Type: {ctype}\n\n{text}{suffix}"
        except Exception as e:
            return f"ERROR web_fetch: {e}"

    def web_search(self, query: str, max_results: int = 5) -> str:
        """Ricerca web best-effort (disabilitata di default)."""
        try:
            sec = self.cfg.get("security", {})
            enabled = bool(sec.get("web_search_enabled", sec.get("web_fetch_enabled", False)))
            if not enabled:
                return "ERROR: web_search disabled by config (security.web_search_enabled/web_fetch_enabled=false)"
            import urllib.request, urllib.parse, re, html
            q = str(query or "").strip()
            if not q:
                return "ERROR: empty query"
            max_results = max(1, min(int(max_results or 5), 10))
            url = "https://duckduckgo.com/html/?q=" + urllib.parse.quote_plus(q)
            req = urllib.request.Request(url, headers={"User-Agent": "byte-swarmy/1.0"})
            with urllib.request.urlopen(req, timeout=15) as resp:
                raw = resp.read(120000)
            text = raw.decode("utf-8", errors="replace")
            # estrazione semplice link/label
            results = []
            for m in re.finditer(r'class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>', text, re.S):
                href = html.unescape(m.group(1))
                title = html.unescape(re.sub("<.*?>", "", m.group(2))).strip()
                if href.startswith("//duckduckgo.com/l/?"):
                    # DDG redirect; keep as-is
                    pass
                results.append(f"- {title}\n  {href}")
                if len(results) >= max_results:
                    break
            if not results:
                return f"SEARCH: {q}\n(no parsed results; try web_fetch on a specific URL)"
            return f"SEARCH: {q}\n" + "\n".join(results)
        except Exception as e:
            return f"ERROR web_search: {e}"

    # ----- web RAG locale (fonti+data+contenuto) -----
    def _web_state_dir(self) -> str:
        return str(self.cfg.get("paths", {}).get("state_dir", "state"))

    def web_ingest(self, url: str, query: str = "", title: str = "", max_bytes: int = 20000) -> str:
        """Scarica una URL e la salva nel mini DB RAG (fonte/data/contenuto)."""
        fetched = self.web_fetch(url, max_bytes=max_bytes)
        if fetched.startswith("ERROR"):
            return fetched
        content = fetched
        # estrai body dopo header
        if "\n\n" in fetched:
            content = fetched.split("\n\n", 1)[1]
        try:
            from CORE.web_rag import upsert_source
            res = upsert_source(self._web_state_dir(), url=url, title=title, query=query, content_text=content, status="ok")
            return f"OK: web_ingest id={res.get('id')} dedup={res.get('dedup')} hash={res.get('hash')} url={url}"
        except Exception as e:
            return f"ERROR web_ingest: {e}"

    def web_sources(self, limit: int = 20) -> str:
        """Elenca fonti web salvate nel mini DB."""
        try:
            from CORE.web_rag import list_sources
            rows = list_sources(self._web_state_dir(), limit=limit)
            if not rows:
                return "(no web sources)"
            lines = ["WEB SOURCES:"]
            for r in rows:
                ts = time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(r.get('fetched_at') or 0))
                lines.append(f"- [{r.get('id')}] {ts} {r.get('domain')} hash={r.get('content_hash')} len={r.get('content_len')} {r.get('url')}")
            return "\n".join(lines)
        except Exception as e:
            return f"ERROR web_sources: {e}"

    def web_rag_search(self, query: str, limit: int = 5) -> str:
        """Cerca nelle fonti web salvate (RAG locale)."""
        try:
            from CORE.web_rag import search_sources
            rows = search_sources(self._web_state_dir(), query=query, limit=limit)
            if not rows:
                return "(no matches)"
            lines = [f"WEB RAG RESULTS for: {query}"]
            for r in rows:
                ts = time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(r.get('fetched_at') or 0))
                snippet = str(r.get('snippet') or '').replace('\n',' ')[:240]
                lines.append(f"- [{r.get('id')}] {ts} {r.get('url')}\n  {snippet}")
            return "\n".join(lines)
        except Exception as e:
            return f"ERROR web_rag_search: {e}"

