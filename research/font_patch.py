"""Add Portuguese accented glyphs to the Aquaplus .fnt (Steam) font.

Strategy: each accented letter is COMPOSED from the game's own base letter
(copied straight out of the atlas) plus a synthetic diacritic drawn to match the
font's white/alpha ink. New glyphs are placed in fresh cells; the atlas is grown
by a few rows when needed. All glyph Y coords are renormalised to the new height.

  python font_patch.py patch  <Font.fnt> <out.fnt> [--preview preview.png]
  python font_patch.py verify <out.fnt>
"""
import struct
import sys

import numpy as np
from PIL import Image, ImageDraw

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

SS = 4  # supersampling for anti-aliased diacritics


def u32(b, o): return struct.unpack_from('<I', b, o)[0]
def u16(b, o): return struct.unpack_from('<H', b, o)[0]


def load(path):
    d = bytearray(open(path, 'rb').read())
    assert d[:5] == b'Table', "not a Table .fnt"
    fnt = {
        'tex_ptr': u32(d, 0x0C),
        'font_size': u32(d, 0x10),
        'count': u32(d, 0x14),
        'data': d,
    }
    fnt['tex_pos'] = (fnt['tex_ptr'] + 1 + 3) & ~3
    tp = fnt['tex_pos']
    fnt['width'] = u16(d, tp + 0x1C)
    fnt['height'] = u16(d, tp + 0x1E)
    fnt['px'] = tp + 0x20
    glyphs = []
    p = 0x18
    for _ in range(fnt['count']):
        utf8_be = u32(d, p)
        x, y = struct.unpack_from('<ff', d, p + 4)
        bs = struct.pack('>I', utf8_be).lstrip(b'\x00') or b'\x00'
        try:
            ch = bs.decode('utf-8')
        except UnicodeDecodeError:
            ch = None
        glyphs.append([ch, x, y])
        p += 12
    fnt['glyphs'] = glyphs
    return fnt


def atlas(fnt):
    d = fnt['data']
    w, h, px = fnt['width'], fnt['height'], fnt['px']
    return np.frombuffer(bytes(d[px:px + w * h * 4]), dtype=np.uint8).reshape(h, w, 4).copy()


def diacritic_mask(kind, span, fs=32):
    """Return a (fs,fs) uint8 alpha mask for a diacritic over ink x-range `span`."""
    x0, x1 = span
    cx = (x0 + x1) / 2
    lw = max(2.2, (x1 - x0) * 0.16)          # stroke width ~ letter weight
    img = Image.new('L', (fs * SS, fs * SS), 0)
    dr = ImageDraw.Draw(img)
    s = SS

    def L(p, q, w=lw):
        dr.line([p[0] * s, p[1] * s, q[0] * s, q[1] * s], fill=255, width=int(round(w * s)))

    def dot(cxp, cyp, r):
        dr.ellipse([(cxp - r) * s, (cyp - r) * s, (cxp + r) * s, (cyp + r) * s], fill=255)

    halfw = max(3.0, (x1 - x0) * 0.42)
    if kind == 'acute':
        L((cx - halfw * 0.5, 7), (cx + halfw * 0.5, 1.5))
    elif kind == 'grave':
        L((cx - halfw * 0.5, 1.5), (cx + halfw * 0.5, 7))
    elif kind == 'circ':
        L((cx - halfw, 7), (cx, 1.5)); L((cx, 1.5), (cx + halfw, 7))
    elif kind == 'tilde':
        pts = [(cx - halfw, 6), (cx - halfw * 0.4, 2.5), (cx + halfw * 0.2, 5.5), (cx + halfw, 2)]
        for a, b in zip(pts, pts[1:]):
            L(a, b, lw * 0.95)
    elif kind == 'diaer':
        dot(cx - halfw * 0.5, 4, lw * 0.9); dot(cx + halfw * 0.5, 4, lw * 0.9)
    elif kind == 'cedilla':
        # drawn near the bottom of the cell, below the letter
        L((cx, 25.5), (cx, 28.5)); L((cx, 28.5), (cx - halfw * 0.6, 30.5))
    mask = np.array(img.resize((fs, fs), Image.LANCZOS), dtype=np.uint8)
    return mask


def compose(base_cell, base_char, kind, fs=32):
    """base_cell: (fs,fs,4). Returns a new (fs,fs,4) glyph with diacritic added."""
    cell = base_cell.copy()
    a = cell[..., 3]
    ys, xs = np.where(a > 50)
    if len(xs) == 0:
        return cell
    span = (int(xs.min()), int(xs.max()))
    top = int(ys.min())

    # i/I: drop the tittle so the accent doesn't stack on a dot
    if base_char in ('i', 'I') and kind != 'cedilla':
        cut = top + 4
        cell[:cut, :, :] = 0
        a = cell[..., 3]
        ys2, xs2 = np.where(a > 50)
        if len(xs2):
            span = (int(xs2.min()), int(xs2.max()))

    mask = diacritic_mask(kind, span, fs)
    # composite white ink with the mask (take max alpha)
    newa = np.maximum(cell[..., 3], mask)
    ink = mask > cell[..., 3]
    cell[..., 0][ink] = 255
    cell[..., 1][ink] = 255
    cell[..., 2][ink] = 255
    cell[..., 3] = newa
    return cell


# priority order: lowercase first (most frequent in pt-BR), then uppercase
PRIORITY = list("áàâãéêíóôõúüç") + list("ÁÀÂÃÉÊÍÓÔÕÚÇ")


def patch(in_path, out_path, preview=None):
    """Conservative patch: keeps the atlas size and the original glyph table
    bytes untouched; only appends new glyph entries and paints them into the
    existing free cells. This avoids any re-normalisation of existing glyphs."""
    fnt = load(in_path)
    d = fnt['data']
    W, H, FS = fnt['width'], fnt['height'], fnt['font_size']
    cols, rows = W // FS, H // FS
    img = atlas(fnt)

    base_pos = {}
    for ch, x, y in fnt['glyphs']:
        if ch and ch not in base_pos:
            base_pos[ch] = (round(x * W), round(y * H))

    used = fnt['count']
    free = cols * rows - used
    candidates = [c for c in PRIORITY if c not in base_pos and ACCENTS[c][0] in base_pos]
    new_chars = candidates[:free]                      # only as many as fit free cells

    big = img.copy()                                   # SAME dimensions
    composed = []                                      # (char, realX, realY)
    for k, ch in enumerate(new_chars):
        base_char, kind = ACCENTS[ch]
        bx, by = base_pos[base_char]
        glyph = compose(img[by:by + FS, bx:bx + FS], base_char, kind, FS)
        idx = used + k
        rx, ry = (idx % cols) * FS, (idx // cols) * FS
        big[ry:ry + FS, rx:rx + FS] = glyph
        composed.append((ch, rx, ry))

    # original glyph table bytes, kept verbatim; new entries appended after
    orig_table = bytes(d[0x18:fnt['tex_ptr']])
    extra = bytearray()
    for ch, rx, ry in composed:
        utf8_be = int.from_bytes(ch.encode('utf-8'), 'big')
        extra += struct.pack('<Iff', utf8_be, rx / W, ry / H)   # H unchanged

    new_count = used + len(composed)
    gap = bytes(d[fnt['tex_ptr']:fnt['tex_pos']])
    tex_hdr = bytes(d[fnt['tex_pos']:fnt['px']])       # unchanged (same dims)
    trailing = bytes(d[fnt['px'] + W * H * 4:])        # original trailing padding

    new_tex_ptr = 0x18 + len(orig_table) + len(extra)
    out = bytearray()
    out += d[:0x0C]
    out += struct.pack('<I', new_tex_ptr)
    out += struct.pack('<I', FS)
    out += struct.pack('<I', new_count)
    out += orig_table
    out += extra
    out += gap
    out += tex_hdr
    out += big.tobytes()
    out += trailing

    open(out_path, 'wb').write(out)
    skipped = [c for c in PRIORITY if c not in base_pos][len(new_chars):]
    print(f"patched: +{len(composed)} glyphs ({''.join(c for c, _, _ in composed)})")
    print(f"  atlas {W}x{H} (unchanged); glyphs {used} -> {new_count}; free cells {free}; size {len(out)}")
    if skipped:
        print(f"  not enough free cells for: {''.join(skipped)}")

    if preview:
        # crop a strip around the new glyphs for visual check (white-on-magenta)
        y0 = (used // cols) * FS
        strip = big[y0:H].copy()
        bg = np.zeros_like(strip); bg[..., 0] = 255; bg[..., 2] = 255; bg[..., 3] = 255
        af = strip[..., 3:4].astype(float) / 255
        comp = (strip[..., :3].astype(float) * af + bg[..., :3] * (1 - af)).astype(np.uint8)
        Image.fromarray(comp).save(preview)
        print(f"  preview -> {preview}")


def patch_inplace(in_path, out_path, preview=None):
    """Most conservative patch: changes NOTHING structural (same glyph count,
    same tex_ptr, same file size). It repurposes existing CJK glyph slots that
    a pt-BR/EN build never renders: rewrites their UTF8 codepoint to an accented
    letter and repaints their atlas cell. Isolates whether the engine accepts
    any font edit at all (vs. a size/structure check)."""
    fnt = load(in_path)
    d = bytearray(fnt['data'])
    W, H, FS = fnt['width'], fnt['height'], fnt['font_size']
    cols = W // FS
    img = atlas(fnt)

    base_pos = {}
    for ch, x, y in fnt['glyphs']:
        if ch and ch not in base_pos:
            base_pos[ch] = (round(x * W), round(y * H))

    wanted = [c for c in PRIORITY if c not in base_pos and ACCENTS[c][0] in base_pos]

    # victims: CJK ideograph glyphs (U+3400..U+9FFF), taken from the END of the
    # table (least-common tail), never used by Latin text.
    victims = [i for i, (ch, _, _) in enumerate(fnt['glyphs'])
               if ch and 0x3400 <= ord(ch[0]) <= 0x9FFF]
    victims = victims[::-1][:len(wanted)]

    composed = []
    sacrificed = []
    for ch, vi in zip(wanted, victims):
        base_char, kind = ACCENTS[ch]
        bx, by = base_pos[base_char]
        glyph = compose(img[by:by + FS, bx:bx + FS], base_char, kind, FS)
        # repaint this glyph's existing cell
        gx, gy = round(fnt['glyphs'][vi][1] * W), round(fnt['glyphs'][vi][2] * H)
        img[gy:gy + FS, gx:gx + FS] = glyph
        # rewrite its codepoint in the glyph table (12 bytes/entry @ 0x18)
        utf8_be = int.from_bytes(ch.encode('utf-8'), 'big')
        struct.pack_into('<I', d, 0x18 + vi * 12, utf8_be)
        composed.append(ch)
        sacrificed.append((vi, fnt['glyphs'][vi][0]))

    # write back the (same-size) pixel block
    d[fnt['px']:fnt['px'] + W * H * 4] = img.tobytes()
    assert len(d) == len(fnt['data']), "size changed!"
    open(out_path, 'wb').write(d)
    print(f"in-place patch: {len(composed)} accents ({''.join(composed)}); file size UNCHANGED ({len(d)})")
    print(f"  sacrificed CJK slots: {[c for _, c in sacrificed]}")


def verify(path):
    fnt = load(path)
    chars = {g[0] for g in fnt['glyphs']}
    have = [c for c in ACCENTS if c in chars]
    miss = [c for c in ACCENTS if c not in chars]
    print(f"glyphs={fnt['count']} atlas={fnt['width']}x{fnt['height']}")
    print(f"accented present ({len(have)}): {''.join(have)}")
    print(f"accented missing: {''.join(miss) or '(none)'}")


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else ''
    if cmd == 'patch':
        prev = None
        if '--preview' in sys.argv:
            prev = sys.argv[sys.argv.index('--preview') + 1]
        patch(sys.argv[2], sys.argv[3], prev)
    elif cmd == 'inplace':
        patch_inplace(sys.argv[2], sys.argv[3])
    elif cmd == 'verify':
        verify(sys.argv[2])
    else:
        print(__doc__)
