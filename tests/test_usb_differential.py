from CORE.usb_differential import explain_diff


def test_explain_diff_low_risk():
    diff = {
        "risk": "low",
        "risk_reasons": [],
        "before": {"events": 1},
        "after": {"events": 2},
        "new_endpoints": [],
        "gone_endpoints": [],
        "type_changes": [],
        "new_setup_requests": [],
        "frequency_changes": [],
        "payload_increase": [],
    }
    out = explain_diff(diff)
    assert "RISCHIO: LOW" in out
    assert "events: 2" in out
