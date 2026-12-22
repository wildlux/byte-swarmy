import types
import logging
from pathlib import Path

from CORE.worker_execute_prep import WorkerExecutePrepMixin


class Dummy(WorkerExecutePrepMixin):
    MAX_STEPS = 8

    def __init__(self, root: Path):
        self.agent_id = 't'
        self.model_key = 'worker_coder'
        self.tools = types.SimpleNamespace(project_root=root, allowed_tools=lambda: [])
        self.models = types.SimpleNamespace(models_cfg={})
        self.log = logging.getLogger('t')
        self.memory = types.SimpleNamespace(add_event=lambda *a, **k: None)
        self.TOOL_CODE_MAP = {}
        self.task_plan = types.SimpleNamespace(missing=lambda: [], to_prompt_line=lambda: '')

    def execute(self, task, _allow_think_retry=True):
        return 'RETRY'


def _make(root: Path, name: str, content: str) -> Dummy:
    (root / name).write_text(content, encoding='utf-8')
    return Dummy(root)


def test_contract_rejects_print_only_when_return_requested(tmp_path: Path):
    d = _make(tmp_path, 'main.py', "def build_msg(name):\n    print(f'hello {name}')\n")
    task = {'title': 'x', 'description': 'Crea una funzione build_msg(name) che ritorna una stringa con il saluto.'}
    fb = d._task_contract_feedback(task)
    assert fb
    assert 'return' in fb.lower()
    assert 'build_msg' in fb


def test_contract_rejects_wrong_function_name(tmp_path: Path):
    d = _make(tmp_path, 'main.py', "def wrong_name(x):\n    return f'ciao {x}'\n")
    task = {'title': 'x', 'description': 'Crea una funzione build_msg(name) che ritorna una stringa.'}
    fb = d._task_contract_feedback(task)
    assert fb
    assert 'build_msg' in fb
    assert 'wrong_name' in fb


def test_contract_accepts_correct_function_returning_string(tmp_path: Path):
    d = _make(tmp_path, 'main.py', "def build_msg(name):\n    return f'hello {name}'\n")
    task = {'title': 'x', 'description': 'Crea una funzione build_msg(name) che ritorna una stringa con il saluto.'}
    assert d._task_contract_feedback(task) == ''
    assert d._written_files_look_stub(task) is False


def test_contract_ignores_unrelated_task(tmp_path: Path):
    d = _make(tmp_path, 'main.py', "def helper():\n    return 1\n")
    task = {'title': 'Refactor', 'description': 'Sposta la costante in alto nel file.'}
    assert d._task_contract_feedback(task) == ''


def test_contract_rejects_return_without_param_interpolation(tmp_path: Path):
    d = _make(tmp_path, 'main.py', "def restart_and_check(service):\n    return 'systemctl daemon-reload\\nsystemctl restart {service}'\n")
    task = {'title': 'x', 'description': 'Crea una funzione restart_and_check(service) che ritorna una stringa con comandi systemctl restart <service>.'}
    fb = d._task_contract_feedback(task)
    assert fb
    assert 'service' in fb
    assert 'return' in fb.lower()


def test_contract_ignores_boilerplate_utils_stub(tmp_path: Path):
    (tmp_path / 'utils').mkdir()
    (tmp_path / 'utils' / '__init__.py').write_text('', encoding='utf-8')
    (tmp_path / 'utils' / 'math.py').write_text('def add(a,b):\n    pass\n', encoding='utf-8')
    d = _make(tmp_path, 'main.py', "def disk_usage_cmd():\n    return 'df -h'\n")
    task = {'title': 'x', 'description': 'Crea in main.py una funzione disk_usage_cmd() che ritorna un comando per mostrare utilizzo dischi filesystem in formato leggibile.'}
    assert d._task_contract_feedback(task) == ''


def test_contract_rejects_pass_before_return(tmp_path: Path):
    d = _make(tmp_path, 'main.py', "def restart_and_check(service):\n    pass\n    return f'systemctl daemon-reload\\nsystemctl restart {service}'\n")
    task = {'title': 'x', 'description': 'Crea in main.py una funzione restart_and_check(service) che ritorna una stringa con comandi systemctl restart <service>.'}
    fb = d._task_contract_feedback(task)
    assert fb
    assert 'pass' in fb.lower() or 'placeholder' in fb.lower()


def test_contract_rejects_quoted_command_line(tmp_path: Path):
    # caso r20: prima riga interamente quotata dentro la stringa
    d = _make(tmp_path, 'main.py', "def restart_and_check(service):\n    pass\n    return f'\"systemctl daemon-reload\"\\nsystemctl restart {service}\\nsystemctl status {service} --no-pager'\n")
    task = {'title': 'x', 'description': 'Crea in main.py una funzione restart_and_check(service) che ritorna una stringa con comandi systemctl restart <service>.'}
    fb = d._task_contract_feedback(task)
    assert fb
    assert 'apici' in fb.lower() or 'quot' in fb.lower() or 'pass' in fb.lower()


def test_contract_rejects_quoted_command_line_without_pass(tmp_path: Path):
    d = _make(tmp_path, 'main.py', "def restart_and_check(service):\n    return f'\"systemctl daemon-reload\"\\nsystemctl restart {service}\\nsystemctl status {service} --no-pager'\n")
    task = {'title': 'x', 'description': 'Crea in main.py una funzione restart_and_check(service) che ritorna una stringa con comandi systemctl restart <service>.'}
    fb = d._task_contract_feedback(task)
    assert fb
    assert 'apici' in fb.lower() or 'quot' in fb.lower()
