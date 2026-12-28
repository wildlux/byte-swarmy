from CORE.skill_executor import extract_code


def test_extract_code_fence():
    txt = "```python\nprint('hi')\n```"
    assert extract_code(txt) == "print('hi')"


def test_extract_code_strips_prose():
    txt = "Sure, here is code:\nprint('ok')\n"
    assert extract_code(txt).startswith("print('ok')")
