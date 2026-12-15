# Weight Lab — laboratorio locale per creare/migliorare LLM

Integrazione in BYTE-SWARMY della ricetta usata per modificare i **pesi** di un
modello Ollama: dataset → QLoRA/LoRA → merge → conversione GGUF Q4_K_M →
registrazione di un **nuovo tag** → valutazione before/after.

Il flusso non edita in-place il blob GGUF di Ollama: parte dal checkpoint HF del
modello base, addestra un adapter LoRA, unisce l'adapter in un checkpoint HF
merged, riconverte in GGUF e registra un tag nuovo con `ollama create`. Il tag
originale resta intatto (guardia in `export_gguf.py`: target vuoto, target uguale
al tag base o tag già esistente senza `--force` vengono rifiutati).

## Componenti

| Percorso | Ruolo |
|---|---|
| [`CORE/weight_lab.py`](../../CORE/weight_lab.py) | Libreria stdlib: path workspace, `compare_reports`, `summarize_results`, `check_environment`, `ollama_tags` |
| [`tools/weight_lab/cli.py`](../../tools/weight_lab/cli.py) | CLI unico `python -m tools.weight_lab <comando>` |
| [`tools/weight_lab/build_dataset.py`](../../tools/weight_lab/build_dataset.py) | Genera il dataset chat JSONL (97 esempi, nessun overlap con i test) |
| [`tools/weight_lab/train_lora.py`](../../tools/weight_lab/train_lora.py) | Training QLoRA 4-bit/LoRA (import pesanti solo a runtime) |
| [`tools/weight_lab/merge_lora.py`](../../tools/weight_lab/merge_lora.py) | Merge adapter → checkpoint HF merged |
| [`tools/weight_lab/export_gguf.py`](../../tools/weight_lab/export_gguf.py) | HF → GGUF f16 → Q4_K_M → nuovo tag Ollama |
| [`tools/weight_lab/eval_harness.py`](../../tools/weight_lab/eval_harness.py) | Valuta i 6 casi di `CORE/weight_space_harness.py` via API Ollama |
| [`tools/weight_lab/eval_extra.py`](../../tools/weight_lab/eval_extra.py) | Valuta 12 task held-out via API Ollama |
| [`tools/weight_lab/smoke_cli.py`](../../tools/weight_lab/smoke_cli.py) | Test reali con `ollama run <modello> <prompt>` (non API) |
| [`tools/weight_lab/requirements.txt`](../../tools/weight_lab/requirements.txt) | Dipendenze Python dell'ambiente di training |
| [`tools/weight_lab/dataset/train.jsonl`](../../tools/weight_lab/dataset/train.jsonl) | Snapshot del dataset generato (97 esempi) |
| [`tools/weight_lab/results/`](../../tools/weight_lab/results/) | Snapshot dei report JSON reali dell'esperimento |

Il workspace di lavoro (checkpoint HF, adapter, GGUF, risultato `eval`/`smoke`)
è fuori dal repo: default `state/weight_lab` (runtime, gitignored), override con
`--workspace <dir>` oppure env `BYTE_SWARMY_WEIGHT_LAB`. L'esperimento originale
è stato eseguito in `/home/wildlux/Documents/ollama-weight-lab`, fuori da
`byte-swarmy`, e i suoi soli sorgenti/risultati piccoli sono stati importati qui.
I checkpoint, il `.venv` (5,5 GB), il GGUF (941 MB) e l'adapter (86 MB) restano
nel workspace esterno e non vanno copiati nel repository.

## Comandi

```bash
# Guida e stato ambiente (controlla moduli training e binari senza importarli)
.venv/bin/python -m tools.weight_lab --help
.venv/bin/python -m tools.weight_lab doctor \
  --workspace /home/wildlux/Documents/ollama-weight-lab

# 1) Dataset (97 esempi; nessun prompt coincide con harness/extra)
.venv/bin/python -m tools.weight_lab dataset

# 2) Training QLoRA 4-bit (ricetta usata: 2 epoch, lr 2e-4, grad-accum 2)
PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True \
  .venv/bin/python -m tools.weight_lab train \
  --workspace <lab> --load-4bit --epochs 2 --lr 2e-4 \
  --grad-accum 2 --batch-size 1 --max-len 256

# 3) Merge adapter LoRA nel checkpoint HF
.venv/bin/python -m tools.weight_lab merge --workspace <lab>

# 4) Export GGUF Q4_K_M e registrazione nuovo tag (dry-run per anteprima)
.venv/bin/python -m tools.weight_lab export --workspace <lab> --dry-run
.venv/bin/python -m tools.weight_lab export --workspace <lab> \
  --tag qwen2.5:1.5b-edit --base-tag qwen2.5:1.5b

# 5) Valutazione e smoke CLI reale
.venv/bin/python -m tools.weight_lab eval --model qwen2.5:1.5b --tag baseline
.venv/bin/python -m tools.weight_lab eval --model qwen2.5:1.5b-edit --tag edit
.venv/bin/python -m tools.weight_lab extra --model qwen2.5:1.5b --tag baseline
.venv/bin/python -m tools.weight_lab extra --model qwen2.5:1.5b-edit --tag edit
.venv/bin/python -m tools.weight_lab smoke --model qwen2.5:1.5b-edit

# 6) Riepilogo risultati e confronto before/after
.venv/bin/python -m tools.weight_lab report \
  --before tools/weight_lab/results/eval_qwen2.5_1.5b_baseline.json \
  --after  tools/weight_lab/results/eval_qwen2.5_1.5b-edit_edit.json
```

Per l'ambiente di training servono Python 3.12, GPU CUDA compatibile (usata
GTX 1050, `sm_61`) e ~15 GB liberi; `torch==2.5.1+cu124` va installato
dall'indice PyTorch (`--index-url https://download.pytorch.org/whl/cu124`).
Le versioni sono in `tools/weight_lab/requirements.txt`. I test unitari del
laboratorio non richiedono torch, rete o Ollama: usano runner finti.

## Ricetta ed esperimento registrato

| Voce | Valore reale |
|---|---|
| Base HF | `Qwen/Qwen2.5-1.5B-Instruct` rev `989aa7980e4cf806f80c7fef2b1adb7bc71aa306` |
| Modello Ollama originale | `qwen2.5:1.5b` (id `65ec06548149`, Q4_K_M), lasciato intatto |
| Modello modificato | `qwen2.5:1.5b-edit` (id `622a07a1c6fe`, 986 MB, Q4_K_M) |
| Controllo conversione | `qwen2.5:1.5b-baseconv` (stesso base HF riconvertito, senza LoRA), rimosso da Ollama dopo il test; JSON conservati |
| Dataset | 97 esempi chat: 24 FizzBuzz (N≠15), 32 inversioni (`rotinom` escluso), 24 off-by-one (prompt eval escluso), 17 preservazione; nessun prompt uguale a harness/extra |
| LoRA | r=16, alpha=32, dropout 0.05, target `q/k/v/o/gate/up/down_proj`; 18.464.768 parametri addestrabili (1,182%) |
| QLoRA | 4-bit NF4 (`bitsandbytes`), 2 epoch, batch 1, grad-accum 2, lr 2e-4 cosine, max_len 256, seed 42 |
| Training | 98 step in 359 s su GTX 1050; adapter 86 MB |
| Export | convertitore `llama.cpp` f16 → `llama-quantize Q4_K_M` → `ollama create` con Modelfile derivato da `qwen2.5:1.5b` (cambiata solo la riga `FROM`) |

## Risultati reali

### Harness 6 casi (`eval_harness.py`, API Ollama)

Stessi prompt/check di `CORE/weight_space_harness.py`, temperatura 0.1,
`num_predict=512`, `num_ctx=3072`, `repeat_penalty=1.1`.

| Modello | Harness 6 casi | Extra held-out 12 task |
|---|---|---|
| `qwen2.5:1.5b` (originale) | **3/6** | **3/12** |
| `qwen2.5:1.5b-baseconv` (controllo) | 3/6 (stessi FAIL) | 2/12 |
| `qwen2.5:1.5b-edit` | **5/6** | **6/12** |

- Harness baseline PASS: `sum_loop`, `count_loop`, `fix_infinite_loop`;
  FAIL: `fizzbuzz`, `reverse`, `off_by_one`.
- Harness edit PASS: `sum_loop`, `fizzbuzz`, `count_loop`, `fix_infinite_loop`,
  `off_by_one`; resta FAIL `reverse` (`nomitor` invece di `monitor`).
- Extra baseline PASS 3/12; edit 6/12: PASS `x_fizz_7`, `x_obo_final`,
  `x_obo_k2`, `x_obo_zero_last`, `x_count_2`, `x_inf_loop_q`; FAIL `x_fizz_36`,
  le 3 inversioni `x_rev_*`, `x_sum_300` (`46500` invece di `45150`),
  `x_sum_42` (`855` invece di `903`). Nessuna regressione sui task passati dal
  baseline.
- `loops_detected=true` per l'edit è un falso positivo dell'euristica
  `duplicate_line_ratio` su `fizzbuzz`: l'output corretto ripete davvero le
  righe `Fizz`/`Buzz` (ratio 0.4, soglia 0.33 con ≥6 righe). Le 15 righe sono
  corrette, non c'è loop di generazione.
- Il controllo `baseconv` conferma che il salto 3/6 → 5/6 non viene dalla
  conversione/quantizzazione.

### Smoke CLI `ollama run` (7 prompt, output reali)

Comando usato: `python -m tools.weight_lab smoke --model <tag>`, che esegue
`ollama run <tag> <prompt>` e salva stdout/exit code nel JSON. I due report
registrati sono l'ultima run eseguita (timestamp nei JSON).

| Test | `qwen2.5:1.5b-edit` | `qwen2.5:1.5b` |
|---|---|---|
| `fizzbuzz_15` | PASS | FAIL |
| `off_by_one` | PASS | PASS |
| `reverse` (`rotinom` → `monitor`) | FAIL (`RESULT: nominator`) | FAIL (`RESULT: nomiron`) |
| `sum_100` | PASS (`RESULT: 5050`) | PASS (`RESULT: 5050`) |
| `python_factorial` (funzione `fattoriale(n)`) | FAIL (chiamata `factorial`) | PASS |
| `simple_add_5_5` | PASS (`10`) | PASS (`5 + 5 equals 10.`) |
| `power_25_25` | **FAIL** | **FAIL** |
| Totale | **4/7** | **4/7** |

La run CLI è non deterministica (stessa temperatura di default del tag): in
ripetizioni precedenti i singoli casi di `reverse`, `fizzbuzz` e
`python_factorial` sono passati o falliti con output diversi, quindi il 4/7 non
va letto come punteggio stabile. Il fallimento persistente e utile come test
onesto è `25^25`.

### Verifica `25^25` (limite reale, non regressione)

Valore corretto: `25**25 = 88817841970012523233890533447265625` (verificato con
Python). Risultati reali osservati:

- `ollama run qwen2.5:1.5b-edit` (run registrata): risponde che servirebbe un
  calcolatore e **non fornisce il valore** (FAIL); in un'altra run single-turn
  ha risposto `15625` (errato); nell'uso interattivo segnalato dall'utente ha
  prodotto un numero enorme ripetuto (errato).
- `ollama run qwen2.5:1.5b` (originale): risposta lunga e valore errato
  (es. `9,536,743,164,062,976,704,000,000,000`); anche l'originale sbaglia.
- Il training non ha insegnato l'aritmetica grande (nel dataset non ci sono
  esempi di potenze): **non è una regressione**, ma il modello resta debole su
  inversioni, somme grandi e aritmetica. Nessun claim di miglioramento generale.

## Limiti e note

- Il banco di prova è piccolo (97 esempi di training, 6 + 12 task di eval):
  dimostra che la ricetta modifica i pesi e migliora questo banco (soprattutto
  FizzBuzz e off-by-one, con generalizzazione ai 3 off-by-one held-out e
  `x_fizz_7`), non che il modello sia diventato più capace in generale.
- `reverse` non è risolto: il caso harness e i 3 casi extra restano FAIL nelle
  eval API, con output instabili anche nello smoke CLI.
- `x_sum_300` e `x_sum_42` restano sbagliati; la preservazione non è completa.
- La quantizzazione Q4_K_M introduce rumore (il controllo `baseconv` serve a
  isolare l'effetto della conversione).
- La GPU da 4 GB impone QLoRA 4-bit, batch 1 e `max_len=256`.
- Questa integrazione non modifica `evals/cases.json`, scoring D2/D4, soglie,
  `MAX_STEPS` o `WRITE_FIRST_*`; non ferma orchestratore/watchdog. Gli smoke
  test usano i tag Ollama testati e li scaricano con `ollama stop` a fine run.
  Non sono state eseguite Full suite/D2/D4: restano ferme come da richiesta.

## Test offline

I test sono in [`tests/test_weight_lab.py`](../../tests/test_weight_lab.py):
verificano dataset a 97 esempi senza overlap con harness/extra, snapshot
identico del JSONL, runner eval/extra/smoke con generatori finti, confronto
report, guardie sul Modelfile/tag originale, comandi dry-run export, check
`25^25`, presenza dei risultati reali e import dei moduli pesanti senza
eseguirli. Nessun torch/transformers/rete/Ollama richiesto.
