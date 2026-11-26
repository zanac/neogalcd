"""LZ4 block compression (greedy), for the boot stub's decoder."""

def compress(src):
    n = len(src)
    out = bytearray()
    table = {}
    anchor = i = 0
    def lens(v):
        b = bytearray()
        while v >= 255:
            b.append(255); v -= 255
        b.append(v)
        return b
    while i + 4 <= n:
        key = src[i:i + 4]
        cand = table.get(key)
        table[key] = i
        if cand is not None and i - cand <= 0xffff:
            m = 4
            while i + m < n and src[cand + m] == src[i + m]:
                m += 1
            lit = i - anchor
            tok = (min(lit, 15) << 4) | min(m - 4, 15)
            out.append(tok)
            if lit >= 15: out += lens(lit - 15)
            out += src[anchor:i]
            off = i - cand
            out += bytes((off & 0xff, off >> 8))
            if m - 4 >= 15: out += lens(m - 4 - 15)
            for k in range(i + 1, min(i + m, n - 3)):
                table[src[k:k + 4]] = k
            i += m
            anchor = i
        else:
            i += 1
    lit = n - anchor
    out.append(min(lit, 15) << 4)
    if lit >= 15: out += lens(lit - 15)
    out += src[anchor:]
    return bytes(out)

def decompress(src):
    out = bytearray(); i = 0
    while i < len(src):
        tok = src[i]; i += 1
        lit = tok >> 4
        if lit == 15:
            while True:
                b = src[i]; i += 1; lit += b
                if b != 255: break
        out += src[i:i + lit]; i += lit
        if i >= len(src): break
        off = src[i] | (src[i + 1] << 8); i += 2
        m = tok & 15
        if m == 15:
            while True:
                b = src[i]; i += 1; m += b
                if b != 255: break
        m += 4
        for _ in range(m): out.append(out[-off])
    return bytes(out)
