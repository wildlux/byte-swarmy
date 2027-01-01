# -*- coding: utf-8 -*-
from CORE.model_compat import probe_model, save_compat_profile


def test_probe_model_supported(tmp_path):
    def call_fn(prompt, model):
        if 'PONG' in prompt:
            return 'PONG'
        if '"ok":true' in prompt:
            return '{"ok": true}'
        return '{"action":"none","args":[],"done":true}'

    p = probe_model('m1', call_fn)
    assert p['status'] == 'supported'
    assert p['passed'] == 3
    out = save_compat_profile(tmp_path, p)
    assert out.exists()


def test_probe_model_partial(tmp_path):
    def call_fn(prompt, model):
        if 'PONG' in prompt:
            return 'pong'
        return 'not json'

    p = probe_model('m2', call_fn)
    assert p['status'] == 'partial'
    assert p['passed'] == 1
