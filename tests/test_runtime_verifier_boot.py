# -*- coding: utf-8 -*-
import logging
from CORE.runtime_verifier import RuntimeVerifier


def test_verify_boot_rejects_unknown_module(tmp_path):
    rv = RuntimeVerifier(tmp_path, logging.getLogger("t"))
    out = rv.verify_boot(module="os", args=["-c", "print(1)"], timeout=1)
    assert out.startswith("ERROR")
    assert "not allowed" in out


def test_verify_boot_fail_closed_when_sandbox_missing(tmp_path, monkeypatch):
    rv = RuntimeVerifier(tmp_path, logging.getLogger("t"))
    import CORE.runtime_verifier as rvmod

    def boom(*a, **k):
        raise rvmod.sandbox.SandboxError("no bwrap")

    monkeypatch.setattr(rvmod.sandbox, "build_command", boom)
    out = rv.verify_boot(module="CORE.orchestrator", args=["CONFIG/config.toml"], timeout=1)
    assert out.startswith("ERROR")
    assert "fail closed" in out.lower()
