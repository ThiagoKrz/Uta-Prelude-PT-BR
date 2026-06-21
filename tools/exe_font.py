"""Add pt-BR accented glyphs to the ENG bitmap font of Utawarerumono PttF.

The glyph rects live in a binary BMFont (v3) block embedded in the .exe
(name "KoreanPGDM", 256x256, 121 chars, page = ENG/Texture/font.tex). We:
  * compose each accented glyph from the game's OWN base letter + the game's OWN
    diacritic donor glyph (^ ~ ` " ,) so the marks match the font style exactly,
    painting it into the free bottom band of font.tex;
  * insert BMFont char entries (20 bytes each), keeping the char array SORTED by
    codepoint (the game binary-searches it);
  * shrink the kerning block by 2 pairs per added char so the patched region
    keeps the EXACT same byte length -> nothing else in the .exe shifts.

  python exe_font.py patch <exe> <font.tex> <out_exe> <out_tex> [--preview p.png]
  python exe_font.py verify <exe>
"""
import struct
import sys

import numpy as np
from PIL import Image

import tex_tool as T

sys.stdout.reconfigure(encoding='utf-8')

ACCENTS = {
    'á': ('a', 'acute'), 'à': ('a', 'grave'), 'â': ('a', 'circ'), 'ã': ('a', 'tilde'),
    'é': ('e', 'acute'), 'ê': ('e', 'circ'),
    'í': ('i', 'acute'),
    'ó': ('o', 'acute'), 'ô': ('o', 'circ'), 'õ': ('o', 'tilde'),
    'ú': ('u', 'acute'), 'ü': ('u', 'diaer'),
    'ç': ('c', 'cedilla'),
    'Á': ('A', 'acute'), 'À': ('A', 'grave'), 'Â': ('A', 'circ'), 'Ã': ('A', 'tilde'),
    'É': ('E', 'acute'), 'Ê': ('E', 'circ'),
    'Í': ('I', 'acute'),
    'Ó': ('O', 'acute'), 'Ô': ('O', 'circ'), 'Õ': ('O', 'tilde'),
    'Ú': ('U', 'acute'),
    'Ç': ('C', 'cedilla'),
}

# diacritic kind -> (donor codepoint, mirror-horizontally?)   None = placed below
DONOR = {
    'acute': (0x60, True),    # ` mirrored -> ´
    'grave': (0x60, False),   # `
    'circ': (0x5E, False),    # ^
    'tilde': (0x7E, False),   # ~
    'diaer': (0x22, False),   # "
    'cedilla': (0x2C, None),  # , (placed below the letter)
}

GAP = 1  # px between diacritic and letter


def _all_bmf(d):
    out = []
    i = 0
    while True:
        o = d.find(b'BMF\x03', i)
        if o < 0:
            break
        p = o + 4
        blocks = {}
        try:
            while d[p] in (1, 2, 3, 4, 5):
                t = d[p]
                sz = struct.unpack_from('<I', d, p + 1)[0]
                blocks[t] = (p + 5, sz)
                if t == 5:
                    break
                p = p + 5 + sz
            if 1 in blocks and 4 in blocks:
                nb = blocks[1][0] + 14
                name = d[nb:d.index(b'\x00', nb)].decode('latin1', 'replace')
                body, size = blocks[4]
                mx = my = 0
                for k in range(size // 20):
                    _, x, y, w, h, *_ = struct.unpack_from('<IHHHHhhhBB', d, body + k * 20)
                    mx = max(mx, x + w); my = max(my, y + h)
                out.append((o, blocks, name, mx, my))
        except Exception:
            pass
        i = o + 4
    return out


def find_eng_bmf(d, W=None, H=None):
    """Locate the English BMFont block. Prefers the 'KoreanPGDM' font and, when
    the atlas size is known, the block whose glyph rects fit inside it (the CJK
    blocks are huge and won't fit). Works across Prelude/Mask of Truth/etc."""
    blocks = _all_bmf(d)
    if not blocks:
        raise RuntimeError("ENG BMFont block not found")
    fit = [b for b in blocks if (W is None or b[3] <= W) and (H is None or b[4] <= H)]
    pool = fit or blocks
    for b in pool:
        if b[2] == 'KoreanPGDM':
            return b[0], b[1]
    return pool[0][0], pool[0][1]


def parse_chars(d, body, size):
    return {struct.unpack_from('<IHHHHhhhBB', d, body + k * 20)[0]:
            struct.unpack_from('<IHHHHhhhBB', d, body + k * 20) for k in range(size // 20)}


def trim(g):
    """Crop transparent margins off an RGBA glyph."""
    a = g[..., 3]
    ys = np.where(a.max(axis=1) > 20)[0]
    xs = np.where(a.max(axis=0) > 20)[0]
    if len(ys) and len(xs):
        return g[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    return g


def ink_cx(g):
    xs = np.where(g[..., 3].max(axis=0) > 40)[0]
    return (xs.min() + xs.max()) / 2 if len(xs) else g.shape[1] / 2


def paste(dst, src, x, y):
    h, w = src.shape[:2]
    x = max(0, min(x, dst.shape[1] - w))
    y = max(0, min(y, dst.shape[0] - h))
    a = np.maximum(dst[y:y + h, x:x + w, 3], src[..., 3])
    m = src[..., 3] > dst[y:y + h, x:x + w, 3]
    for c in range(3):
        dst[y:y + h, x:x + w, c][m] = src[..., c][m]
    dst[y:y + h, x:x + w, 3] = a


def drop_tittle(base):
    """Remove the dot of an 'i' so an accent can replace it."""
    a = base[..., 3].max(axis=1) > 40
    # first empty row after the top ink block = under the tittle
    seen = False
    for y in range(len(a)):
        if a[y]:
            seen = True
        elif seen:
            base[:y] = 0
            break
    return base


def compose(base, donor, kind, is_i):
    """base/donor: RGBA crops. Return (glyph_rgba, xoff_delta, yoff_delta)."""
    bh, bw = base.shape[:2]
    if kind == 'cedilla':
        dh, dw = donor.shape[:2]
        out = np.zeros((bh + dh - 2, max(bw, dw), 4), np.uint8)
        bx = (out.shape[1] - bw) // 2
        paste(out, base, bx, 0)
        paste(out, donor, int(round(bx + ink_cx(base) - dw / 2)), bh - 2)
        return out, -bx, 0
    if is_i:
        base = drop_tittle(base.copy())
    dh, dw = donor.shape[:2]
    cw = max(bw, dw)
    out = np.zeros((dh + GAP + bh, cw, 4), np.uint8)
    bx = (cw - bw) // 2
    paste(out, base, bx, dh + GAP)
    paste(out, donor, int(round(bx + ink_cx(base) - dw / 2)), 0)
    return out, -bx, -(dh + GAP)


def patch(exe_path, tex_path, out_exe, out_tex, preview=None):
    d = bytearray(open(exe_path, 'rb').read())
    atlas, _ = T.decode(tex_path)
    H, W = atlas.shape[:2]
    _, blocks = find_eng_bmf(d, W, H)
    ch_body, ch_size = blocks[4]
    kn_body, kn_size = blocks[5]
    chars = parse_chars(d, ch_body, ch_size)

    donors = {cid: trim(atlas[y:y + h, x:x + w].copy())
              for cid in {v[0] for v in DONOR.values()}
              for (_, x, y, w, h, *_) in [chars[cid]]}

    new = [c for c in ACCENTS if ord(c) not in chars and ord(ACCENTS[c][0]) in chars]
    y0 = max(e[2] + e[4] for e in chars.values()) + 2
    penx, peny, rowh = 1, y0, 0
    entries = []
    for c in new:
        base_cid = ord(ACCENTS[c][0])
        _, bx, by, bw, bh, bxo, byo, bxa, bpg, bchnl = chars[base_cid]
        kind = ACCENTS[c][1]
        donor_cid, mirror = DONOR[kind]
        donor = donors[donor_cid]
        if mirror:
            donor = donor[:, ::-1].copy()
        glyph, dxo, dyo = compose(atlas[by:by + bh, bx:bx + bw].copy(), donor,
                                  kind, base_cid in (ord('i'), ord('I')))
        gh, gw = glyph.shape[:2]
        if penx + gw + 1 > W:
            penx = 1; peny += rowh + 2; rowh = 0
        if peny + gh > H:
            raise RuntimeError("atlas free space exhausted")
        atlas[peny:peny + gh, penx:penx + gw] = glyph
        entries.append((ord(c), penx, peny, gw, gh, bxo + dxo, byo + dyo, bxa, bpg, bchnl))
        penx += gw + 1
        rowh = max(rowh, gh)

    n = len(entries)
    # keep the char array SORTED by codepoint (the game binary-searches it)
    all_entries = sorted(list(chars.values()) + entries, key=lambda e: e[0])
    new_chars = b''.join(struct.pack('<IHHHHhhhBB', *e) for e in all_entries)
    keep_pairs = kn_size // 10 - 2 * n
    if keep_pairs < 0:
        raise RuntimeError("not enough kerning pairs to sacrifice")
    new_kern = d[kn_body:kn_body + keep_pairs * 10]

    region_start, region_end = ch_body - 5, kn_body + kn_size
    new_region = struct.pack('<BI', 4, len(new_chars)) + new_chars \
        + struct.pack('<BI', 5, len(new_kern)) + new_kern
    assert len(new_region) == region_end - region_start, "size drift"
    d[region_start:region_end] = new_region

    open(out_exe, 'wb').write(d)
    T.encode(tex_path, atlas, out_tex)
    print(f"added {n} glyphs ({''.join(new)}) -> chars {len(chars)}->{len(chars)+n}, "
          f"kerning {kn_size//10}->{keep_pairs}; exe size kept: {len(d)==len(open(exe_path,'rb').read())}")

    if preview:
        band = atlas[y0 - 2:peny + rowh + 2]
        bg = np.zeros_like(band); bg[..., 0] = 255; bg[..., 2] = 255
        a = band[..., 3:4] / 255.0
        im = (band[..., :3] * a + bg[..., :3] * (1 - a)).astype(np.uint8)
        Image.fromarray(im).resize((im.shape[1] * 4, im.shape[0] * 4), Image.NEAREST).save(preview)
        print(f"  preview -> {preview}")


def verify(exe_path):
    d = open(exe_path, 'rb').read()
    _, blocks = find_eng_bmf(bytearray(d))
    chars = parse_chars(d, *blocks[4])
    have = [c for c in ACCENTS if ord(c) in chars]
    ids = [e[0] for e in chars.values()]
    print(f"ENG BMFont: {len(chars)} chars, sorted={ids==sorted(ids)}, accents: {''.join(have)}")


if __name__ == '__main__':
    if sys.argv[1] == 'patch':
        prev = sys.argv[sys.argv.index('--preview') + 1] if '--preview' in sys.argv else None
        patch(sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5], prev)
    elif sys.argv[1] == 'verify':
        verify(sys.argv[2])
