from CORE import re_tools


def test_pcap_conversations_missing_tool(monkeypatch):
    monkeypatch.setattr(re_tools, "_check_tool", lambda name: False)
    out = re_tools.pcap_conversations("x.pcap")
    assert out == "ERROR: tshark not installed"


def test_pcap_conversations_missing_file(monkeypatch):
    monkeypatch.setattr(re_tools, "_check_tool", lambda name: True)
    monkeypatch.setattr(re_tools, "_file_exists", lambda p: False)
    out = re_tools.pcap_conversations("x.pcap")
    assert out == "ERROR: file not found: x.pcap"


def test_pcap_conversations_runs_both(monkeypatch):
    monkeypatch.setattr(re_tools, "_check_tool", lambda name: True)
    monkeypatch.setattr(re_tools, "_file_exists", lambda p: True)
    calls = []

    class R:
        def __init__(self, stdout):
            self.stdout = stdout

    def fake_run(cmd, capture_output, text, timeout):
        calls.append((cmd, timeout))
        return R("OUT:" + cmd[-1])

    monkeypatch.setattr(re_tools.subprocess, "run", fake_run)
    out = re_tools.pcap_conversations("cap.pcap")
    assert "=== TCP conversations ===" in out
    assert "=== UDP conversations ===" in out
    assert "OUT:conv,tcp" in out
    assert "OUT:conv,udp" in out
    assert calls[0][0][:5] == ["tshark", "-r", "cap.pcap", "-q", "conv,tcp"]
    assert calls[1][0][-1] == "conv,udp"
