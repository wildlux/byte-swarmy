from CORE.auto_skill import detect


def test_detect_returns_list():
    out = detect("crea un qr code", available=[{"name":"qr-code","description":"qr code generator"}])
    assert isinstance(out, list)
