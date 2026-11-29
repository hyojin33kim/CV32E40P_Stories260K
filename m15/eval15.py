#!/usr/bin/env python3
"""P4: accuracy of the hardware numerics on Stories15M, without a tokenizer.
Variants (all built from gen/host_gen.c, which reads the configuration from the model file):
  f   llama2.c fp32 (run.c)                    reference
  q   int8 weights, per-row scale (W8, w8/make_run_w8.py)
  o   Option A: exp2q softmax/SiLU, deferred normalization (opta/run_opta.c)
  qo  Option A + int8 weights                   the hardware configuration
Method (as w8/eval_w8.py): the greedy token stream of the fp32 model is run through every variant teacher-forced; per variant against fp32:
nll_delta = mean NLL increase (nats/token) on the stream tokens, argmax agreement with the stream, logits relative L2.
Prompts are token id lists (no tokenizer): the ids seen in the fp32 greedy story ("Once upon a time , there was a little girl named Lily .").
usage: m15/eval15.py [model=stories15M.bin] [steps=255]"""
import subprocess, sys
from pathlib import Path
import numpy as np

W = Path(__file__).resolve().parent.parent
model = Path(sys.argv[1]) if len(sys.argv) > 1 else W / 'stories15M.bin'
steps = int(sys.argv[2]) if len(sys.argv) > 2 else 255
FIXK = len(sys.argv) > 3 and sys.argv[3] == 'k48'     # Option A with OPTA_K = log2(e)/sqrt(48) instead of the head_size 8 value
O = W / 'm15' / ('results_k48' if FIXK else 'results'); O.mkdir(parents=True, exist_ok=True)
if FIXK: subprocess.run(['python3', str(W / 'm15' / 'make_opta15.py'), '48'], check=True, capture_output=True)
V = 32000
PROMPTS = {'bos': [1], 'once': [1, 9038, 2501, 263, 931], 'girl': [1, 9038, 2501, 263, 931, 29892, 727, 471, 263, 2217, 7826],
           'lily': [1, 365, 2354, 29889]}

def run(*a):
    return subprocess.run([str(x) for x in a], check=True, capture_output=True, text=True).stdout

cc = ['cc', '-O2', '-ffp-contract=off', '-w', '-I', W / 'opta']
variants = {'f': [], 'q': ['-DW8'], 'o': ['-DOPTA'], 'qo': ['-DOPTA', '-DW8']}
for k, fl in variants.items():
    if FIXK and 'OPTA' in ''.join(fl): run('cc', '-O2', '-ffp-contract=off', '-w', '-I', W / 'm15' / 'opta15', *fl, W / 'm15' / 'host_gen15.c', '-lm', '-o', O / f'host_{k}')
    else: run(*cc, *fl, W / 'gen' / 'host_gen.c', '-lm', '-o', O / f'host_{k}')

def lsm(x):
    x = x - x.max(1, keepdims=True)
    return x - np.log(np.exp(x).sum(1, keepdims=True))

res = {k: [] for k in variants if k != 'f'}
for name, ids in PROMPTS.items():
    P = O / name; P.mkdir(exist_ok=True)
    np.array(ids, dtype='<u4').tofile(P / 'prompt.u32')
    run(O / 'host_f', 'free', model, P / 'prompt.u32', steps, P / 'free_f.u32')
    stream = np.fromfile(P / 'free_f.u32', dtype='<u4').astype(int); g0 = len(ids) - 1
    L = {}
    for k in variants:
        run(O / f'host_{k}', 'tf', model, P / 'prompt.u32', P / 'free_f.u32', steps, P / f'tf_{k}.f32', P / f'kv_{k}.f32')
        L[k] = np.fromfile(P / f'tf_{k}.f32', dtype='<f4').reshape(steps, V).astype(np.float64)
    tgt = stream[g0:steps]; idx = np.arange(g0, steps)
    base = lsm(L['f'])[idx, tgt].mean()
    for k in res:
        lq = L[k]
        res[k].append((-lsm(lq)[idx, tgt].mean() + base, (lq[idx].argmax(1) == tgt).mean(),
                       (np.linalg.norm(lq[idx] - L['f'][idx], axis=1) / np.linalg.norm(L['f'][idx], axis=1)).mean()))
    print(f'prompt {name}: {len(ids)} prompt tokens, {len(tgt)} scored steps, fp32 greedy stream starts {stream[:8].tolist()}', flush=True)

names = {'q': 'int8 weights (W8)', 'o': 'Option A' + (' (OPTA_K head_size 48)' if FIXK else ''), 'qo': 'Option A + int8 weights' + (' (OPTA_K 48)' if FIXK else ' (hardware)')}
print(f'\n{model.name}: {len(PROMPTS)} prompts, {steps} steps each, against fp32 llama2.c')
for k in res:
    r = np.array(res[k])
    print(f'  {names[k]:<36} nll_delta {r[:,0].mean():+.4f} (per prompt {np.round(r[:,0], 4).tolist()})  argmax agreement {r[:,1].mean():.3f}  logits rel L2 {r[:,2].mean():.4f}')
