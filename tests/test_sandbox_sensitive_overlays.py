# -*- coding: utf-8 -*-
from pathlib import Path
from CORE import sandbox


def test_sensitive_overlays_finds_deep_env(tmp_path):
    proj = tmp_path / "project"
    deep = proj / "a" / "b" / "c" / "d" / "e" / "f" / "g"
    deep.mkdir(parents=True)
    secret = deep / ".env"
    secret.write_text("SECRET=1\n", encoding="utf-8")
    args = sandbox._sensitive_overlays(proj)
    joined = " ".join(args)
    assert "/workspace/a/b/c/d/e/f/g/.env" in joined


def test_sensitive_overlays_finds_hardlinked_copy(tmp_path):
    proj = tmp_path / "project"
    proj.mkdir()
    secret = proj / "id_rsa"
    secret.write_text("KEY\n", encoding="utf-8")
    copy = proj / "copy_key"
    import os
    os.link(secret, copy)
    args = sandbox._sensitive_overlays(proj)
    joined = " ".join(args)
    assert "/workspace/id_rsa" in joined
    assert "/workspace/copy_key" in joined
