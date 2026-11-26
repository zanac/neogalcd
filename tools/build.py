#!/usr/bin/env python3
"""Build a Neo Geo CD image of NEOGAL (level 1 proof of concept) from the MVS
ROM set.

usage: build.py ROMDIR OUTDIR
ROMDIR holds neogal-p1.p1, -s1.s1, -m1.m1, -v1.v1, -c1.c1 .. -c8.c8
OUTDIR gets cd/ (the disc files), neogalcd.iso + neogalcd.cue, and
neogalcd.chd when chdman is installed.
Needs Python 3 with capstone (pip install capstone) and genisoimage or mkisofs.
"""
import json, os, shutil, struct, subprocess, sys, tempfile

ROMDIR, OUT = sys.argv[1], sys.argv[2]

def rom(name):
    with open(os.path.join(ROMDIR, 'neogal-' + name), 'rb') as f:
        return f.read()

def swap16(b):
    out = bytearray(len(b))
    out[0::2] = b[1::2]
    out[1::2] = b[0::2]
    return bytes(out)

BANK_BASE = 0x110000            # where the bank window (0x200000) lives on the CD
OVF_START, OVF_END, OVF_BASE = 0x2EF520, 0x300000, 0x0F2000   # bank tail that does not fit
# (0x2EF520: the level end picture maps, read past 0x2F0000 as one table)

def reloc(v):
    if 0x200000 <= v < OVF_START:
        return v - 0x200000 + BANK_BASE
    if OVF_START <= v < OVF_END:
        return v - OVF_START + OVF_BASE
    return v

def relocate(fixed, bank, refs, extra):
    mem = {0: bytearray(fixed), 0x200000: bytearray(bank)}
    def at(a):
        base = 0x200000 if a >= 0x200000 else 0
        return mem[base], a - base
    n = 0
    for a, v, txt in refs['absrefs']:
        buf, o = at(a)
        pat = struct.pack('>I', v)
        k = buf.find(pat, o + 2, o + 10)
        if k < 0:
            raise SystemExit('operand not found at %06x %s' % (a, txt))
        buf[k:k + 4] = struct.pack('>I', reloc(v))
        n += 1
    for T, cnt in refs['tables'].items():
        T = int(T)
        buf, o = at(T)
        for i in range(cnt):
            v = struct.unpack('>I', buf[o + 4 * i:o + 4 * i + 4])[0]
            if 0x200000 <= v < OVF_END:
                buf[o + 4 * i:o + 4 * i + 4] = struct.pack('>I', reloc(v))
    for a in sorted(set(extra)):        # pointers in the data
        buf, o = at(a)
        v = struct.unpack('>I', buf[o:o + 4])[0]
        if 0x200000 <= v < OVF_END:
            buf[o:o + 4] = struct.pack('>I', reloc(v))
    return bytes(mem[0]), bytes(mem[0x200000]), n

# tools/stub.s, assembled by tools/mkstub.sh
def load_stub(here):
    stub = open(os.path.join(here, 'stub.bin'), 'rb').read()
    sym = {}
    for l in open(os.path.join(here, 'stub.sym')):
        n, v = l.split()
        sym[n] = int(v, 16)
    return stub, sym

# the game's writes of sprite tiles above 0x7FFF: address, bytes there, routine
TILE_SITES = [
    (0x00B614, '3b4100023b40fffe', 't_copy', 'jmp'),
    (0x00A4E0, '3abc00005245', 't_a4e0', 'jsr'),
    (0x00A5C0, '3218d2423a81', 't_a5c0', 'jsr'),
    (0x00BC80, '3abc00006010', 't_bc80', 'jsr'),
    (0x00BC86, '3a8252427000', 't_bc86', 'jsr'),
    (0x00BDAE, '3abc00004e71', 't_bdae', 'jsr'),
    (0x201186, '3a983a985488', 't_201186', 'jsr'),
    (0x201DAE, '3a9a4e713a85', 't_201dae', 'jsr'),
    (0x201DC6, '3a8752473a85', 't_201dc6', 'jsr'),
    (0x202CE6, '3a824e713a83', 't_d2d3', 'jsr'),
    (0x202EDE, '3a824e713a83', 't_d2d3', 'jsr'),
    (0x203066, '3a9a4e713a9a', 't_203066', 'jsr'),
]

def read_pages(here):
    pages = []
    for l in open(os.path.join(here, 'level1_pages.txt')):
        l = l.split('#')[0]
        pages += [int(x, 16) for x in l.split()]
    assert len(pages) == len(set(pages)) and len(pages) <= 128, len(pages)
    place = {}
    for p in pages:                      # pages that fit where the tiles wrap stay there
        if p < 128:
            place[p] = p
    free = [k for k in range(128) if k not in place.values()]
    for p in pages:
        if p not in place:
            place[p] = free.pop(0)
    return place

STUB_BASE = 0x0F6000
SPLIT = 0x20000                    # bank bytes unpacked by the stub (0x110000-0x12FFFF)

CD_VECTORS = {0x40: 0xC00522, 0x44: 0xC00528, 0x48: 0xC0052E, 0x4C: 0xC00534,
              0x50: 0xC0053A, 0x54: 0xC004F2, 0x58: 0xC004EC, 0x5C: 0xC004E6,
              0x60: 0xC004E0, 0x64: 0xC004DA, 0x6C: 0xC0A3E8}

def main():
    os.makedirs(os.path.join(OUT, 'cd'), exist_ok=True)
    p = swap16(rom('p1.p1'))          # 68000 order
    fixed, bank = p[0x100000:], p[:0x100000]
    files = {}
    here = os.path.dirname(os.path.abspath(__file__))
    work = tempfile.mkdtemp()
    tmp = os.path.join(work, 'p.bin')
    with open(tmp, 'wb') as f:
        f.write(p)
    subprocess.check_call([sys.executable, os.path.join(here, 'trace.py'), tmp], stdout=subprocess.DEVNULL)
    refs = json.load(open(tmp + '.refs.json'))
    # pointer tables in the data
    scan = subprocess.check_output([sys.executable, os.path.join(here, 'ptrscan.py'), tmp, tmp + '.code.pkl'])
    extra = [int(l.split()[0], 16) for l in scan.decode().splitlines()]
    if os.environ.get('NOSCAN'):
        extra = []
    xf = os.path.join(here, 'datarefs.txt')           # found at run time
    if os.path.exists(xf):
        extra += [int(l.split()[0], 16) for l in open(xf) if l.strip() and not l.startswith('#')]
    fixed, bank, n = relocate(fixed, bank, refs, extra)
    shutil.rmtree(work)
    sys.path.insert(0, here)
    import lz4
    stub, sym = load_stub(here)
    place = read_pages(here)
    # tile writes: a jsr (or jmp) to the stub's routine over each
    fixed, bank = bytearray(fixed), bytearray(bank)
    for a, old, name, op in ([] if os.environ.get('NOREMAP') else TILE_SITES):
        buf, o = (bank, a - 0x200000) if a >= 0x200000 else (fixed, a)
        old = bytes.fromhex(old)
        assert buf[o:o + len(old)] == old, hex(a)
        buf[o:o + 6] = bytes.fromhex('4eb9' if op == 'jsr' else '4ef9') + struct.pack('>I', STUB_BASE + sym[name])
    bank = bytes(bank)
    prg = bytearray(fixed)
    tail = bank[OVF_START - 0x200000:].rstrip(b'\xff')
    assert OVF_BASE + len(tail) <= STUB_BASE and set(prg[OVF_BASE:0x100000]) == {0xff}
    prg[OVF_BASE:OVF_BASE + len(tail)] = tail          # tail of the bank
    blob = lz4.compress(bank[:SPLIT])
    stub = bytearray(stub)
    user = struct.unpack('>I', prg[0x124:0x128])[0]    # jmp USER in the header
    stub[sym['blob_len']:sym['blob_len'] + 4] = struct.pack('>I', len(blob))
    stub[sym['check']:sym['check'] + 4] = bank[:4]
    stub[sym['user']:sym['user'] + 4] = struct.pack('>I', user)
    for p, k in place.items():
        stub[sym['pagemap'] + p] = k
    assert sym['blob'] == len(stub)
    end = STUB_BASE + len(stub) + len(blob)
    assert end <= 0x100000, hex(end)
    prg[STUB_BASE:end] = stub + blob
    prg[0x124:0x128] = struct.pack('>I', STUB_BASE)
    # CD interrupts: vertical blank is level 2 (0x68) and the raster timer level 1
    # (0x64), the other way round from the cartridge system. The game's vertical
    # blank handler moves to 0x68; the timer (the game only passes it on to
    # SYSTEM_INT2, a plain rts on the CD) and the CD controller interrupts
    # (vectored, 0x40-0x60) go where the system ROM's own table sends them.
    vblank = prg[0x64:0x68]
    for v, a in CD_VECTORS.items():
        prg[v:v + 4] = struct.pack('>I', a)
    prg[0x68:0x6C] = vblank
    files['NEOGAL.PRG'] = bytes(prg[:end])
    files['BANK.PRG'] = bank[SPLIT:OVF_START - 0x200000]
    # sprites: the pages of tiles in their places. The CD's sprite memory takes, for
    # each pair of bytes of C1 and of C2, C1's two bytes then C2's, each pair the other
    # way round: C1[1] C1[0] C2[1] C2[0]
    c = [rom('c%d.c%d' % (i, i)) for i in range(1, 9)]
    spr = bytearray(0x400000)
    for p, k in place.items():
        pair, t0 = divmod(p * 256, 0x20000)           # 0x20000 tiles per pair of C ROMs
        c1 = c[2 * pair][t0 * 64:(t0 + 256) * 64]
        c2 = c[2 * pair + 1][t0 * 64:(t0 + 256) * 64]
        d = bytearray(len(c1) * 2)
        d[0::4], d[1::4] = c1[1::2], c1[0::2]
        d[2::4], d[3::4] = c2[1::2], c2[0::2]
        spr[k * 0x8000:(k + 1) * 0x8000] = d
    files['NEOGAL.SPR'] = bytes(spr)
    files['NEOGAL.FIX'] = rom('s1.s1')
    files['NEOGAL.Z80'] = rom('m1.m1')[:0x10000]
    files['NEOGAL.PCM'] = rom('v1.v1')[:0x100000]
    # the program after the other files (once it is in, the system ROM uses its
    # vector table), then the rest of the bank window
    ipl = ['NEOGAL.FIX,0,0', 'NEOGAL.Z80,0,0', 'NEOGAL.PCM,0,0', 'NEOGAL.SPR,0,0',
           'NEOGAL.PRG,0,0', 'BANK.PRG,0,%X' % (BANK_BASE + SPLIT)]
    # the system ROM boots a disc only if these start with its strings
    files['CPY.TXT'] = b'Copyright by SNK corporation\x00'
    files['BIB.TXT'] = b'Bibliographiced by SNK corporation\x00'
    files['ABS.TXT'] = b'Abstracted by SNK corporation\x00'
    files['IPL.TXT'] = ('\r\n'.join(ipl) + '\r\n').encode() + b'\x1a'
    for n, d in files.items():
        with open(os.path.join(OUT, 'cd', n), 'wb') as f:
            f.write(d)
    iso = os.path.join(OUT, 'neogalcd.iso')
    mkiso = shutil.which('genisoimage') or shutil.which('mkisofs')
    subprocess.check_call([mkiso, '-quiet', '-iso-level', '1', '-N', '-V', 'NEOGAL',
                           '-copyright', 'CPY.TXT', '-biblio', 'BIB.TXT', '-abstract', 'ABS.TXT',
                           '-o', iso, os.path.join(OUT, 'cd')])
    with open(os.path.join(OUT, 'neogalcd.cue'), 'w') as f:
        f.write('FILE "neogalcd.iso" BINARY\n  TRACK 01 MODE1/2048\n    INDEX 01 00:00:00\n')
    if shutil.which('chdman'):
        subprocess.check_call(['chdman', 'createcd', '-f', '-i', os.path.join(OUT, 'neogalcd.cue'),
                               '-o', os.path.join(OUT, 'neogalcd.chd')],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

main()
