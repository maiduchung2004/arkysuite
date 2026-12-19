# PyInstaller: one program for the shared window and all tools, dist\Arkysuite\Arkysuite.exe. Used by build_exe.bat.
# The tools stay plain .py files inside the package; the .exe runs them in place of Python (hub.py, run_script).
import ast
import glob
import importlib.metadata
import importlib.util
import os
import py_compile
import shutil
import sys

TOOLS = {'secret-shop': ('app.py', 'e7bot.py', 'i18n.py', 'ocr.py', 'planner.py'),
         'auto-repeat-battle': ('app.py', 'i18n.py', 'arb.py'),
         'draft-helper': ('advisor.py', 'app.py', 'art.py', 'gamewin.py', 'i18n.py', 'record.py', 'speed.py', 'stove.py', 'tracker.py', 'train.py',
                          'vision.py', 'watch.py', 'widgets.py'),
         'gear-check': ('app.py', 'i18n.py', 'score.py'),
         'idle-forge': ('app.py', 'forge.py', 'i18n.py'),
         'auto-labyrinth': ('app.py', 'i18n.py', 'laby.py', 'laby_ui_style.py', 'routes.py')}
code = [(f'{tool}/{name}', tool) for tool, names in TOOLS.items() for name in names] + [(f, 'shared') for f in glob.glob('shared/*.py')]
datas = code + [
    ('assets/*.png', 'assets'), ('assets/*.wav', 'assets'), ('assets/arkysuite.ico', 'assets'), ('assets/*.ttf', 'assets'),
    ('secret-shop/assets/*.png', 'secret-shop/assets'), ('secret-shop/assets/*.npz', 'secret-shop/assets'),
    ('secret-shop/assets/ui/*.png', 'secret-shop/assets/ui'),
    ('auto-repeat-battle/assets', 'auto-repeat-battle/assets'),
    ('idle-forge/assets', 'idle-forge/assets'),
    ('auto-labyrinth/assets/*.png', 'auto-labyrinth/assets'),
    ('draft-helper/assets/labels', 'draft-helper/assets/labels'), ('draft-helper/assets/icons', 'draft-helper/assets/icons'),
    ('draft-helper/assets/*.wav', 'draft-helper/assets'),
    ('draft-helper/assets/heroes.json', 'draft-helper/assets'), ('draft-helper/assets/items.json', 'draft-helper/assets'),
    ('draft-helper/data/model.npz', 'draft-helper/data'), ('draft-helper/data/gear.json', 'draft-helper/data'),
    ('draft-helper/data/speed.json', 'draft-helper/data'),
    ('shared/maatouch', 'shared/maatouch'),         # MaaTouch: fast taps in emulators (Apache-2.0, see its README.md)
]

# Modules the tools import: PyInstaller cannot see them in data files
own = {os.path.splitext(os.path.basename(f))[0] for f, _ in code}
wanted = {'win32timezone'}      # pywin32 imports it at run time; the AST scan below cannot see it
for path, _ in code:
    with open(path, encoding='utf-8') as f:
        for node in ast.walk(ast.parse(f.read())):
            if isinstance(node, ast.Import):
                wanted |= {a.name for a in node.names}
            elif isinstance(node, ast.ImportFrom):
                wanted |= {node.module} | ({f'{node.module}.{a.name}' for a in node.names} if node.module in ('tkinter', 'concurrent', 'urllib') else set())
wanted = sorted(n for n in wanted if n.split('.')[0] not in own)

# The shared modules stay only as files in _internal/shared (hub.py adds that folder to sys.path). A second copy inside
# the .exe would win every import, and its paths from __file__ (assets/, the QR picture) would point one folder too high:
# 08/12 the tools crashed on assets/icon_github.png once hub.py imported report -> support -> ui_style.
shared_modules = sorted(os.path.splitext(os.path.basename(f))[0] for f in glob.glob('shared/*.py'))
a = Analysis(['hub.py'], datas=datas, hiddenimports=wanted, excludes=['matplotlib', 'PIL', 'pytest', 'pyflakes'] + shared_modules)
a.binaries = [b for b in a.binaries if 'opencv_videoio_ffmpeg' not in b[0]]      # only for playing video files
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name='Arkysuite', icon='assets/arkysuite.ico', console=False, upx=False)
coll = COLLECT(exe, a.binaries, a.datas, name='Arkysuite', upx=False)
for name in ('assets/heroes.json', 'assets/items.json', 'data/model.npz', 'data/gear.json', 'data/speed.json'):      # keep the dates: the app takes the newer copy
    shutil.copystat(f'draft-helper/{name}', os.path.join(coll.name, '_internal', 'draft-helper', name))
# Precompile the tools' code: the .exe cannot write .pyc files, so every tool start compiled it again (20-35 ms).
# CHECKED_HASH: Python compares the hash with the .py file before use, so file dates after installing do not matter
for path, folder in code:
    dest = os.path.join(coll.name, '_internal', folder, os.path.basename(path))
    py_compile.compile(dest, cfile=importlib.util.cache_from_source(dest), dfile=f'{folder}/{os.path.basename(path)}',
                       doraise=True, invalidation_mode=py_compile.PycInvalidationMode.CHECKED_HASH)   # dfile: no build path inside
shutil.copy2('LICENSE', coll.name)
shutil.copy2(os.path.join(sys.base_prefix, 'LICENSE.txt'), os.path.join(coll.name, 'licenses-python.txt'))
shutil.copy2(os.path.join('assets', 'LICENSE-octicons.txt'), os.path.join(coll.name, 'licenses-octicons.txt'))
shutil.copy2(os.path.join('assets', 'LICENSE-material-symbols.txt'), os.path.join(coll.name, 'licenses-material-symbols.txt'))
shutil.copy2(os.path.join('assets', 'LICENSE-be-vietnam-pro.txt'), os.path.join(coll.name, 'licenses-be-vietnam-pro.txt'))
shutil.copy2(os.path.join('shared', 'maatouch', 'LICENSE'), os.path.join(coll.name, 'licenses-maatouch.txt'))
for package in ('opencv-python-headless', 'numpy', 'pywin32'):
    with open(os.path.join(coll.name, f'licenses-{package}.txt'), 'w', encoding='utf-8') as out:
        for f in importlib.metadata.files(package):
            if '.dist-info' in f.parts[0] and ('LICENSE' in f.name.upper() or 'COPYING' in f.name.upper()):
                out.write(f'===== {f}\n\n{f.locate().read_text(encoding="utf-8", errors="replace")}\n\n')
