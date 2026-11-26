#!/bin/sh
# Assemble stub.s into stub.bin and stub.sym (needs m68k binutils);
# build.py uses the two files, so it does not need them.
set -e
cd "$(dirname "$0")"
m68k-linux-gnu-as -m68000 -o /tmp/stub.$$.o stub.s
m68k-linux-gnu-objcopy -O binary /tmp/stub.$$.o stub.bin
m68k-linux-gnu-nm /tmp/stub.$$.o | awk '{print $3, $1}' > stub.sym
rm -f /tmp/stub.$$.o
