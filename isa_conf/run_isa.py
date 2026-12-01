#!/usr/bin/env python3
"""V-R1: riscv-arch-test 2.7.4 (riscv-non-isa/riscv-arch-test, tag 2.7.4, its references/*.reference_output signatures) on the CPU simulator of this repository.
Each test source is compiled for its extension (-march per extension so that the assembler does not turn the instruction under test into a compressed one),
loaded at the CPU boot address, run on obj/Vcv32e40p_top until the halt store, and the signature (begin_signature..end_signature of the 2 MiB dump)
is compared word by word with the reference.
usage: isa_conf/run_isa.py <riscv-arch-test dir> [ext ...]      ext: I M C F (default all)    env: ISA_OUT (default .scratch/isa), ISA_ONLY (comma-separated test names), TEST_SIM, TOOL (default /usr/bin/riscv64-unknown-elf-), ISA_MAXCYC, ISA_JOBS
The test suite is downloaded by the user into a fresh directory (git clone --depth 1 --branch 2.7.4 https://github.com/riscv-non-isa/riscv-arch-test.git); it is not part of this repository.
Test flags: -DPRIV_MISA_S=0 -DPRIV_MISA_U=0 (machine mode only)."""
import os, re, struct, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

W = Path(__file__).resolve().parent.parent
A = Path(sys.argv[1]).resolve()
EXT = sys.argv[2:] or ['I', 'M', 'C', 'F']
O = Path(os.environ.get('ISA_OUT', W / '.scratch' / 'isa')); O.mkdir(parents=True, exist_ok=True)
SIM = os.environ.get('TEST_SIM', str(W / 'obj_isa/Vcv32e40p_top'))   # build: MDIR=obj_isa MEMSZ=0x4000000 ./build_sim.sh (a 64 MiB flat memory: some branch tests have 1.7 MB of code)
TOOL = os.environ.get('TOOL', '/usr/bin/riscv64-unknown-elf-')
MAXC = os.environ.get('ISA_MAXCYC', '2000000')
MARCH = {'I': 'rv32i_zicsr', 'M': 'rv32im_zicsr', 'C': 'rv32ic_zicsr', 'F': 'rv32if_zicsr'}
SUITE = A / 'riscv-test-suite' / 'rv32i_m'

def sh(*a, **k): return subprocess.run(a, capture_output=True, text=True, **k)

def one(ext, src):
    name = src.stem; d = O / ext; d.mkdir(exist_ok=True)
    elf = d / f'{name}.elf'
    opts = ['-static', '-mno-relax', '-mcmodel=medany', '-fvisibility=hidden', '-nostdlib', '-nostartfiles', '-DXLEN=32', '-DFLEN=32', '-DPRIV_MISA_S=0', '-DPRIV_MISA_U=0',
            f'-I{SUITE.parent / "env"}', f'-I{W / "isa_conf"}', f'-T{W / "isa_conf" / "link.ld"}']
    c = sh(TOOL + 'gcc', f'-march={MARCH[ext]}', '-mabi=ilp32', *opts, str(src), '-o', str(elf))
    patched = False
    if c.returncode and 'illegal operands `la x0,' in c.stderr:
        # binutils 2.42 rejects the pseudo-instruction `la x0,label` that the test macro TEST_JALR_OP expands to for rd = x0: preprocess, replace it by the two
        # instructions it stands for (auipc x0 / addi x0, results discarded), assemble the result. The test is reported as PASS-PATCHED, not PASS.
        pre = sh(TOOL + 'gcc', '-E', '-x', 'assembler-with-cpp', f'-march={MARCH[ext]}', '-mabi=ilp32', *[o for o in opts if o.startswith(('-D', '-I'))], str(src))
        s = d / f'{name}.patched.S'; s.write_text(re.sub(r'\bla\s+x0\s*,\s*[^\s;]+', 'auipc x0, 0; addi x0, x0, 0', pre.stdout))
        c = sh(TOOL + 'gcc', f'-march={MARCH[ext]}', '-mabi=ilp32', *opts, '-x', 'assembler', str(s), '-o', str(elf)); patched = True
    if c.returncode: return ext, name, 'COMPILE-FAIL', c.stderr.strip().splitlines()[-1][:120] if c.stderr.strip() else ''
    def symbols():
        sym = {}
        for l in sh(TOOL + 'nm', str(elf)).stdout.splitlines():
            p = l.split()
            if len(p) == 3 and p[2] in ('begin_signature', 'end_signature', 'mtrampoline'): sym[p[2]] = int(p[0], 16)
        return sym
    sym = symbols()
    if 'begin_signature' not in sym or 'end_signature' not in sym: return ext, name, 'NO-SIGNATURE-SYMBOLS', ''
    e = elf.read_bytes(); m = bytearray()
    phoff = struct.unpack_from('<I', e, 28)[0]; sz, num = struct.unpack_from('<HH', e, 42)
    for i in range(num):
        typ, off, va, pa, fs, ms, fl, al = struct.unpack_from('<8I', e, phoff + i * sz)
        if typ == 1 and fs:
            if len(m) < pa + fs: m.extend(bytes(pa + fs - len(m)))
            m[pa:pa + fs] = e[off:off + fs]
    img, dump = d / f'{name}.img', d / f'{name}.dump'; img.write_bytes(m)
    if dump.exists(): dump.unlink()
    r = subprocess.run([SIM, str(img), str(dump), MAXC], capture_output=True, text=True, env=dict(os.environ, SIM_NO_TRAP_GUARD='1'))
    if not dump.exists() or 'DONE' not in r.stdout: return ext, name, 'NO-HALT', f'no halt within {MAXC} cycles'
    s = dump.read_bytes()[sym['begin_signature']:sym['end_signature']]
    got = [f'{w:08x}' for w in struct.unpack(f'<{len(s) // 4}I', s)]
    ref = (SUITE / ext / 'references' / f'{name}.reference_output').read_text().split()
    if got == ref:
        return ext, name, 'PASS-PATCHED' if patched else 'PASS', f'{len(ref)} words' + (' (source patched: la x0)' if patched else '')
    bad = [i for i in range(max(len(got), len(ref))) if i >= len(got) or i >= len(ref) or got[i] != ref[i]]
    return ext, name, 'MISMATCH', f'{len(bad)} of {len(ref)} words differ, first at word {bad[0]}: got {got[bad[0]] if bad[0] < len(got) else None} expected {ref[bad[0]] if bad[0] < len(ref) else None}'

jobs = []
for ext in EXT:
    for s in sorted((SUITE / ext / 'src').glob('*.S')):
        if not os.environ.get('ISA_ONLY') or s.stem in os.environ['ISA_ONLY'].split(','): jobs.append((ext, s))
with ThreadPoolExecutor(int(os.environ.get('ISA_JOBS', '4'))) as ex: res = list(ex.map(lambda j: one(*j), jobs))
out = O / 'results.txt'
with open(out, 'w') as f:
    for ext, name, st, note in res: f.write(f'{st:<22} {ext} {name:<28} {note}\n')
from collections import Counter
for ext in EXT:
    c = Counter(st for e, n, st, _ in res if e == ext); print(f'{ext}: {sum(c.values())} tests: ' + ', '.join(f'{k} {v}' for k, v in sorted(c.items())))
bad = [r for r in res if r[2] not in ('PASS', 'PASS-PATCHED')]
for ext, name, st, note in bad[:40]: print(f'  {st} {ext}/{name}: {note}')
print(f'{len(res) - len(bad)}/{len(res)} PASS   (details: {out})')
sys.exit(1 if bad else 0)
