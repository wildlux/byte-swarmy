"""Test offline per Weight Lab (dataset, eval, smoke CLI, export, risultati).

Nessun import pesante (torch/transformers), nessuna rete e nessun Ollama reale:
i runner esterni sono iniettati con funzioni finte.
"""

import importlib
import json

import pytest

from CORE import weight_lab as wl
from CORE import weight_space_harness as wsh
from tools.weight_lab import build_dataset as ds
from tools.weight_lab import eval_extra as ee
from tools.weight_lab import eval_harness as eh
from tools.weight_lab import export_gguf as ex
from tools.weight_lab import smoke_cli as sc


def _load_result(name: str) -> dict:
    path = wl.COMMITTED_RESULTS_DIR / name
    return json.loads(path.read_text(encoding="utf-8"))


def _status(report: dict) -> dict:
    return {row["id"]: row["passed"] for row in report["results"]}


def test_dataset_97_esempi_senza_overlap_eval():
    examples = ds.build_examples()
    assert len(examples) == 97
    prompts = [user for user, _ in examples]
    assert len(set(prompts)) == 97
    reserved = {p["prompt"] for p in wsh.PROBLEMS}
    reserved |= {t["prompt"] for t in ee.TASKS}
    assert not (set(prompts) & reserved)
    for user, assistant in examples:
        assert user.strip() and assistant.strip()


def test_dataset_generato_identico_snapshot(tmp_path):
    out = ds.write_dataset(tmp_path / "train.jsonl")
    assert out.read_text(encoding="utf-8") == \
        wl.COMMITTED_DATASET.read_text(encoding="utf-8")


def test_harness_fake_e_report(tmp_path):
    def fake(prompt):
        if "from 1 to 100" in prompt:
            return "RESULT: 5050", {"eval_count": 1}
        return "nope", {}

    report = eh.run_harness("fake:1b", generate_fn=fake)
    assert report["total"] == 6
    assert report["passed"] == 1
    assert report["results"][0]["id"] == "sum_loop"
    assert report["results"][0]["passed"] is True
    assert report["results"][0]["output"] == "RESULT: 5050"
    assert report["loops_detected"] is False
    path = eh.report_path(tmp_path, "eval", "fake:1b", "t")
    assert path.name == "eval_fake_1b_t.json"


def test_extra_12_task_unici_e_senza_overlap():
    ids = [task["id"] for task in ee.TASKS]
    assert len(ids) == 12 and len(set(ids)) == 12
    prompts = {task["prompt"] for task in ee.TASKS}
    reserved = {p["prompt"] for p in wsh.PROBLEMS}
    train = {user for user, _ in ds.build_examples()}
    assert len(prompts) == 12
    assert not (prompts & reserved)
    assert not (prompts & train)


def test_extra_run_fake():
    def fake(prompt):
        return "RESULT: 3", {}

    report = ee.run_extra("fake", generate_fn=fake)
    assert report["total"] == 12
    assert report["passed"] == 1  # solo x_count_2 accetta RESULT: 3
    assert report["score"] == round(report["passed"] / 12, 3)
    assert all("output" in row for row in report["results"])


def test_compare_reports_guadagni_e_perdite():
    before = {
        "model": "b", "passed": 1, "total": 2, "score": 0.5,
        "results": [{"id": "a", "passed": False}, {"id": "b", "passed": True}],
    }
    after = {
        "model": "a", "passed": 1, "total": 2, "score": 0.5,
        "results": [{"id": "a", "passed": True}, {"id": "b", "passed": False}],
    }
    cmp = wl.compare_reports(before, after)
    assert cmp["gained"] == ["a"]
    assert cmp["lost"] == ["b"]
    assert cmp["delta_passed"] == 0
    txt = wl.format_comparison(cmp)
    assert "Guadagnati: a" in txt and "Persi: b" in txt


def test_modelfile_e_guardia_tag_originale():
    base = 'FROM /old/blob\nTEMPLATE """x"""\n'
    mf = ex.modelfile_from_base(base, "/new/model-q4.gguf")
    assert mf.startswith("FROM /new/model-q4.gguf\nTEMPLATE")
    with pytest.raises(ValueError):
        ex.modelfile_from_base("senza from", "/x")
    with pytest.raises(ValueError):
        ex.ensure_safe_target("qwen2.5:1.5b", "qwen2.5:1.5b")
    with pytest.raises(RuntimeError):
        ex.ensure_safe_target("qwen2.5:1.5b-edit", "qwen2.5:1.5b",
                               existing_tags=["qwen2.5:1.5b-edit"])
    ex.ensure_safe_target("qwen2.5:1.5b-edit", "qwen2.5:1.5b",
                          existing_tags=["qwen2.5:1.5b-edit"], force=True)
    cmds = ex.build_commands(
        "python", "conv.py", "src", "f16.gguf", "llama-quantize",
        "q4.gguf", "Q4_K_M", "Modelfile", "qwen2.5:1.5b-edit")
    assert len(cmds) == 3
    assert cmds[0][0] == "python" and cmds[0][3] == "--outfile"
    assert cmds[1][3] == "Q4_K_M"
    assert cmds[2][:3] == ["ollama", "create", "qwen2.5:1.5b-edit"]


def test_smoke_check_power_e_runner_fake():
    assert sc.power_25_25_check(str(25 ** 25))
    assert not sc.power_25_25_check("15625031250")
    tests = [sc.CLI_TESTS[2], sc.CLI_TESTS[6]]
    outputs = {
        tests[0]["prompt"]: "RESULT: monitor",
        tests[1]["prompt"]: str(25 ** 25),
    }
    report = sc.run_smoke(
        "fake", tests=tests,
        runner=lambda prompt: {
            "exit_code": 0, "output": outputs[prompt], "error": "",
        })
    assert report["transport"] == "ollama run"
    assert report["passed"] == 2 and report["total"] == 2
    assert report["results"][0]["output"] == "RESULT: monitor"


def test_risultati_reali_registrati_e_onesta_fallimenti():
    base = _load_result("eval_qwen2.5_1.5b_baseline.json")
    edit = _load_result("eval_qwen2.5_1.5b-edit_edit.json")
    control = _load_result("eval_qwen2.5_1.5b-baseconv_baseconv.json")
    extra_base = _load_result("extra_qwen2.5_1.5b_baseline.json")
    extra_edit = _load_result("extra_qwen2.5_1.5b-edit_edit.json")
    assert (base["passed"], base["total"]) == (3, 6)
    assert (edit["passed"], edit["total"]) == (5, 6)
    assert (control["passed"], control["total"]) == (3, 6)
    assert (extra_base["passed"], extra_base["total"]) == (3, 12)
    assert (extra_edit["passed"], extra_edit["total"]) == (6, 12)
    status_base, status_edit = _status(base), _status(edit)
    assert status_base["fizzbuzz"] is False
    assert status_edit["fizzbuzz"] is True
    assert status_base["off_by_one"] is False
    assert status_edit["off_by_one"] is True
    assert status_base["reverse"] is False and status_edit["reverse"] is False
    smoke_edit = _load_result("ollama_run_qwen2.5_1.5b-edit.json")
    smoke_base = _load_result("ollama_run_qwen2.5_1.5b.json")
    rows = _status(smoke_edit)
    base_rows = _status(smoke_base)
    assert smoke_edit["transport"] == "ollama run"
    # 25^25 resta sbagliato sia per l'edit sia per l'originale.
    assert rows["power_25_25"] is False
    assert base_rows["power_25_25"] is False
    assert rows["sum_100"] is True and rows["simple_add_5_5"] is True
    assert base_rows["sum_100"] is True and base_rows["simple_add_5_5"] is True


def test_environment_e_report_offline(tmp_path):
    info = wl.check_environment(workspace=tmp_path)
    assert info["workspace"] == str(tmp_path)
    assert set(info["modules"]) == set(wl.TRAIN_MODULES)
    assert "python" in info and "binaries" in info
    rows = wl.summarize_results(wl.COMMITTED_RESULTS_DIR)
    names = {row["file"] for row in rows}
    assert "eval_qwen2.5_1.5b_baseline.json" in names
    assert "ollama_run_qwen2.5_1.5b-edit.json" in names


def test_moduli_pesanti_importabili_senza_eseguirli():
    train = importlib.import_module("tools.weight_lab.train_lora")
    merge = importlib.import_module("tools.weight_lab.merge_lora")
    assert callable(train.main) and callable(merge.main)


def test_factorial_check_accetta_for_e_while_iterativi():
    while_code = (
        "```python\ndef fattoriale(n):\n    fact = 1\n    while n > 1:\n"
        "        fact *= n\n        n -= 1\n    return fact\n```"
    )
    for_code = (
        "```python\ndef fattoriale(n):\n    r = 1\n    for i in range(1, n + 1):\n"
        "        r *= i\n    return r\n```"
    )
    assert sc.factorial_check(while_code)
    assert sc.factorial_check(for_code)
    assert not sc.factorial_check("def fattoriale(n): return 1")


def test_cli_dataset_e_report(capsys, tmp_path):
    from tools.weight_lab import cli
    out = tmp_path / "train.jsonl"
    assert cli.main(["dataset", "--workspace", str(tmp_path),
                     "--out", str(out)]) == 0
    assert len(out.read_text(encoding="utf-8").splitlines()) == 97
    assert cli.main([
        "report",
        "--before", str(wl.COMMITTED_RESULTS_DIR
                        / "eval_qwen2.5_1.5b_baseline.json"),
        "--after", str(wl.COMMITTED_RESULTS_DIR
                       / "eval_qwen2.5_1.5b-edit_edit.json"),
    ]) == 0
    captured = capsys.readouterr().out
    assert "Delta passati: +2" in captured


def test_cli_export_dry_run_usa_workspace(capsys, tmp_path):
    from tools.weight_lab import cli
    mf = tmp_path / "Modelfile.base"
    mf.write_text('FROM /old/blob\nTEMPLATE """x"""\n', encoding="utf-8")
    assert cli.main([
        "export", "--workspace", str(tmp_path), "--dry-run",
        "--modelfile-base", str(mf),
    ]) == 0
    out = capsys.readouterr().out
    expected_src = str(tmp_path / "models" / "Qwen2.5-1.5B-Instruct-edit")
    assert expected_src in out
    q4_path = tmp_path / "gguf" / "qwen2.5-1.5b-edit-q4_k_m.gguf"
    assert str(q4_path) in out
    target_mf = tmp_path / "ollama" / "Modelfile.qwen2.5-1.5b-edit"
    assert f"Modelfile target: {target_mf}" in out
    assert not target_mf.exists()  # dry-run non scrive nulla
