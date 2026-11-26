# NEOGAL CD

A Neo Geo CD conversion of **NEOGAL**, the Neo Geo port of Kaneko's Gals Panic (1990).

This is a **proof of concept that covers level 1**. The script in `tools/` builds a bootable CD image from the MVS ROM set. The disc boots on the Neo Geo CDZ system ROM. The title screen, the girl select, the level 1 intro, level 1 itself and the level 1 ending all play with the right graphics. Later levels are not converted yet: the game goes on into level 2, but most of its tiles are not on the disc.

No game data is in this repository. You need the ROM set.

## Build

```
pip install capstone
python3 tools/build.py ROMDIR OUTDIR
```

- `ROMDIR` holds `neogal-p1.p1`, `neogal-s1.s1`, `neogal-m1.m1`, `neogal-v1.v1` and `neogal-c1.c1` … `neogal-c8.c8`.
- `OUTDIR` gets:
  - `cd/`: the disc files;
  - `neogalcd.iso` and `neogalcd.cue`;
  - `neogalcd.chd`, when `chdman` is installed.
- Also needed: `genisoimage` (or `mkisofs`).
- `tools/stub.bin` and `tools/stub.sym` are already built, so the build does not need a 68000 assembler. If you change `tools/stub.s`, rebuild them with `tools/mkstub.sh`, which needs the m68k binutils.

The image was tested in MAME (`neocdz`) and in the Geolith libretro core (Neo Geo CD mode, `geolith_palette=resnet`), and compared with the original cartridge running in Geolith (AES mode).
- The CD loads at 1x speed, so loading takes about 70 seconds.
- On the CD the Select button inserts a coin, as on the AES. Then press Start.

## What the conversion does

The MVS game does not fit the CD hardware as it is. `build.py` changes these things:

1. **Program memory.**
   - The MVS program is 2 MB: a fixed 1 MB at 0x000000 and a 1 MB bank at 0x200000. The CD has 2 MB of RAM at 0x000000–0x1FFFFF, with 64 KB of work RAM at 0x100000, and nothing at 0x200000.
   - So the bank moves to 0x110000. Its last 15 KB (from 0x2EF520) go into free space at the end of the fixed program.
   - The code is disassembled from its entry points (`tools/trace.py`). Every absolute reference into the bank is then relocated, including jump tables. Pointer tables in the data are relocated too: `tools/ptrscan.py` finds them as runs of longs that all point into the bank.
   - The system ROM uses 0x110000–0x12FFFF as its work area while loading, so nothing can be loaded there. That part of the bank is stored LZ4-packed in the fixed program. A small stub (`tools/stub.s`) unpacks it on the first call of USER, and kicks the watchdog while it does (without that, Geolith resets the machine during the unpack).
2. **Load order and vectors.**
   - The program file is loaded after FIX, Z80, PCM and SPR, and the rest of the bank after the program. Loading a program file earlier hangs the loader.
   - On the CD, vertical blank is level 2 (vector 0x68) and the raster timer is level 1 (0x64), the other way round from the MVS. The game's vblank handler moves to 0x68. The other interrupt vectors are set as in the system ROM's own vector table.
   - `CPY.TXT`, `BIB.TXT` and `ABS.TXT` start with the strings the system ROM checks before it boots a disc.
3. **Sprites.**
   - The game uses 0x80000 tiles (64 MB of C ROMs). The CD has 4 MB of sprite RAM, which holds 32768 tiles.
   - Level 1 uses about 92 pages of 256 tiles. These pages, plus neighbouring ones up to 128 pages, are placed in the CD sprite RAM. The page list is `tools/level1_pages.txt`, made by `tools/pages.py` from tile logs recorded in MAME.
   - The game writes tiles to VRAM from twelve places. Each write that can carry a tile above 0x7FFF now calls a remap routine in the stub, which looks the tile's page up in a 4 KB table.
   - Only the tile number changes. The CD ignores the high tile bits in the attribute word.
   - In `NEOGAL.SPR` each 4 bytes hold C1[1] C1[0] C2[1] C2[0]: the CD sprite RAM keeps the plane bytes of each 16-bit word swapped compared with the C ROMs. With the bytes in C ROM order all colours come out wrong.
4. **Sound.** Only the first 1 MB of the V ROM is loaded, the size of the CD's PCM RAM. Samples beyond 1 MB are not on the disc, and the game's music (ADPCM-B) reads past it. Moving the samples it needs and updating the sample table in the M1 driver is still to do.

## Debug options

- `NOSCAN=1`: skip the data pointer scan (relocate only the references found in code).
- `NOREMAP=1`: do not patch the tile writes.

## Known limits

- **Levels:** only level 1. A full conversion needs, for each level, its own pages of tiles and samples, loaded from the CD between levels.
- **Sound:** incomplete, as explained in point 4 above.
- **Level 1 ending:** the full picture of the girl is right. The close-up that follows it shows large solid squares instead of a small zoomed window of the picture, and the Wonder Roulette bonus screen is garbled: its tiles are not in the level 1 pages.
- **Attract demo:** it plays another girl's level, whose tiles are not on the disc, so its picture is wrong.
- **Relocated pointers:** none were left behind in the parts of the game that were played. Untested code paths could still hold a missed pointer, or a data table wrongly taken for pointers.
