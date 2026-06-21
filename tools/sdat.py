"""Aquaplus .sdat / .pak container (un)packer  [decrypted containers only].

Layout (little-endian):
  0x00  "Filename    " (12 bytes)
  0x0C  u32 name_sec_size  (relative to 0x10)
  0x10  u32[count] name_offsets (relative to 0x10); count = name_offsets[0] / 4
  ...   null-terminated names
  pad   to "Pack        " at 0x10 + name_sec_size
  +0x0C u32 pack_table_size
  +0x10 u32 count
  +0x14 (u32 offset, u32 size) * count   (offsets absolute into this file)
  data  concatenated payloads

unpack: writes every inner file + an index.json (preserves order + names).
repack: rebuilds a container from a folder's index.json (same layout, fixes
        offsets/sizes; data is re-concatenated so payload sizes may differ).
"""
import json
import os
import struct
import sys

NAME_MAGIC = b'Filename    '
PACK_MAGIC = b'Pack        '


def u32(b, o):
    return struct.unpack_from('<I', b, o)[0]


def aln(n, a):
    return (n + a - 1) & ~(a - 1)


def unpack(path, outdir):
    with open(path, 'rb') as f:
        data = f.read()
    assert data[:12] == NAME_MAGIC, f"bad magic: {data[:12]!r}"
    name_sec_end = u32(data, 0x0C)          # absolute end-of-names offset
    name0 = u32(data, 0x10)
    count = name0 // 4
    name_offsets = [u32(data, 0x10 + i * 4) for i in range(count)]
    names = []
    for off in name_offsets:
        p = 0x10 + off
        end = data.index(b'\x00', p)
        names.append(data[p:end].decode('utf-8'))

    # Pack magic sits on the next boundary after the names (16 for Prelude/MoT,
    # 8 for Mask of Deception); locate it and detect the container's alignment.
    pack_pos = data.find(PACK_MAGIC, name_sec_end)
    assert pack_pos >= 0, "Pack magic not found"
    pack_count = u32(data, pack_pos + 16)
    assert pack_count == count, f"name/pack count mismatch {count} vs {pack_count}"
    data0 = u32(data, pack_pos + 20)
    table_end = pack_pos + 20 + pack_count * 8
    align = next((a for a in (16, 8, 4, 1)
                  if aln(name_sec_end, a) == pack_pos and aln(table_end, a) == data0), 1)

    os.makedirs(outdir, exist_ok=True)
    index = {"source": os.path.basename(path), "align": align, "files": []}
    ep = pack_pos + 20
    for i in range(count):
        off = u32(data, ep + i * 8)
        size = u32(data, ep + i * 8 + 4)
        name = names[i]
        with open(os.path.join(outdir, name), 'wb') as g:
            g.write(data[off:off + size])
        index["files"].append({"name": name})
    with open(os.path.join(outdir, '_index.json'), 'w', encoding='utf-8') as g:
        json.dump(index, g, ensure_ascii=False, indent=1)
    print(f"unpacked {count} files -> {outdir}")


def repack(indir, outpath):
    with open(os.path.join(indir, '_index.json'), encoding='utf-8') as f:
        index = json.load(f)
    names = [e["name"] for e in index["files"]]
    A = index.get("align", 16)

    pack_count = len(names)

    # --- name section: offset table (count*4) then null-terminated names ---
    name_table_len = pack_count * 4
    name_blob = bytearray()
    name_offsets = []
    cur = name_table_len
    for n in names:
        name_offsets.append(cur)
        nb = n.encode('ascii') + b'\x00'
        name_blob += nb
        cur += len(nb)
    name_table = b''.join(struct.pack('<I', o) for o in name_offsets)
    # absolute end-of-names offset (stored in header @0x0C)
    name_sec_end = 0x10 + name_table_len + len(name_blob)

    pack_pos = aln(name_sec_end, A)
    pack_table_size = 20 + pack_count * 8          # magic+size+count + table
    data_start = aln(pack_pos + pack_table_size, A)

    # --- payloads, each aligned to the container's boundary ---
    payloads = []
    entries = []
    cur = data_start
    for n in names:
        with open(os.path.join(indir, n), 'rb') as g:
            blob = g.read()
        entries.append((cur, len(blob)))
        payloads.append(blob)
        cur += len(blob)
        misalign = aln(cur, A) - cur
        if misalign:
            payloads.append(b'\x00' * misalign)
            cur += misalign

    out = bytearray()
    out += NAME_MAGIC
    out += struct.pack('<I', name_sec_end)
    out += name_table
    out += name_blob
    out += b'\x00' * (pack_pos - name_sec_end)       # pad up to Pack magic
    out += PACK_MAGIC
    out += struct.pack('<I', pack_table_size)
    out += struct.pack('<I', pack_count)
    for off, size in entries:
        out += struct.pack('<II', off, size)
    out += b'\x00' * (data_start - len(out))          # pad up to first payload
    for p in payloads:
        out += p

    with open(outpath, 'wb') as g:
        g.write(out)
    print(f"repacked {pack_count} files -> {outpath} ({len(out)} bytes)")


if __name__ == '__main__':
    if len(sys.argv) < 2 or sys.argv[1] not in ('unpack', 'repack'):
        print("usage: sdat.py unpack <file.sdat> <outdir>")
        print("       sdat.py repack <indir> <out.sdat>")
        sys.exit(1)
    if sys.argv[1] == 'unpack':
        unpack(sys.argv[2], sys.argv[3])
    else:
        repack(sys.argv[2], sys.argv[3])
