"""Parse the Aquaplus .fnt font (Steam variant) used by Utawarerumono PttF.

Layout (Steam, little-endian), from AquaPlusEditor/FNT.cs:
  0x00  12-byte magic/name (e.g. "Font        ")
  0x0C  u32 tex_section_offset
  0x10  u32 FontSize  (glyph cell = FontSize x FontSize px)
  0x14  u32 glyph_count
  0x18  glyphs[glyph_count]:  { u32 utf8_be, f32 X, f32 Y }   (X,Y normalised 0..1)
  ...   pad
  tex_section @ tex_section_offset:
    0x00 12-byte name
    +0x0C u32 ? ; +0x10 u32 rgba_byte_len ; +0x1C u16 width, u16 height
    +0x14+? RGBA8888 pixels (width*height*4)
"""
import struct
import sys

sys.stdout.reconfigure(encoding='utf-8')


def u32(b, o): return struct.unpack_from('<I', b, o)[0]
def u16(b, o): return struct.unpack_from('<H', b, o)[0]
def f32(b, o): return struct.unpack_from('<f', b, o)[0]


def parse(path):
    d = open(path, 'rb').read()
    magic = d[:12]
    steam = u32(d, 8) == 0x20202020
    tex_off = u32(d, 0x0C)
    font_size = u32(d, 0x10)
    count = u32(d, 0x14)
    glyphs = []
    p = 0x18
    for i in range(count):
        utf8_be = u32(d, p)
        x = f32(d, p + 4)
        y = f32(d, p + 8)
        # char = utf8 bytes (big-endian packed, strip leading zeros)
        bs = struct.pack('>I', utf8_be).lstrip(b'\x00') or b'\x00'
        try:
            ch = bs.decode('utf-8')
        except UnicodeDecodeError:
            ch = '?'
        glyphs.append((ch, x, y))
        p += 12
    # texture
    tw = u16(d, tex_off + 0x1C)
    th = u16(d, tex_off + 0x1E)
    return {
        'magic': magic, 'steam': steam, 'tex_off': tex_off,
        'font_size': font_size, 'count': count, 'glyphs': glyphs,
        'tex_w': tw, 'tex_h': th, 'size': len(d),
    }


if __name__ == '__main__':
    info = parse(sys.argv[1] if len(sys.argv) > 1 else '../Data/Font.fnt')
    print(f"magic={info['magic']!r} steam={info['steam']}")
    print(f"tex_section_offset=0x{info['tex_off']:x}")
    print(f"FontSize={info['font_size']}  glyph_count={info['count']}")
    print(f"texture atlas: {info['tex_w']} x {info['tex_h']}")
    cell = info['font_size']
    cols = info['tex_w'] // cell if cell else 0
    rows = info['tex_h'] // cell if cell else 0
    print(f"cells: {cols} x {rows} = {cols*rows}  (glyphs use {info['count']})")
    # which Latin-1 / Portuguese accented chars already exist?
    chars = {c for c, _, _ in info['glyphs']}
    need = "áàâãéêíóôõúüçÁÀÂÃÉÊÍÓÔÕÚÜÇ"
    have = [c for c in need if c in chars]
    miss = [c for c in need if c not in chars]
    print(f"accented present: {''.join(have) or '(none)'}")
    print(f"accented MISSING: {''.join(miss)}")
    # sample basic latin presence
    basic = [c for c in "aAeEoOcC" if c in chars]
    print(f"basic latin present (sample): {''.join(basic)}")
    print(f"is '@' a glyph? {'@' in chars}")
