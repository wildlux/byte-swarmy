# Security Surface Inventory (static scan)

Files with hits: 214

| File | subprocess | dynamic_exec | file_read | file_write | network | total |
|---|---:|---:|---:|---:|---:|---:|
| `GUI/chat_panel.py` | 11 | 7 | 8 | 5 | 3 | 34 |
| `CORE/tool_analysis.py` | 8 | 3 | 9 | 5 | 0 | 25 |
| `tools/security_scan.py` | 10 | 4 | 7 | 0 | 0 | 21 |
| `CORE/ast_scanner.py` | 13 | 7 | 0 | 0 | 0 | 20 |
| `CORE/external_benchmark.py` | 1 | 2 | 11 | 2 | 2 | 18 |
| `GUI/file_tree_drawer.py` | 5 | 3 | 7 | 3 | 0 | 18 |
| `CORE/persistent_memory.py` | 0 | 14 | 1 | 1 | 0 | 16 |
| `CORE/re_tools.py` | 11 | 0 | 4 | 1 | 0 | 16 |
| `tools/blocker_probe.py` | 2 | 5 | 7 | 2 | 0 | 16 |
| `GUI/actors_panel.py` | 6 | 0 | 3 | 2 | 3 | 14 |
| `tools/internal_security_audit.py` | 1 | 12 | 1 | 0 | 0 | 14 |
| `CORE/clarifier.py` | 0 | 13 | 0 | 0 | 0 | 13 |
| `CORE/model_selector.py` | 1 | 0 | 6 | 2 | 4 | 13 |
| `CORE/ollama_client.py` | 2 | 0 | 0 | 2 | 9 | 13 |
| `GUI/project_tab_bar.py` | 2 | 1 | 6 | 3 | 0 | 12 |
| `scripts/demo_m4_m6_m7.py` | 0 | 0 | 3 | 9 | 0 | 12 |
| `tools/simulazione_debug.py` | 0 | 0 | 0 | 1 | 11 | 12 |
| `CORE/orchestrator.py` | 3 | 0 | 6 | 2 | 0 | 11 |
| `CORE/sandbox.py` | 11 | 0 | 0 | 0 | 0 | 11 |
| `GUI/cc_orchestrator.py` | 1 | 0 | 7 | 3 | 0 | 11 |
| `CORE/hf_weights.py` | 1 | 0 | 2 | 1 | 6 | 10 |
| `CORE/skill_executor.py` | 3 | 4 | 0 | 2 | 1 | 10 |
| `CORE/tool_proposer.py` | 0 | 1 | 6 | 3 | 0 | 10 |
| `CORE/usb_protocol.py` | 0 | 10 | 0 | 0 | 0 | 10 |
| `GUI/device_panel.py` | 2 | 2 | 5 | 1 | 0 | 10 |
| `GUI/gui_backend.py` | 3 | 0 | 6 | 1 | 0 | 10 |
| `tools/run_eval_suite_safe.py` | 3 | 0 | 4 | 3 | 0 | 10 |
| `CORE/hardware_detector.py` | 6 | 0 | 3 | 0 | 0 | 9 |
| `CORE/test_runner.py` | 3 | 4 | 1 | 1 | 0 | 9 |
| `tools/verify_all.py` | 8 | 1 | 0 | 0 | 0 | 9 |
| `CORE/routing.py` | 0 | 1 | 6 | 1 | 0 | 8 |
| `CORE/tool_bash.py` | 4 | 0 | 3 | 1 | 0 | 8 |
| `CORE/tool_readwrite.py` | 1 | 0 | 6 | 1 | 0 | 8 |
| `SAFETY/watchdog.py` | 5 | 3 | 0 | 0 | 0 | 8 |
| `scripts/security_surface_inventory.py` | 0 | 5 | 1 | 1 | 1 | 8 |
| `tools/crea_agenti_op.py` | 2 | 0 | 1 | 0 | 5 | 8 |
| `tools/kernel_slot_scaffold.py` | 0 | 1 | 4 | 3 | 0 | 8 |
| `tools/prompt_lint.py` | 0 | 6 | 1 | 1 | 0 | 8 |
| `tools/swarm_refactor_session.py` | 1 | 0 | 7 | 0 | 0 | 8 |
| `CORE/model_compat.py` | 0 | 0 | 2 | 2 | 3 | 7 |
| `CORE/rag_store.py` | 0 | 0 | 5 | 2 | 0 | 7 |
| `CORE/sandbox_selftest.py` | 0 | 0 | 2 | 2 | 3 | 7 |
| `CORE/subprocess_utils.py` | 7 | 0 | 0 | 0 | 0 | 7 |
| `scripts/demo_m3_refactoring_live.py` | 1 | 0 | 2 | 2 | 2 | 7 |
| `scripts/security_audit_report.py` | 0 | 6 | 1 | 0 | 0 | 7 |
| `tools/run_eval.py` | 0 | 0 | 2 | 5 | 0 | 7 |
| `tools/travasa_todo.py` | 0 | 2 | 2 | 3 | 0 | 7 |
| `tools/validate_refs.py` | 0 | 5 | 2 | 0 | 0 | 7 |
| `CORE/behavior_profile.py` | 0 | 0 | 3 | 3 | 0 | 6 |
| `CORE/plugins.py` | 0 | 1 | 4 | 1 | 0 | 6 |
| `CORE/skill_proposer.py` | 0 | 0 | 4 | 2 | 0 | 6 |
| `CORE/slot_assembler.py` | 0 | 3 | 2 | 1 | 0 | 6 |
| `CORE/stt.py` | 4 | 1 | 1 | 0 | 0 | 6 |
| `CORE/tool_runtime.py` | 6 | 0 | 0 | 0 | 0 | 6 |
| `CORE/tool_web.py` | 0 | 0 | 0 | 0 | 6 | 6 |
| `CORE/worker_routing.py` | 0 | 0 | 3 | 3 | 0 | 6 |
| `GUI/audit_worker.py` | 6 | 0 | 0 | 0 | 0 | 6 |
| `GUI/center_area.py` | 0 | 1 | 3 | 2 | 0 | 6 |
| `GUI/gui3_ui.py` | 0 | 3 | 2 | 1 | 0 | 6 |
| `GUI/task_queue.py` | 0 | 0 | 4 | 2 | 0 | 6 |
| `tools/distill_task.py` | 0 | 0 | 4 | 2 | 0 | 6 |
| `tools/gui_runtime_probe.py` | 1 | 0 | 1 | 4 | 0 | 6 |
| `tools/lint_style.py` | 0 | 3 | 2 | 1 | 0 | 6 |
| `CORE/audit_gate.py` | 2 | 0 | 2 | 1 | 0 | 5 |
| `CORE/cloud_client.py` | 0 | 0 | 1 | 1 | 3 | 5 |
| `CORE/context_budget.py` | 0 | 1 | 1 | 0 | 3 | 5 |
| `CORE/provider_adapter.py` | 0 | 0 | 0 | 0 | 5 | 5 |
| `CORE/weight_lab.py` | 4 | 0 | 1 | 0 | 0 | 5 |
| `GUI/control_center.py` | 0 | 1 | 4 | 0 | 0 | 5 |
| `GUI/test_suite_panel.py` | 0 | 5 | 0 | 0 | 0 | 5 |
| `tools/bench_ollama.py` | 1 | 0 | 2 | 1 | 1 | 5 |
| `tools/bench_worker.py` | 0 | 0 | 1 | 2 | 2 | 5 |
| `tools/brutal_honesty_report.py` | 1 | 0 | 3 | 1 | 0 | 5 |
| `tools/repo_map.py` | 3 | 0 | 1 | 1 | 0 | 5 |
| `tools/sync_modelfiles.py` | 1 | 0 | 1 | 1 | 2 | 5 |
| `CORE/behavioral_diff.py` | 2 | 0 | 1 | 1 | 0 | 4 |
| `CORE/chat_context.py` | 0 | 0 | 3 | 1 | 0 | 4 |
| `CORE/labels.py` | 0 | 0 | 2 | 2 | 0 | 4 |
| `CORE/slot_gate.py` | 0 | 4 | 0 | 0 | 0 | 4 |
| `CORE/state_repository.py` | 0 | 0 | 3 | 1 | 0 | 4 |
| `CORE/weight_space_harness.py` | 0 | 0 | 0 | 1 | 3 | 4 |
| `CORE/worker_fastlane.py` | 0 | 1 | 2 | 1 | 0 | 4 |
| `CORE/worker_prompt.py` | 0 | 2 | 2 | 0 | 0 | 4 |
| `GUI/cc_shell.py` | 0 | 1 | 2 | 1 | 0 | 4 |
| `GUI/cc_shutdown.py` | 0 | 1 | 3 | 0 | 0 | 4 |
| `GUI/improvements_panel.py` | 1 | 0 | 3 | 0 | 0 | 4 |
| `GUI/integrity_tests_panel.py` | 0 | 1 | 3 | 0 | 0 | 4 |
| `GUI/settings_store.py` | 4 | 0 | 0 | 0 | 0 | 4 |
| `GUI/software_security_panel.py` | 0 | 0 | 3 | 1 | 0 | 4 |
| `GUI/task_scheduler_panel.py` | 0 | 1 | 2 | 1 | 0 | 4 |
| `tools/bench_ollama_matrix.py` | 1 | 0 | 0 | 2 | 1 | 4 |
| `tools/bench_think_all.py` | 2 | 0 | 0 | 1 | 1 | 4 |
| `tools/gen_grafici.py` | 0 | 0 | 3 | 1 | 0 | 4 |
| `tools/git_hygiene.py` | 2 | 0 | 2 | 0 | 0 | 4 |
| `tools/run_memory_ab_live.py` | 0 | 0 | 3 | 1 | 0 | 4 |
| `tools/weight_lab/eval_harness.py` | 0 | 0 | 0 | 1 | 3 | 4 |
| `tools/weight_lab/export_gguf.py` | 2 | 0 | 1 | 1 | 0 | 4 |
| `CORE/auditor.py` | 0 | 2 | 1 | 0 | 0 | 3 |
| `CORE/embedding_retrieval.py` | 0 | 0 | 0 | 0 | 3 | 3 |
| `CORE/feedback_corpus.py` | 0 | 1 | 2 | 0 | 0 | 3 |
| `CORE/generic_planner.py` | 0 | 0 | 0 | 0 | 3 | 3 |
| `CORE/kernel_api_whitelist.py` | 0 | 1 | 1 | 1 | 0 | 3 |
| `CORE/ollama_modelfile.py` | 2 | 1 | 0 | 0 | 0 | 3 |
| `CORE/runtime_verifier.py` | 2 | 1 | 0 | 0 | 0 | 3 |
| `CORE/scheduler_worker.py` | 0 | 0 | 2 | 1 | 0 | 3 |
| `CORE/skills.py` | 0 | 2 | 1 | 0 | 0 | 3 |
| `CORE/slot_planner.py` | 0 | 1 | 2 | 0 | 0 | 3 |
| `CORE/test_generator.py` | 1 | 1 | 0 | 1 | 0 | 3 |
| `CORE/worker_guards.py` | 0 | 1 | 2 | 0 | 0 | 3 |
| `GUI/file_editor_widget.py` | 0 | 0 | 2 | 1 | 0 | 3 |
| `GUI/settings_panel.py` | 3 | 0 | 0 | 0 | 0 | 3 |
| `GUI/skill_completion.py` | 0 | 0 | 2 | 1 | 0 | 3 |
| `GUI/theme/theme.py` | 0 | 2 | 1 | 0 | 0 | 3 |
| `SAFETY/approvals.py` | 0 | 1 | 1 | 1 | 0 | 3 |
| `scripts/model_compat_bench.py` | 0 | 0 | 0 | 0 | 3 | 3 |
| `scripts/model_compat_check.py` | 0 | 0 | 0 | 0 | 3 | 3 |
| `scripts/model_compat_probe.py` | 0 | 0 | 0 | 0 | 3 | 3 |
| `scripts/routing_e2e.py` | 0 | 0 | 1 | 2 | 0 | 3 |
| `scripts/suite_complex_data.py` | 0 | 0 | 2 | 1 | 0 | 3 |
| `tools/bench_cold_sessions.py` | 1 | 0 | 2 | 0 | 0 | 3 |

## Totals

- subprocess: 201
- dynamic_exec: 189
- file_read: 343
- file_write: 182
- network: 100
