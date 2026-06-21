"""ScriptTextData (DBD) text extractor / re-injector for Utawarerumono PttF.

DBD layout (little-endian), as used by DataBase2.sdat/ScriptTextData_*.bin:
  u32 count
  count * blocklen  u32 string-pointers   (blocklen columns = languages)
  string table (null-terminated UTF-8), starts at 4 + count*blocklen*4

For ScriptTextData the columns are languages: ja, ko, zh, en (4 cols).
We export the EN column as translation source (+ JA as reference) and, on
apply, rewrite ONLY the EN column with the pt-BR text, keeping every other
column byte-identical. All pointers + the string table are rebuilt.

CLI:
  python dbd_text.py extract <DataBase2_dir> <tl_dir>
  python dbd_text.py apply   <DataBase2_dir> <tl_dir> <out_dir>
  python dbd_text.py stats   <tl_dir>
"""
import json
import os
import struct
import sys

sys.stdout.reconfigure(encoding='utf-8')

PREFIX = 'ScriptTextData'


def u32(b, o):
    return struct.unpack_from('<I', b, o)[0]


def parse(data):
    """Return (count, blocklen, ptr_table[count][blocklen], raw_strings[count][blocklen]).
    raw_strings holds the original bytes (without terminator) of each cell."""
    count = u32(data, 0)
    if count == 0 or count > 1_000_000:
        return None
    str_start = u32(data, 4)
    header_bytes = str_start - 4
    if header_bytes <= 0 or header_bytes % count != 0:
        return None
    blocklen = (header_bytes // count) // 4
    if blocklen < 1 or 4 + count * blocklen * 4 != str_start:
        return None
    ptrs, raws = [], []
    for i in range(count):
        row_p, row_s = [], []
        for j in range(blocklen):
            off = u32(data, 4 + (i * blocklen + j) * 4)
            if not (str_start <= off < len(data)):
                return None
            end = data.index(b'\x00', off)
            row_p.append(off)
            row_s.append(data[off:end])
        ptrs.append(row_p)
        raws.append(row_s)
    return count, blocklen, ptrs, raws


def classify(raw_cols):
    """Guess a language label per column from a sample of its byte strings."""
    labels = []
    for col in raw_cols:
        sample = b''.join(col[:40])
        has_kana = any(0xE3 == sample[k] and k + 1 < len(sample) and
                       0x81 <= sample[k + 1] <= 0x83 for k in range(len(sample) - 1))
        has_hangul = b'\xea' in sample or b'\xeb' in sample or b'\xec' in sample or b'\xed' in sample
        nonascii = sum(c > 0x7F for c in sample)
        if nonascii == 0:
            labels.append('en')
        elif has_kana:
            labels.append('ja')
        elif has_hangul:
            labels.append('ko')
        else:
            labels.append('zh')
    # de-duplicate generic labels positionally (ja, ko, zh, en is the known order)
    return labels


def col_for(labels, want):
    return labels.index(want) if want in labels else None


def extract(db_dir, tl_dir):
    os.makedirs(tl_dir, exist_ok=True)
    files = sorted(f for f in os.listdir(db_dir) if f.startswith(PREFIX) and f.endswith('.bin'))
    summary = {"files": 0, "lines": 0, "no_en": []}
    for fn in files:
        data = open(os.path.join(db_dir, fn), 'rb').read()
        parsed = parse(data)
        if not parsed:
            summary["no_en"].append(fn + " (unparsable)")
            continue
        count, blocklen, ptrs, raws = parsed
        cols = [[raws[i][j] for i in range(count)] for j in range(blocklen)]
        labels = classify(cols)
        en = col_for(labels, 'en')
        ja = col_for(labels, 'ja')
        if en is None:
            summary["no_en"].append(fn)
        lines = []
        for i in range(count):
            lines.append({
                "id": i,
                "ref_ja": raws[i][ja].decode('utf-8', 'replace') if ja is not None else "",
                "en": raws[i][en].decode('utf-8', 'replace') if en is not None else "",
                "pt": "",
            })
        out = {
            "file": fn,
            "columns": {lab: idx for idx, lab in enumerate(labels)},
            "target": "en",
            "lines": lines,
        }
        with open(os.path.join(tl_dir, fn.replace('.bin', '.json')), 'w', encoding='utf-8') as g:
            json.dump(out, g, ensure_ascii=False, indent=1)
        summary["files"] += 1
        summary["lines"] += count
    with open(os.path.join(tl_dir, '_summary.json'), 'w', encoding='utf-8') as g:
        json.dump(summary, g, ensure_ascii=False, indent=1)
    print(f"extracted {summary['files']} files / {summary['lines']} lines -> {tl_dir}")
    if summary["no_en"]:
        print(f"  {len(summary['no_en'])} files without an English column (left untranslated)")


def build_dbd(count, blocklen, raws):
    """Rebuild a DBD .bin from raw cell byte-strings; dedups identical cells."""
    str_start = 4 + count * blocklen * 4
    table = bytearray()
    pool = {}  # bytes -> offset

    def intern(bs):
        if bs not in pool:
            pool[bs] = str_start + len(table)
            table.extend(bs)
            table.append(0)
        return pool[bs]

    ptr_bytes = bytearray()
    for i in range(count):
        for j in range(blocklen):
            ptr_bytes += struct.pack('<I', intern(raws[i][j]))
    out = bytearray()
    out += struct.pack('<I', count)
    out += ptr_bytes
    out += table
    return bytes(out)


def apply(db_dir, tl_dir, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    # carry over the container index so sdat.py repack can rebuild the .sdat
    idx = os.path.join(db_dir, '_index.json')
    if os.path.exists(idx):
        import shutil
        shutil.copy(idx, os.path.join(out_dir, '_index.json'))
    files = sorted(f for f in os.listdir(db_dir) if f.endswith('.bin'))
    changed = copied = 0
    for fn in files:
        src = open(os.path.join(db_dir, fn), 'rb').read()
        tl_path = os.path.join(tl_dir, fn.replace('.bin', '.json'))
        parsed = parse(src) if fn.startswith(PREFIX) and os.path.exists(tl_path) else None
        if not parsed:
            open(os.path.join(out_dir, fn), 'wb').write(src)  # passthrough
            copied += 1
            continue
        count, blocklen, ptrs, raws = parsed
        tl = json.load(open(tl_path, encoding='utf-8'))
        target = tl["columns"].get(tl["target"])
        n = 0
        if target is not None:
            for line in tl["lines"]:
                i = line["id"]
                pt = line.get("pt", "")
                if pt and i < count:
                    # the engine uses a literal "\n" (0x5C 0x6E) for line breaks,
                    # never a raw newline; normalize either form the translator used.
                    pt = pt.replace('\r\n', '\n').replace('\n', '\\n')
                    raws[i][target] = pt.encode('utf-8')
                    n += 1
        out = build_dbd(count, blocklen, raws)
        open(os.path.join(out_dir, fn), 'wb').write(out)
        changed += (1 if n else 0)
    print(f"apply done -> {out_dir}  ({changed} files with translations, {copied} passthrough)")


def stats(tl_dir):
    files = [f for f in os.listdir(tl_dir) if f.endswith('.json') and not f.startswith('_')]
    total = done = 0
    for fn in files:
        tl = json.load(open(os.path.join(tl_dir, fn), encoding='utf-8'))
        for ln in tl["lines"]:
            if ln["en"].strip():
                total += 1
                if ln.get("pt", "").strip():
                    done += 1
    pct = (done / total * 100) if total else 0
    print(f"translation progress: {done}/{total} lines ({pct:.1f}%) across {len(files)} files")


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
