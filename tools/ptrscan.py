#!/usr/bin/env python3
"""Find tables of pointers into the bank window (0x200000-0x2F30D8) in the data
of the NEOGAL program: runs of at least two longs, 4 bytes apart, each a
pointer into the window (or a pointer into the fixed program, or 0), at least
one into the window, none looking like a run of consecutive words; in what
the tracer took for code (tables right after code, loaded with lea, fall
in it) only runs of three that start where a lea points.
usage: ptrscan.py P.BIN CODE.PKL -> prints 'addr value'"""
import struct, sys, pickle

s = open(sys.argv[1], 'rb').read()
IMG = {0: s[0x100000:], 0x200000: s[:0x100000]}
code = pickle.load(open(sys.argv[2], 'rb'))
import json
leat = set(json.load(open(sys.argv[1] + '.refs.json'))['leatargets'])
cb = set()
for a, n in code.items():
    cb.update(range(a, a + n))

def bankptr(v):
    return 0x200000 <= v < 0x2F30D8 and (v & 0xffff) != ((v >> 16) + 1) & 0xffff

def other(v):
    return v == 0 or 0x200 <= v < 0x0F179C

out = []
for base, d in IMG.items():
    n = len(d)
    o = 0
    seen = set()
    for o in range(0, n - 7, 2):
        a = base + o
        if a in seen:
            continue
        run = []
        k = o
        while k + 4 <= n:
            v = struct.unpack('>I', d[k:k + 4])[0]
            if bankptr(v):
                run.append((base + k, v))
            elif other(v):
                run.append((base + k, None))
            else:
                break
            k += 4
        # trim zeros/fixed pointers at the ends
        while run and run[-1][1] is None:
            run.pop()
        while run and run[0][1] is None:
            run.pop(0)
        hits = [r for r in run if r[1] is not None]
        # inside what the tracer took for code (tables right after code fall in
        # it), only longer runs
        incode = any(r[0] in cb for r in run)
        if incode and run[0][0] not in leat:
            continue
        if len(hits) >= (3 if incode else 2):
            for r in run:
                seen.add(r[0])
            out += hits
for a, v in sorted(set(out)):
    print('%06x %06x' % (a, v))
