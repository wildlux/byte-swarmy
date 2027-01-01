# -*- coding: utf-8 -*-
import os

import pytest

from CORE.sandbox_selftest import check_host_pid_hidden


def test_check_host_pid_hidden_does_not_fake_pass(monkeypatch):
    # Se il PID host è visibile, la check deve fallire (non "PASS" finto).
    monkeypatch.setenv("SANDBOX_HOST_PID", str(os.getpid()))
    with pytest.raises(Exception):
        check_host_pid_hidden()


def test_check_host_pid_hidden_requires_valid_pid(monkeypatch):
    monkeypatch.delenv("SANDBOX_HOST_PID", raising=False)
    with pytest.raises(Exception):
        check_host_pid_hidden()
