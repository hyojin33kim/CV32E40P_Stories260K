#!/usr/bin/env python3
"""V-G1: finds SystemVerilog functions that read module signals other than their arguments (the pattern that Vivado xsim mis-evaluated in vfu.sv rd_ok, E13)
and shows where they are called (continuous assign or procedural).
usage: func_scan.py <work dir with files.tcl and the copied RTL>   (default: the DDR synthesis work dir)    or   func_scan.py <file.sv> ...
Heuristic text scan, not a parser: it lists candidates for a human to read. A function is a candidate when its body uses an identifier that is declared as a
signal/variable in the same file (logic, reg, wire, bit, int ...) and is neither one of its arguments or locals nor a parameter/enum constant."""
import re, sys
from pathlib import Path

KW = set('''function endfunction automatic static input output inout return begin end if else for while case endcase default unique priority logic reg wire bit byte int
integer longint shortint signed unsigned void assign always_comb always_ff always_latch posedge negedge or and not xor foreach break continue repeat do genvar generate
endgenerate localparam parameter typedef struct packed union enum type const var ref'''.split())

def strip(t):
    t = re.sub(r'/\*.*?\*/', ' ', t, flags=re.S)
    t = re.sub(r'//[^\n]*', ' ', t)
    t = re.sub(r'"[^"\n]*"', ' ', t)
    return t

def idents(body):
    body = re.sub(r"\d*\s*'[sS]?[bBoOdDhH]\s*[0-9a-fA-FxXzZ_?]+", ' ', body)   # sized literals
    body = re.sub(r"'[01xXzZ]", ' ', body)
    body = re.sub(r'\$\w+', ' ', body)                                          # system functions
    body = re.sub(r'\w+\s*::', ' ', body)                                       # package scope
    body = re.sub(r'\.\s*\w+', ' ', body)                                       # member / named port
    body = re.sub(r'\b\d+\b', ' ', body)
    return set(re.findall(r'\b[A-Za-z_]\w*\b', body))

def scan(path):
    raw = path.read_text(errors='replace'); t = strip(raw)
    funcs = []
    for m in re.finditer(r'\bfunction\b(.*?)\bendfunction\b', t, flags=re.S):
        txt = m.group(1)
        # header: up to the first ';' outside parentheses
        depth, k = 0, 0
        for k, ch in enumerate(txt):
            if ch == '(': depth += 1
            elif ch == ')': depth -= 1
            elif ch == ';' and depth == 0: break
        header, body = txt[:k], txt[k + 1:]
        pm = re.search(r'(\w+)\s*\(', header)
        name = pm.group(1) if pm else (re.findall(r'\w+', header) or ['?'])[-1]
        args = set()
        if pm:
            plist = header[pm.end():header.rfind(')')]
            for item in re.split(r',(?![^\[]*\])', plist):
                item = item.split('=')[0]
                w = re.findall(r'\b[A-Za-z_]\w*\b', item)
                if w: args.add(w[-1])
        for d in re.finditer(r'\b(?:input|output|inout)\b[^;]*?(\w+)\s*;', body): args.add(d.group(1))
        locs = set()
        for d in re.finditer(r'\b(?:logic|reg|bit|int|integer|byte|longint|shortint|automatic\s+\w+)\b[^;=()]*?\b(\w+)\s*(?:=|;|,)', body): locs.add(d.group(1))
        for d in re.finditer(r'\bfor\s*\(\s*(?:int|integer|genvar)?\s*(\w+)', body): locs.add(d.group(1))
        funcs.append((name, m.start(), m.end(), idents(body) - KW - args - locs - {name}))
    # signals and constants of the file, outside the functions
    outside = t
    for _, s, e, _ in sorted(funcs, key=lambda x: -x[1]): outside = outside[:s] + ' ' * (e - s) + outside[e:]
    consts = set(re.findall(r'\b(?:parameter|localparam)\b[^;=]*?\b(\w+)\s*=', outside))
    for m in re.finditer(r'\benum\b[^{]*\{([^}]*)\}', outside):
        consts |= set(re.findall(r'\b([A-Za-z_]\w*)\s*(?:=[^,}]*)?(?:,|$)', m.group(1)))
    sigs = set()
    if re.search(r'\bpackage\b', t) and not re.search(r'\bmodule\b', t): return [(n, [], {'assign': 0, 'procedural': 0}) for n, _, _, _ in funcs]   # package functions cannot see module signals
    for m in re.finditer(r'\b(?:logic|reg|wire|bit|int|integer|byte)\b([^;()]*?);', outside):
        for part in m.group(1).split(','):
            w = re.findall(r'\b[A-Za-z_]\w*\b', part.split('=')[0])
            if w: sigs.add(w[-1])
    out = []
    for name, s, e, free in funcs:
        cand = sorted((free & sigs) - consts)
        calls = {'assign': 0, 'procedural': 0}
        for c in re.finditer(r'\b' + re.escape(name) + r'\s*\(', outside):
            pre = outside[:c.start()]
            a = pre.rfind('assign'); semi = pre.rfind(';')
            calls['assign' if a != -1 and a > semi else 'procedural'] += 1
        out.append((name, cand, calls))
    return out

def main():
    args = sys.argv[1:]
    if not args or Path(args[0]).is_dir():
        wd = Path(args[0] if args else '/mnt/e/fpga_work/xsim_ddr')
        files = []
        for line in (wd / 'files.tcl').read_text().splitlines():
            if line.startswith('read_verilog'): files.append(wd / line.split()[-1])
    else:
        files = [Path(a) for a in args]
    nfun = nfile = 0; flagged = []
    for f in files:
        if not f.exists(): continue
        nfile += 1
        for name, cand, calls in scan(f):
            nfun += 1
            if cand: flagged.append((f.name, name, cand, calls))
    print(f'scanned {nfile} files, {nfun} functions; {len(flagged)} read module signals other than their arguments:')
    for fn, name, cand, calls in flagged:
        print(f'  {fn}: {name}() reads {", ".join(cand)}; calls in assign: {calls["assign"]}, procedural: {calls["procedural"]}')

if __name__ == '__main__':
    main()
