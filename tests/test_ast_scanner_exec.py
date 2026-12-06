from CORE.ast_scanner import ASTSecurityScanner


def test_builtin_exec_eval_compile_blocked():
    s = ASTSecurityScanner()
    for code in ["exec('x=1')", "eval('1+1')", "compile('x','','exec')",
                 "getattr(obj,'x')", "setattr(obj,'x',1)", "__import__('os')"]:
        ok, msg = s.scan(code)
        assert not ok, code
        assert "Forbidden" in msg


def test_pyqt_exec_and_re_compile_allowed():
    s = ASTSecurityScanner()
    ok, msg = s.scan("app = None\napp.exec()")
    assert ok, msg
    ok, msg = s.scan("import re\nre.compile(r'x')")
    assert ok, msg


def test_dotted_dangerous_still_blocked():
    s = ASTSecurityScanner()
    ok, msg = s.scan("import os\nos.system('ls')")
    assert not ok
    ok, msg = s.scan("import subprocess\nsubprocess.run(['ls'])")
    assert not ok
