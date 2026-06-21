"""STSC script text extractor / re-injector (Aquaplus "STSC" / CSTS format).

Used by Mask of Deception / Mask of Truth, whose displayed text is stored INLINE
in the scripts of ENG/ScriptEvent.sdat (unlike Prelude, which uses DataBase2).

Ported from AquaPlusEditor/CSTS.cs (marcussacana): string pointers are u32 values
that follow a u16 opcode in 0x50..0x53; on export the string table is rebuilt at
the end of the code and every pointer is repointed.

  python csts.py extract <ScriptEvent_dir> <tl_dir>
  python csts.py apply   <ScriptEvent_dir> <tl_dir> <out_dir>
  python csts.py stats   <tl_dir>
"""
import json
import os
import struct
import sys

sys.stdout.reconfigure(encoding='utf-8')

SIG = b'\x00Edited With AquaPlusEditor\x00'


def u16(d, o): return struct.unpack_from('<H', d, o)[0]
def u32(d, o): return struct.unpack_from('<I', d, o)[0]


def is_utf8(b):
    return (b >> 4 == 0xE and 3 <= (b & 0xF) <= 8) or b == 0xC3 or (0x41 <= b <= 0x7A)


def write_pos(d):
    p = d.find(SIG)
    return p if p >= 0 else len(d)


def import_offsets(d):
    """Return the list of pointer positions (each holds a u32 string offset)."""
    n = len(d)
    str_start = write_pos(d)
    started = False
    i = str_start - 3
    while i >= 0:
        if i + 5 >= n:                 # keep d[i+3..i+5] in bounds
            i -= 1
            continue
        if not started:
            if not is_utf8(d[i]):
                i -= 1
                continue
            started = True
        if u16(d, i) != 0x31:
            i -= 1
            continue
        if d[i + 5] != 0 and d[i + 4] == 0:
            str_start = i + 5
        elif d[i + 2] == 0x01 and is_utf8(d[i + 3]):
            str_start = i + 3
        break
    force_table = str_start != n

    offpos = []
    i = 0
    while i < n - 2:
        if not (0x50 <= u16(d, i) <= 0x53):
            i += 1
            continue
        op = i + 2
        if op + 4 > n:                 # no room for a 4-byte offset
            i += 1
            continue
        off = u32(d, op)
        if off >= n or off < i or (str_start != n and d[off - 1] > 0x01) or d[off] == 0:
            i += 1
            continue
        add = True
        if off < str_start:
            if force_table:
                add = False
            elif str_start == n:
                if off + 1 >= n or not is_utf8(d[off]) or not is_utf8(d[off + 1]):
                    add = False
                else:
                    str_start = off
            elif off + 1 < n and is_utf8(d[off]) and is_utf8(d[off + 1]):
                str_start = off
            else:
                add = False
        if add:
            offpos.append(op)
        i += 6
    return offpos


def read_str(d, off):
    end = d.index(b'\x00', off)
    return d[off:end]


def export(d, offpos, new_bytes):
    """Rebuild the script with `new_bytes[k]` for pointer k. Keeps the code,
    appends a fresh string table, repoints every pointer."""
    wp = write_pos(d)
    out = bytearray(d[:wp])
    table = bytearray(SIG)
    offsets = []
    for bs in new_bytes:
        offsets.append(wp + len(table))
        table += bs + b'\x00'
    for k, op in enumerate(offpos):
        if wp == len(d):                      # first edit: blank the old inline string
            o = u32(d, op)
            e = d.index(b'\x00', o)
            out[o:e] = b'\x00' * (e - o)
        struct.pack_into('<I', out, op, offsets[k])
    return bytes(out) + bytes(table)


def extract(src_dir, tl_dir):
    os.makedirs(tl_dir, exist_ok=True)
    files = sorted(f for f in os.listdir(src_dir) if f.upper().endswith('.BIN'))
    nfiles = nlines = 0
    for fn in files:
        d = open(os.path.join(src_dir, fn), 'rb').read()
        if d[:4] != b'STSC':
            continue
        offpos = import_offsets(d)
        lines = []
        for k, op in enumerate(offpos):
            raw = read_str(d, u32(d, op))
            lines.append({"id": k, "en": raw.decode('utf-8', 'replace'), "pt": ""})
        out = {"file": fn, "lines": lines}
        with open(os.path.join(tl_dir, fn.replace('.BIN', '.json').replace('.bin', '.json')),
                  'w', encoding='utf-8') as g:
            json.dump(out, g, ensure_ascii=False, indent=1)
        nfiles += 1
        nlines += len(lines)
    print(f"extracted {nfiles} scripts / {nlines} lines -> {tl_dir}")


def apply(src_dir, tl_dir, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    files = sorted(f for f in os.listdir(src_dir) if f.upper().endswith('.BIN'))
    changed = copied = 0
    for fn in files:
        d = open(os.path.join(src_dir, fn), 'rb').read()
        tl = os.path.join(tl_dir, fn.replace('.BIN', '.json').replace('.bin', '.json'))
        if d[:4] != b'STSC' or not os.path.exists(tl):
            open(os.path.join(out_dir, fn), 'wb').write(d)
            copied += 1
            continue
        offpos = import_offsets(d)
        pt = {ln["id"]: ln.get("pt", "") for ln in json.load(open(tl, encoding='utf-8'))["lines"]}
        new_bytes, n = [], 0
        for k, op in enumerate(offpos):
            t = pt.get(k, "")
            if t.strip():
                new_bytes.append(t.replace('\r\n', '\n').replace('\n', '\\n').encode('utf-8'))
                n += 1
            else:
                new_bytes.append(read_str(d, u32(d, op)))    # keep original bytes
        open(os.path.join(out_dir, fn), 'wb').write(export(d, offpos, new_bytes))
        changed += 1 if n else 0
    print(f"apply done -> {out_dir} ({changed} scripts translated, {copied} passthrough)")


def stats(tl_dir):
    files = [f for f in os.listdir(tl_dir) if f.endswith('.json') and not f.startswith('_')]
    total = done = 0
    for fn in files:
        for ln in json.load(open(os.path.join(tl_dir, fn), encoding='utf-8'))["lines"]:
            if ln["en"].strip():
                total += 1
                if ln.get("pt", "").strip():
                    done += 1
    pct = (done / total * 100) if total else 0
    print(f"translation progress: {done}/{total} lines ({pct:.1f}%) across {len(files)} scripts")


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else ''
    if cmd == 'extract':
        extract(sys.argv[2], sys.argv[3])
    elif cmd == 'apply':
        apply(sys.argv[2], sys.argv[3], sys.argv[4])
    elif cmd == 'stats':
        stats(sys.argv[2])
    else:
        print(__doc__)
