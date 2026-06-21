"""Decode/encode Aquaplus .tex (Steam) textures, incl. the language font atlas
ENG/Texture/font.tex. Steam .tex: "Texture     " section + u64 + u32 dataLen +
u16 W + u16 H, pixels are RGBA(ABGR) optionally LZSS("LZ77")-compressed.

LZSS (from AquaPlusEditor/TEX.cs): header [magic 'LZ77', u32 rawSize, u32 opCount,
u32 dataOffset]; then (dataOffset-16) flag bytes; then the literal/match stream.
Per op: top flag bit -> match (u8 offset, u8 amount+3, copy from dst[x-offset]),
else literal byte.
"""
import struct
import sys

import numpy as np
from PIL import Image

sys.stdout.reconfigure(encoding='utf-8')

LZ77 = 0x37375A4C


def u16(b, o): return struct.unpack_from('<H', b, o)[0]
def u32(b, o): return struct.unpack_from('<I', b, o)[0]


def lzss_decompress(data, p):
    assert u32(data, p) == LZ77, "bad LZ77 magic"
    size = u32(data, p + 4)
    opcount = u32(data, p + 8)
    data_offset = u32(data, p + 12)
    total_flags = data_offset - 16
    flags = data[p + 16: p + 16 + total_flags]
    dst = bytearray(size)
    x = 0
    sp = p + data_offset
    fi = 0
    FLAGS = 0
    bits = 0
    for _ in range(opcount):
        if bits == 0:
            FLAGS = flags[fi]; fi += 1; bits = 8
        if FLAGS & 0x80:
            off = data[sp]; amt = data[sp + 1] + 3; sp += 2
            for i in range(amt):
                dst[x + i] = dst[x - off + i]
            x += amt
        else:
            dst[x] = data[sp]; sp += 1; x += 1
        FLAGS = (FLAGS << 1) & 0xFF
        bits -= 1
    return bytes(dst)


def lzss_compress(data):
    """Produce an 'LZ77' LZSS stream the game decompressor accepts.
    Mirrors AquaPlusEditor/TEX.cs LZSSCompress (offset 3..255, amount<=offset)."""
    from collections import defaultdict, deque
    n = len(data)
    flags = bytearray()
    out = bytearray()
    pos3 = defaultdict(deque)

    def add_pos(p):
        if p + 3 <= n:
            pos3[bytes(data[p:p + 3])].append(p)

    ops = 0
    cur = 0
    bits = 0
    i = 0
    while i < n:
        if bits == 8:
            flags.append(cur); cur = 0; bits = 0
        match = False
        if i + 3 < n:
            dq = pos3.get(bytes(data[i:i + 3]))
            best = None
            if dq:
                while dq and dq[0] < i - 255:
                    dq.popleft()
                for j in dq:
                    if i - j >= 3:
                        best = j; break
            if best is not None:
                off = i - best
                amt = 0
                pb, pin = best, i
                while pb < i and pin < n and data[pb] == data[pin]:
                    pb += 1; pin += 1; amt += 1
                remaining = min(255, n - i)
                while amt > off or amt >= remaining:
                    amt -= 1
                if amt >= 3:
                    out.append(off); out.append(amt - 3)
                    for k in range(i, i + amt):
                        add_pos(k)
                    i += amt
                    match = True
        if not match:
            add_pos(i)
            out.append(data[i]); i += 1
        if match:
            cur |= (1 << (7 - bits))
        bits += 1; ops += 1
    if bits != 0:
        flags.append(cur)
    header = struct.pack('<IIII', LZ77, n, ops, len(flags) + 16)
    return header + bytes(flags) + bytes(out)


def encode(orig_path, rgba, out_path):
    """Rewrite a Steam .tex with new RGBA pixels, LZSS-compressed."""
    d = bytearray(open(orig_path, 'rb').read())
    h, w = rgba.shape[:2]
    abgr = rgba[..., [2, 1, 0, 3]].copy()        # RGBA -> stored ABGR
    comp = lzss_compress(abgr.tobytes())
    sec_len = 0x20 + len(comp)
    out = bytearray(d[:0x20])
    struct.pack_into('<I', out, 0x0C, sec_len)    # section length
    struct.pack_into('<I', out, 0x18, len(comp))  # tex data length
    struct.pack_into('<H', out, 0x1C, w)
    struct.pack_into('<H', out, 0x1E, h)
    out += comp
    while len(out) % 8 != 0:
        out.append(0)
    orig_sec = u32(d, 0x0C)
    tail_start = (orig_sec + 7) & ~7
    out += d[tail_start:]                          # preserve trailing bytes
    open(out_path, 'wb').write(out)
    return len(out)


def parse(path):
    d = open(path, 'rb').read()
    assert d[:7] == b'Texture', "not a Steam .tex"
    # name(12) + u32 secLen + u64 unk + u32 dataLen + u16 W + u16 H
    data_len = u32(d, 0x18)
    w, h = u16(d, 0x1C), u16(d, 0x1E)
    body = 0x20
    compressed = u32(d, body) == LZ77
    return d, w, h, body, compressed, data_len


def decode(path):
    d, w, h, body, comp, _ = parse(path)
    raw = lzss_decompress(d, body) if comp else d[body:body + w * h * 4]
    arr = np.frombuffer(raw, np.uint8).reshape(h, w, 4)
    # stored ABGR -> RGBA
    rgba = arr[..., [2, 1, 0, 3]].copy()
    return rgba, comp


if __name__ == '__main__':
    path = sys.argv[2] if len(sys.argv) > 2 else 'Data/ENG/Texture/font.tex'
    if sys.argv[1] == 'decode':
        rgba, comp = decode(path)
        h, w = rgba.shape[:2]
        out = sys.argv[3] if len(sys.argv) > 3 else 'rebuilt/font_tex.png'
        # composite on magenta to reveal white glyphs
        bg = np.zeros_like(rgba); bg[..., 0] = 255; bg[..., 2] = 255; bg[..., 3] = 255
        a = rgba[..., 3:4].astype(float) / 255
        comp_img = (rgba[..., :3] * a + bg[..., :3] * (1 - a)).astype(np.uint8)
        Image.fromarray(comp_img).save(out)
        nonempty = int((rgba[..., 3] > 16).sum())
        print(f"{path}: {w}x{h} compressed={comp} nonempty_alpha_px={nonempty}")
        print(f"  preview -> {out}")
