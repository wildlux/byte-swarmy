from __future__ import annotations
import json,math,sys,types
from pathlib import Path

repo=Path('/home/wildlux/Desktop/byte-swarmy')
sys.path.insert(0,str(repo))

from CORE.worker import Worker, _CORE_TOOL_CODES
from CORE.tools import ToolSet
from CORE.skills import find_skill, format_skill_block, MAX_SKILL_BODY_CHARS
from CORE import task_plan as task_plan_module

# eval-gui-03, exactly as tools/run_eval.py builds it.
task={
    'id':'eval-gui-03',
    'title':'Finestra con segnali e slot',
    'description':'Crea una finestra PyQt6 con segnali custom e slot collegati.',
    'type':'implement',
    'source':'eval_live',
    'axis':'Task GUI (creazione)',
    'context':{'refs':['pyqt6']},
}

worker=Worker.__new__(Worker)
worker.agent_id='offline-eval-gui-03'
worker.model_key='worker_coder'
worker.models=types.SimpleNamespace(
    models_cfg={'worker_coder':{'name':'qwen2.5-coder:3b','num_ctx':8192,'num_predict':1024}},
    llm_tuner=None,
)
worker.tools=types.SimpleNamespace(project_root=repo)
worker.tools.allowed_tools=lambda: ToolSet.allowed_tools(worker.tools)
worker._build_ctx=lambda task, model_key=None: ''
worker._project_state=lambda: ''
worker._system_prompt_cache={}
worker.task_plan=None

system=worker._build_system(task)
user=worker._build_initial_prompt(task,model_key='worker_coder')
initial_total=system+'\n\n'+user

skill=find_skill(task['title'],task['description'])
formatted_skill=format_skill_block(skill) if skill else ''
skill_body=str(skill.get('body','')) if skill else ''
skill_truncated=bool(skill and len(skill_body)>MAX_SKILL_BODY_CHARS)

# Actual `_build_initial_prompt` adds task plan; `execute` does this.
try:
    plan=task_plan_module.build_task_plan(task,worker.tools)
    plan_text=plan.to_prompt()
    plan_missing=[repr(x) for x in plan.missing()]
except Exception as e:
    plan_text=''
    plan_missing=[f'{type(e).__name__}: {e}']
with_plan=user
if plan_text:
    with_plan=user.rstrip()+'\n\n'+plan_text
with_plan_total=system+'\n\n'+with_plan

# Plugin inspection, read-only.
plugin=worker._match_plugin(task)
plugin_id=plugin.get('id') if plugin else None
plugin_name=plugin.get('name') if plugin else None
plugin_skills=list(plugin.get('skills') or []) if plugin else []
plugin_tools=sorted(worker._plugin_tool_names(plugin)) if plugin else []
plugin_prompt_block=worker._plugin_prompt_block(task)

registry_compose=''
registry_compose_signal=False
registry_compose_skill=False
try:
    registry=worker._plugin_registry()
    if registry:
        registry_compose=registry.compose_prompt(
            'py-gui',base_prompt='BASE',
            task=task['title']+' '+task['description'])
        registry_compose_signal='pyqtSignal' in registry_compose
        registry_compose_skill='pyqt6-signals' in registry_compose
except Exception as e:
    registry_compose=f'{type(e).__name__}: {e}'

# Exact character/byte counts; token values are explicitly estimates unless a
# Qwen tokenizer is available. No model or tokenizer network loading.
def stats(text:str):
    return {
        'chars':len(text),
        'utf8_bytes':len(text.encode('utf-8')),
        'estimated_tokens_ceil_chars_div_4':math.ceil(len(text)/4) if text else 0,
        'estimated_tokens_ceil_utf8_div_4':math.ceil(len(text.encode('utf-8'))/4) if text else 0,
        'conservative_token_upper_bound_utf8_bytes':len(text.encode('utf-8')),
    }

# Check local Qwen tokenizer, local-only. No model invocation.
qwen_tokenizer_checks=[]
for model_id in ('Qwen/Qwen2.5-Coder-3B','Qwen/Qwen2.5-Coder-3B-Instruct','unsloth/Qwen2.5-Coder-3B-Instruct-GGUF'):
    try:
        from transformers import AutoTokenizer
        tok=AutoTokenizer.from_pretrained(model_id,local_files_only=True)
        encoded=tok.encode(initial_total)
        qwen_tokenizer_checks.append({'model':model_id,'available':True,'tokens':len(encoded)})
        exact_tokens=len(encoded)
        break
    except Exception as e:
        qwen_tokenizer_checks.append({'model':model_id,'available':False,'error':type(e).__name__})
        exact_tokens=None

# Source line references, generated dynamically from source file.
source=(repo/'CORE'/'worker.py').read_text(encoding='utf-8').splitlines()
def source_line(needle,start=0):
    for i,line in enumerate(source[start:],start+1):
        if needle in line: return i
    return None

refs=[]
# Reconstruct injected reference paths from block headers.
for line in (worker._build_refs_block(task)).splitlines():
    if line.startswith('--- ') and line.endswith(' ---'):
        refs.append(line[4:-4])

num_ctx=8192
num_predict=1024
result={
    'case':'eval-gui-03',
    'task':task,
    'skill':{
        'id':skill.get('id') if skill else None,
        'title':skill.get('title') if skill else None,
        'file':skill.get('file') if skill else None,
        'body_chars':len(skill_body),
        'body_utf8_bytes':len(skill_body.encode('utf-8')),
        'raw_file_chars':len((repo/'SKILLS'/(skill.get('file') or '')).read_text(encoding='utf-8')) if skill and (repo/'SKILLS'/(skill.get('file') or '')).is_file() else None,
        'max_skill_body_chars':MAX_SKILL_BODY_CHARS,
        'truncated':skill_truncated,
        'formatted_skill_block_chars':len(formatted_skill),
        'formatted_skill_block_utf8_bytes':len(formatted_skill.encode('utf-8')),
        'formatted_skill_block':formatted_skill,
        'formatted_block_in_initial_prompt':bool(formatted_skill and formatted_skill.strip() in user),
        'pyqtSignal_in_skill_body':'pyqtSignal' in skill_body,
        'pyqtSignal_in_formatted_block':'pyqtSignal' in formatted_skill,
        'pyqtSignal_in_initial_prompt':'pyqtSignal' in user,
        'pyqtSlot_in_formatted_block':'pyqtSlot' in formatted_skill,
        'slot_in_formatted_block':'slot' in formatted_skill.lower(),
        'gui_call_format_added':'GUI CALL FORMAT' in user,
        'survives_format_skill_block':'pyqtSignal' in formatted_skill,
    },
    'prompt':{
        'system':stats(system),
        'user_initial':stats(user),
        'system_plus_user_initial':stats(initial_total),
        'with_task_plan':stats(with_plan),
        'system_plus_user_with_task_plan':stats(with_plan_total),
        'plan_text_chars':len(plan_text),
        'plan_missing':plan_missing,
        'step0_max_tokens':1024,
    },
    'model':{
        'model_key':'worker_coder',
        'model_name':'qwen2.5-coder:3b',
        'num_ctx':num_ctx,
        'num_predict':num_predict,
        'num_ctx_source':'CONFIG/config.toml:27-35',
        'MAX_STEPS':Worker.MAX_STEPS,
        'worker_max_steps_default':Worker.MAX_STEPS,
        'worker_max_steps_cap':20,
        'worker_max_steps_runtime_min':2,
        'worker_max_steps_runtime_max':12,
        'max_steps_source':'CORE/worker.py:571,1171-1184',
    },
    'condition':{
        'prompt_below_num_ctx_by_chars':len(initial_total)<num_ctx,
        'prompt_below_num_ctx_by_utf8_bytes_conservative':len(initial_total.encode('utf-8'))<num_ctx,
        'prompt_below_num_ctx_by_estimated_tokens':math.ceil(len(initial_total)/4)<num_ctx,
        'prompt_plus_output_reservation_below_num_ctx_by_estimated_tokens':math.ceil(len(initial_total)/4)+num_predict<num_ctx,
        'prompt_below_num_ctx_exact_tokens':(exact_tokens < num_ctx) if exact_tokens is not None else None,
        'exact_tokens_initial_total':exact_tokens,
        'num_ctx_remaining_by_estimated_tokens':num_ctx-math.ceil(len(initial_total)/4),
        'num_ctx_remaining_by_chars':num_ctx-len(initial_total),
        'with_task_plan_below_num_ctx_by_chars':len(with_plan_total)<num_ctx,
        'with_task_plan_below_num_ctx_by_utf8_bytes_conservative':len(with_plan_total.encode('utf-8'))<num_ctx,
        'with_task_plan_below_num_ctx_by_estimated_tokens':math.ceil(len(with_plan_total)/4)<num_ctx,
        'with_task_plan_plus_output_reservation_below_num_ctx_by_estimated_tokens':math.ceil(len(with_plan_total)/4)+num_predict<num_ctx,
        'with_task_plan_num_ctx_remaining_by_estimated_tokens':num_ctx-math.ceil(len(with_plan_total)/4),
        'with_task_plan_num_ctx_remaining_by_chars':num_ctx-len(with_plan_total),
        'with_task_plan_num_ctx_remaining_by_utf8_bytes_conservative':num_ctx-len(with_plan_total.encode('utf-8')),
        'note':'Exact Qwen token count unavailable unless qwen_tokenizer_checks reports available; token numbers otherwise are offline estimates.',
    },
    'plugin':{
        'active_plugin_id':plugin_id,
        'active_plugin_name':plugin_name,
        'match':bool(plugin),
        'plugin_skills':plugin_skills,
        'plugin_excludes_pyqt6_signals':'pyqt6-signals' not in plugin_skills,
        'plugin_includes_pyqt6_gui_window':'pyqt6-gui-window' in plugin_skills,
        'plugin_includes_py_gui_scaffold':'py-gui-scaffold' in plugin_skills,
        'plugin_tools':plugin_tools,
        'plugin_prompt_block_chars':len(plugin_prompt_block),
        'plugin_system_prompt_contains_pyqtSignal_requirement':'pyqtSignal' in plugin_prompt_block,
        'plugin_system_prompt_contains_skill_requirement':'SKILL TEMPLATE' in plugin_prompt_block,
        'plugin_registry_compose_prompt_contains_pyqt6_signals':registry_compose_skill,
        'plugin_registry_compose_prompt_contains_pyqtSignal':registry_compose_signal,
        'plugin_registry_compose_prompt_excerpt':registry_compose[:1200] if isinstance(registry_compose,str) else registry_compose,
        'worker_does_not_require_plugin_skill':True,
        'worker_injects_anyway_via_find_skill':bool(skill and skill.get('id')=='pyqt6-signals' and formatted_skill.strip() in user),
    },
    'refs_injected':refs,
    'source_refs':{
        'case_eval_gui_03':'evals/cases.json:101-109',
        'task_construction':'tools/run_eval.py:372-380',
        'plugin_matching':'CORE/worker.py:643-670,1097-1105',
        'prompt_construction':'CORE/worker.py:2589-2659',
        'find_skill_call':source_line('_sk = find_skill',2589),
        'format_skill_block_call':source_line('skill_block = format_skill_block',2589),
        'skill_call_format':'CORE/worker.py:2614-2635',
        'refs_block':'CORE/worker.py:2656',
        'task_plan':'CORE/worker.py:1110-1121',
        'format_skill_block':'CORE/skills.py:142-153',
        'max_skill_body_chars':'CORE/skills.py:32-34',
        'plugin_manifest':'PLUGINS/py-gui/plugin.toml:3-28',
        'num_ctx':'CONFIG/config.toml:27-35',
        'max_steps':'CORE/worker.py:571,1171-1184',
        'tokenizer_checks':qwen_tokenizer_checks,
    },
}
print(json.dumps(result,ensure_ascii=False,indent=2))
