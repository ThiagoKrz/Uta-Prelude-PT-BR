"""Explore the STSC script format (Aquaplus / Utawarerumono).

Goal: understand how text strings are stored and referenced so we can
extract -> translate -> repack with strings of DIFFERENT length.

Usage: python explore_stsc.py <file.BIN>
"""
import struct
import sys

sys.stdout.reconfigure(encoding='utf-8')


def u16(b, o): return struct.unpack_from('<H', b, o)[0]
def u32(b, o): return struct.unpack_from('<I', b, o)[0]


def is_text_byte_run(data, start):
    """Decode a null-terminated run starting at `start`; return (text, end) if
    it looks like real text (has at least one multibyte UTF-8 or >=3 ascii letters)."""
    end = start
    while end < len(data) and data[end] != 0:
        end += 1
    raw = data[start:end]
    if not raw:
        return None
    try:
        s = raw.decode('utf-8')
    except UnicodeDecodeError:
        return None
    # heuristic: contains a non-ascii char OR a decent ascii word
    has_multibyte = any(ord(c) > 0x7f for c in s)
    ascii_letters = sum(c.isalpha() and ord(c) < 0x80 for c in s)
    if has_multibyte or ascii_letters >= 3:
        return (s, end)
    return None


def explore(path):
    with open(path, 'rb') as f:
        data = f.read()
    print(f"file: {path}  size: {len(data)} (0x{len(data):x})")
    print(f"magic: {data[:4]!r}")
    # header fields
    for off in (0x04, 0x08):
        print(f"  u32@0x{off:02x} = {u32(data,off)} (0x{u32(data,off):x})")
    # filename
    name_end = data.index(b'\x00', 0x0c)
    print(f"  embedded name: {data[0x0c:name_end]!r}")
    hdr0 = u32(data, 0x04)
    print(f"  bytecode likely starts near 0x{hdr0:x}")

    # scan for text strings
    print("\n--- text strings (offset, len, preceding 6 bytes, text) ---")
    i = 0x20
    strings = []
    while i < len(data):
        if data[i] == 0:
            i += 1
            continue
        res = is_text_byte_run(data, i)
        if res:
            s, end = res
            pre = data[max(0, i-6):i]
            strings.append((i, end - i, s))
            disp = s.replace('\n', '\\n')
            if len(disp) > 60:
                disp = disp[:60] + '...'
            print(f"  0x{i:06x} len={end-i:<4} pre={pre.hex():<12} {disp!r}")
            i = end + 1
        else:
            i += 1
    print(f"\ntotal text strings: {len(strings)}")

    # Look for a pointer table: scan for u32/u16 values that equal string offsets
    str_offsets = {off for off, _, _ in strings}
    print("\n--- searching for pointers to string offsets ---")
    hits_u32 = 0
    for p in range(0x20, len(data) - 4, 1):
        v = u32(data, p)
        if v in str_offsets:
            hits_u32 += 1
    print(f"u32 values matching a string offset (any alignment): {hits_u32}")


if __name__ == '__main__':
    explore(sys.argv[1])
