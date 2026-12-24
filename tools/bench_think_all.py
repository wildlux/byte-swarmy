#!/usr/bin/env python3
"""Confronta per ogni modello Ollama passato argv le risposte think=False/True.

Interroga `/api/generate` su 127.0.0.1:11434 con prompt minimale, attende il
raffreddamento termico via `sensors` (<=60 °C) prima di ogni chiamata e salva
tempi/tok/s/thinking_len in `data/state/benchmarks/think_all_results.json`.
"""
import json, time, subprocess, shutil, sys, re
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen

BASE='http://127.0.0.1:11434'
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'data/state/benchmarks/think_all_results.json'
MODELS=[l.strip() for l in sys.argv[1:] if l.strip()]
PROMPT='Rispondi solo con: OK'
NUM_CTX=4096
NUM_PREDICT=32

def temp_c():
    if not shutil.which('sensors'): return None
    try:
        out=subprocess.run(['sensors'],capture_output=True,text=True,timeout=10).stdout
        vals=[]
        for line in out.splitlines():
            if line.startswith('Package id 0:') or line.startswith('Core 0:'):
                m=re.search(r'\+([0-9]+\.?[0-9]*)°C', line)
                if m: vals.append(float(m.group(1)))
        return max(vals) if vals else None
    except Exception:
        return None

def wait_cool(max_c=60.0):
    while True:
        t=temp_c()
        if t is None or t<=max_c: return t
        print(f'[cool] temp={t}C wait 30s', flush=True)
        time.sleep(30)

def one(model, think):
    payload={'model':model,'prompt':PROMPT,'stream':False,'think':think,'options':{'num_ctx':NUM_CTX,'num_predict':NUM_PREDICT,'temperature':0,'seed':42}}
    data=json.dumps(payload).encode()
    req=Request(BASE+'/api/generate',data=data,headers={'Content-Type':'application/json'})
    t0=time.time()
    try:
        with urlopen(req,timeout=600) as r:
            res=json.loads(r.read().decode('utf-8',errors='replace'))
        wall=round(time.time()-t0,3)
        pe=res.get('prompt_eval_count') or 0
        ped=(res.get('prompt_eval_duration') or 0)/1e9
        ec=res.get('eval_count') or 0
        ed=(res.get('eval_duration') or 0)/1e9
        return {'ok':not bool(res.get('error')),'error':res.get('error'),'wall_s':wall,'eval_count':ec,'eval_tok_s':round(ec/ed,3) if ed>0 else None,'prompt_tok_s':round(pe/ped,3) if ped>0 else None,'load_s':round((res.get('load_duration') or 0)/1e9,3),'resp':(res.get('response') or '')[:80],'thinking_len':len(res.get('thinking') or '')}
    except Exception as e:
        return {'ok':False,'error':str(e),'wall_s':round(time.time()-t0,3)}

OUT.parent.mkdir(parents=True, exist_ok=True)
results=[]
for model in MODELS:
    for think in [False, True]:
        t=wait_cool(60.0)
        print(f'[test] model={model} think={think} temp={t}', flush=True)
        r=one(model, think)
        print(f'  -> ok={r.get("ok")} wall={r.get("wall_s")} eval_tok_s={r.get("eval_tok_s")} think_len={r.get("thinking_len")} err={r.get("error")}', flush=True)
        results.append({'model':model,'think':think,'temp_before_c':t,**r})
        OUT.write_text(json.dumps({'ts':datetime.now(timezone.utc).isoformat(),'results':results},ensure_ascii=False,indent=2),encoding='utf-8')
    try:
        subprocess.run(['ollama','stop',model],capture_output=True,text=True,timeout=30)
    except Exception:
        pass
print('DONE', flush=True)
