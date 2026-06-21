"""Build/install orchestrator for the Utawarerumono pt-BR translation.

Workflow:
  python tools/build.py build      # tl/*.json + game originals -> dist/
  python tools/build.py install    # copy dist/ into the game folder
  python tools/build.py apply      # build + install (one shot)
  python tools/build.py restore    # put the pristine game files back
  python tools/build.py extract    # (re)generate tl/*.json from the game text
  python tools/build.py stats      # translation progress

config.json:
  game_dir      path to the game install, relative to the project root ("..")
  exe_name      main executable file name (auto-detected if a single .exe)
  text_source   where the displayed text lives:
                  "database2"  -> Data/DataBase2.sdat  (Prelude to the Fallen)
                  "scriptevent"-> Data/ENG/ScriptEvent.sdat (Mask of Deception/Truth)

The pristine inputs are cached in work/originals/ and act as the backup, so the
game folder stays clean (no .orig files).
"""
import json
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import sdat
import exe_font

CFG = {}
_cfg_path = os.path.join(PROJECT, 'config.json')
if os.path.exists(_cfg_path):
    CFG = json.load(open(_cfg_path, encoding='utf-8'))

GAME = os.path.abspath(os.path.join(PROJECT, CFG.get('game_dir', '..')))
TL = os.path.join(PROJECT, 'tl')
WORK = os.path.join(PROJECT, 'work')
ORIG = os.path.join(WORK, 'originals')
DIST = os.path.join(PROJECT, 'dist')
REL_TEX = os.path.join('Data', 'ENG', 'Texture', 'font.tex')

# --- text backend selection ---
TEXT_SOURCE = CFG.get('text_source', 'database2')
if TEXT_SOURCE == 'scriptevent':
    import csts as textmod
    TEXT_REL = os.path.join('Data', 'ENG', 'ScriptEvent.sdat')
elif TEXT_SOURCE == 'database2':
    import dbd_text as textmod
    TEXT_REL = os.path.join('Data', 'DataBase2.sdat')
else:
    raise SystemExit(f"unknown text_source {TEXT_SOURCE!r}")
TEXT_NAME = os.path.basename(TEXT_REL)            # e.g. 'ScriptEvent.sdat'
TEXT_STEM = os.path.splitext(TEXT_NAME)[0]        # e.g. 'ScriptEvent'


def exe_name():
    if CFG.get('exe_name'):
        return CFG['exe_name']
    exes = [f for f in os.listdir(GAME) if f.lower().endswith('.exe')]
    if len(exes) == 1:
        return exes[0]
    raise SystemExit(f"set 'exe_name' in config.json (found .exe: {exes})")


def game(rel):
    return os.path.join(GAME, rel)


def ensure_originals():
    os.makedirs(ORIG, exist_ok=True)
    targets = {TEXT_NAME: TEXT_REL, 'font.tex': REL_TEX, 'game.exe': exe_name()}
    for cached, rel in targets.items():
        dst = os.path.join(ORIG, cached)
        if os.path.exists(dst):
            continue
        src = game(rel)
        if cached == 'game.exe':
            _, blocks = exe_font.find_eng_bmf(bytearray(open(src, 'rb').read()))
            n = blocks[4][1] // 20
            if n != 121:
                raise SystemExit(
                    f"O jogo parece já modificado (fonte com {n} glifos, esperado 121).\n"
                    f"  Os originais precisam ser capturados de uma instalacao limpa.\n"
                    f"  Restaure pela Steam: Biblioteca > botao direito no jogo >\n"
                    f"  Propriedades > Arquivos instalados > Verificar integridade.\n"
                    f"  Depois rode o comando de novo.")
        shutil.copy2(src, dst)
        print(f"cached original -> {dst}")


def unpacked_text():
    out = os.path.join(WORK, TEXT_STEM)
    if not os.path.exists(os.path.join(out, '_index.json')):
        sdat.unpack(os.path.join(ORIG, TEXT_NAME), out)
    return out


def build():
    ensure_originals()
    os.makedirs(DIST, exist_ok=True)
    src = unpacked_text()
    pt = os.path.join(WORK, TEXT_STEM + '_pt')
    textmod.apply(src, TL, pt)
    # the container index is needed to repack; carry it over
    idx = os.path.join(src, '_index.json')
    if os.path.exists(idx):
        shutil.copy2(idx, os.path.join(pt, '_index.json'))
    sdat.repack(pt, os.path.join(DIST, TEXT_NAME))
    exe_font.patch(os.path.join(ORIG, 'game.exe'), os.path.join(ORIG, 'font.tex'),
                   os.path.join(DIST, 'game.exe'), os.path.join(DIST, 'font.tex'))
    print(f"\n==> dist ready in {DIST}")
    try:                                  # warn about lines too wide for the textbox
        import linecheck
        if linecheck.check():
            print("  ⚠  quebre as linhas acima com \\n (limite ~775px)")
    except Exception as e:
        print(f"  (linecheck pulado: {e})")


def install():
    need = [TEXT_NAME, 'font.tex', 'game.exe']
    if not all(os.path.exists(os.path.join(DIST, f)) for f in need):
        raise SystemExit("dist incomplete; run 'build' first")
    shutil.copy2(os.path.join(DIST, TEXT_NAME), game(TEXT_REL))
    shutil.copy2(os.path.join(DIST, 'font.tex'), game(REL_TEX))
    shutil.copy2(os.path.join(DIST, 'game.exe'), game(exe_name()))
    print(f"installed translation into {GAME}")
    print("  (set the game's TEXT language to English to see the pt-BR text)")


def apply():
    build()
    install()


def restore():
    ensure_originals()
    shutil.copy2(os.path.join(ORIG, TEXT_NAME), game(TEXT_REL))
    shutil.copy2(os.path.join(ORIG, 'font.tex'), game(REL_TEX))
    shutil.copy2(os.path.join(ORIG, 'game.exe'), game(exe_name()))
    print(f"restored pristine game files in {GAME}")


def extract():
    ensure_originals()
    textmod.extract(unpacked_text(), TL)


def stats():
    textmod.stats(TL)


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else ''
    fns = {'build': build, 'install': install, 'apply': apply,
           'restore': restore, 'extract': extract, 'stats': stats}
    if cmd in fns:
        fns[cmd]()
    else:
        print(__doc__)
