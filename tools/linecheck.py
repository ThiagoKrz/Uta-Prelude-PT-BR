"""Flag pt-BR lines that are too wide for the game's textbox.

The dialogue font is proportional, so the limit is measured in PIXELS (sum of the
BMFont xadvance of each glyph), not characters. Calibrated from Mask of Truth: the
fullest line that still fits on one row is ~775 px (fontSize 26). Each \n-segment
of a "pt" string must stay under MAX_PX; the textbox shows up to 3 such rows.

  python tools/linecheck.py [max_px]      # report lines over the limit (default 775)
  python tools/linecheck.py --fix         # auto-wrap over-wide lines at word boundaries

Also exposed as check(max_px) for build.py to run automatically.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import exe_font

sys.stdout.reconfigure(encoding='utf-8')

MAX_PX = 775

CFG = json.load(open(os.path.join(PROJECT, 'config.json'), encoding='utf-8'))
GAME = os.path.abspath(os.path.join(PROJECT, CFG.get('game_dir', '..')))


def load_advances():
    exe = os.path.join(PROJECT, 'work', 'originals', 'game.exe')
    if not os.path.exists(exe):
        exe = os.path.join(GAME, CFG['exe_name'])
    d = open(exe, 'rb').read()
    _, blocks = exe_font.find_eng_bmf(bytearray(d))
    chars = exe_font.parse_chars(d, *blocks[4])
    adv = {cid: e[7] for cid, e in chars.items()}
    for acc, (base, _) in exe_font.ACCENTS.items():
        adv.setdefault(ord(acc), adv.get(ord(base), 14))
    return adv


def width(s, adv):
    return sum(adv.get(ord(c), 14) for c in s)


def check(max_px=MAX_PX):
    """Print every over-wide pt line; return the number of offenders."""
    adv = load_advances()
    tl = os.path.join(PROJECT, 'tl')
    offenders = longest = 0
    for fn in sorted(os.listdir(tl)):
        if not fn.endswith('.json') or fn.startswith('_'):
            continue
        for ln in json.load(open(os.path.join(tl, fn), encoding='utf-8')).get('lines', []):
            pt = ln.get('pt', '')
            if not pt.strip():
                continue
            for seg in pt.replace('\\n', '\n').split('\n'):
                w = width(seg, adv)
                longest = max(longest, w)
                if w > max_px:
                    offenders += 1
                    print(f"  linha larga: {fn} [id {ln['id']}] {w}px > {max_px}px: {seg!r}")
    print(f"linecheck: {offenders} linha(s) acima de {max_px}px (mais larga: {longest}px)")
    return offenders


def _wrap(text, adv, target):
    """Greedy word-wrap at `target` px, keeping any existing \\n breaks."""
    out = []
    for seg in text.split('\\n'):
        cur = ''
        for word in seg.split(' '):
            t = (cur + ' ' + word).strip()
            if not cur or width(t, adv) <= target:
                cur = t
            else:
                out.append(cur)
                cur = word
        out.append(cur)
    return '\\n'.join(out)


def fix(target=760, max_px=MAX_PX):
    """Auto-wrap every pt line whose any segment exceeds max_px. Returns count."""
    adv = load_advances()
    tl = os.path.join(PROJECT, 'tl')
    changed = 0
    over3 = []
    for fn in sorted(os.listdir(tl)):
        if not fn.endswith('.json') or fn.startswith('_'):
            continue
        path = os.path.join(tl, fn)
        j = json.load(open(path, encoding='utf-8'))
        dirty = False
        for ln in j.get('lines', []):
            pt = ln.get('pt', '')
            if not pt.strip():
                continue
            if any(width(s, adv) > max_px for s in pt.replace('\\n', '\n').split('\n')):
                new = _wrap(pt, adv, target)
                if new != pt:
                    ln['pt'] = new
                    dirty = True
                    changed += 1
                    if new.count('\\n') >= 3:
                        over3.append(f"{fn}[{ln['id']}]")
        if dirty:
            json.dump(j, open(path, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    msg = f"fix: {changed} linha(s) requebradas (alvo {target}px)"
    if over3:
        msg += f"; revisar (>3 filas): {', '.join(over3)}"
    print(msg)
    return changed


if __name__ == '__main__':
    if '--fix' in sys.argv:
        fix()
    else:
        args = [a for a in sys.argv[1:] if a.isdigit()]
        sys.exit(1 if check(int(args[0]) if args else MAX_PX) else 0)
