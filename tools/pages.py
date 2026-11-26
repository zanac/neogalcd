#!/usr/bin/env python3
"""Make level1_pages.txt from tile logs of tools/mame (lines 'tile count', tile
in hex): the pages of 256 tiles used, then whole 1024-tile blocks around the
busiest ones while places are left (128 in the CD sprite memory)."""
import sys
used = {}
for f in sys.argv[1:]:
    for l in open(f):
        t = int(l.split()[0], 16)
        used[t >> 8] = used.get(t >> 8, 0) + 1
# not in the logs (their writes are not seen by the logger): the level end
# picture of the first girl, tiles 0x71000 + 0..0x4E8, and its blank tile 0x70000
pages = set(used) | {0x700, 0x710, 0x711, 0x712, 0x713, 0x714}
for p in sorted(used, key=lambda p: -used[p]):
    for q in range(p & ~3, (p & ~3) + 4):
        if len(pages) < 128:
            pages.add(q)
print('# Sprite tiles for the level 1 proof of concept, in pages of 256 tiles')
print('# (page = tile >> 8), made by tools/pages.py from tile logs of MAME runs')
print('# (attract, title, girl select, level 1 played, its attract demo, its end).')
ps = sorted(pages)
for i in range(0, len(ps), 16):
    print(' '.join('%03x' % p for p in ps[i:i + 16]))
