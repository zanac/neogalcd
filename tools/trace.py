#!/usr/bin/env python3
"""Recursive disassembly of the NEOGAL program (68000 view: fixed half at
0x000000, banked half at 0x200000). Prints code coverage, absolute
references into the bank window and indirect jumps."""
import struct, sys, collections
from capstone import Cs, CS_ARCH_M68K, CS_MODE_BIG_ENDIAN, CS_MODE_M68K_000
from capstone import m68k as M

P = open(sys.argv[1], 'rb').read()          # 68000-order P ROM (2 MB)
MEM = {0x000000: P[0x100000:], 0x200000: P[:0x100000]}

def rd(addr, n):
    for base, d in MEM.items():
        if base <= addr < base + len(d) - n + 1:
            return d[addr - base:addr - base + n]
    return None

def valid(a):
    return a % 2 == 0 and rd(a, 2) is not None

md = Cs(CS_ARCH_M68K, CS_MODE_BIG_ENDIAN | CS_MODE_M68K_000)
md.detail = True

code = {}          # addr -> insn
todo = []
indirect = []
absrefs = []       # (insn addr, target, mnemonic text)

def add(a, why=''):
    if valid(a) and a not in code:
        todo.append(a)

entries = set()
for v in range(0x04, 0x100, 4):
    t = struct.unpack('>I', rd(v, 4))[0]
    if valid(t) and t < 0x300000:
        entries.add(t)
for v in (0x122, 0x128, 0x12e, 0x134):
    entries.add(v)
for e in sorted(entries):
    add(e)
extra = [int(x, 0) for x in sys.argv[2:]]
for e in extra:
    add(e)

recent = collections.deque(maxlen=6)
tables = {}
wtables = {}

def ptr_ok(t):
    return valid(t) and (t < 0x0f179c or 0x200000 <= t < 0x2f30d8)

def table_scan(a):
    # lea T,An ... movea.l (An,Dn),Am ... jsr/jmp (Am): T is a table of longs
    for pa in sorted(code):
        pass
    for back in range(2, 24, 2):
        b = a - back
        i = code.get(b)
        if i is None or not i.mnemonic.startswith('lea'):
            continue
        op = i.operands[0]
        T = None
        if op.address_mode in (M.M68K_AM_ABSOLUTE_DATA_LONG, M.M68K_AM_ABSOLUTE_DATA_SHORT):
            T = op.imm
        elif op.address_mode == M.M68K_AM_PCI_DISP:
            T = b + 2 + op.mem.disp
        if T is None:
            continue
        n = 0
        while n < 256:
            d = rd(T + 4 * n, 4)
            if d is None:
                break
            t = struct.unpack('>I', d)[0]
            if not ptr_ok(t):
                break
            add(t)
            n += 1
        tables[T] = n
        return

def in_code_range(v):
    return 0x200 <= v < 0x163d0 or 0x200000 <= v < 0x206bb0

def scan_imm(a, ins):
    if ins.mnemonic.startswith('lea') or ins.mnemonic.startswith('pea'):
        op = ins.operands[0]
        v = None
        if op.address_mode in (M.M68K_AM_ABSOLUTE_DATA_LONG, M.M68K_AM_ABSOLUTE_DATA_SHORT):
            v = op.imm
        elif op.address_mode == M.M68K_AM_PCI_DISP:
            v = a + 2 + op.mem.disp
        if v is not None:
            leat.add(v)
        if v is not None and in_code_range(v):
            add(v)
    for op in ins.operands:
        if op.type == M.M68K_OP_IMM and in_code_range(op.imm & 0xffffffff) and ins.mnemonic.startswith('move.l'):
            add(op.imm & 0xffffffff)
    for op in ins.operands:
        if op.type == M.M68K_OP_IMM and ins.mnemonic.startswith('move.l'):
            v = op.imm & 0xffffffff
            if ptr_ok(v) and (v < 0x100000 or v >= 0x200000):
                imms.append((a, v))

imms = []
bad = []
leat = set()

def word_table(T):
    # movew (T,pc,dn),dn ; jmp (T,pc,dn): word offsets from T
    first = None
    n = 0
    while first is None or T + 2 * n < first:
        d = rd(T + 2 * n, 2)
        if d is None:
            break
        o = struct.unpack('>h', d)[0]
        if o <= 0 or o % 2:
            break
        add(T + o)
        first = T + o if first is None else min(first, T + o)
        n += 1
    tables[T] = n
BR = {'bra', 'bsr', 'jmp', 'jsr', 'rts', 'rte', 'rtr'}

while todo:
    a = todo.pop()
    while valid(a) and a not in code:
        buf = rd(a, 10) or rd(a, 8) or rd(a, 6) or rd(a, 4) or rd(a, 2)
        ins = next(md.disasm(buf, a, 1), None)
        if ins is None:
            break
        try:
            ins.operands
        except Exception:
            bad.append(a)
            break
        code[a] = ins
        mn = ins.mnemonic.split('.')[0]
        ops = ins.operands
        # absolute operands / immediates into the bank window
        for op in ops:
            v = None
            if op.type == M.M68K_OP_MEM and op.address_mode in (M.M68K_AM_ABSOLUTE_DATA_LONG, M.M68K_AM_ABSOLUTE_DATA_SHORT):
                v = op.imm
            elif op.type == M.M68K_OP_IMM:
                v = op.imm & 0xffffffff
            if v is not None and 0x200000 <= v < 0x300000:
                absrefs.append((a, v, ins.mnemonic + ' ' + ins.op_str))
        scan_imm(a, ins)
        nxt = a + ins.size
        tgt = None
        if mn.startswith('b') and mn not in ('btst', 'bset', 'bclr', 'bchg') or mn.startswith('db'):
            tgt = ops[-1].br_disp.disp + a + 2 if ops and ops[-1].type == M.M68K_OP_BR_DISP else None
        elif mn in ('jmp', 'jsr'):
            op = ops[0]
            if op.type == M.M68K_OP_MEM and op.address_mode == M.M68K_AM_PCI_INDEX_8_BIT_DISP:
                word_table(a + 2 + op.mem.disp)
            if op.type == M.M68K_OP_MEM and op.address_mode in (M.M68K_AM_ABSOLUTE_DATA_LONG, M.M68K_AM_ABSOLUTE_DATA_SHORT):
                tgt = op.imm
            elif op.type == M.M68K_OP_MEM and op.address_mode == M.M68K_AM_PCI_DISP:
                tgt = a + 2 + op.mem.disp
            else:
                indirect.append((a, ins.mnemonic + ' ' + ins.op_str))
                table_scan(a)
        if tgt is not None:
            add(tgt)
        if mn in ('bra', 'jmp', 'rts', 'rte', 'rtr') or ins.mnemonic in ('illegal',):
            break
        a = nxt

def region(a): return 'fix' if a < 0x200000 else 'bank'
cov = collections.Counter()
for a, i in code.items():
    cov[region(a)] += i.size
print('code bytes', dict(cov), 'insns', len(code))
print('abs refs into bank window:', len(absrefs))
for a, v, t in sorted(absrefs):
    print('  %06x -> %06x  %s' % (a, v, t))
print('tables:', len(tables), sum(tables.values()))
print('move.l #ptr immediates:', len(imms))
print('bad decodes:', len(bad), [hex(x) for x in bad[:20]])
print('indirect jumps:', len(indirect))
for a, t in sorted(indirect):
    print('  %06x %s' % (a, t))
import pickle, json
json.dump({'absrefs': absrefs, 'leatargets': sorted(leat), 'tables': {str(k): v for k, v in tables.items()}}, open(sys.argv[1] + '.refs.json', 'w'))
pickle.dump({a: (i.size) for a, i in code.items()}, open(sys.argv[1] + '.code.pkl', 'wb'))
