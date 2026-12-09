# PyInstaller: one program for the shared window and all tools, dist\Arkysuite\Arkysuite.exe. Used by build_exe.bat.
# The tools stay plain .py files inside the package; the .exe runs them in place of Python (hub.py, run_script).
import ast
import glob
import importlib.metadata
import os
import shutil
import sys

TOOLS = {'secret-shop': ('app.py', 'e7bot.py', 'i18n.py', 'ocr.py'),
         'auto-repeat-battle': ('app.py', 'i18n.py', 'rbsc.py'),
         'draft-helper': ('advisor.py', 'app.py', 'art.py', 'gamewin.py', 'record.py', 'stove.py', 'tracker.py', 'train.py', 'vision.py',
                          'watch.py', 'widgets.py')}
code = [(f'{tool}/{name}', tool) for tool, names in TOOLS.items() for name in names] + [(f, 'shared') for f in glob.glob('shared/*.py')]
datas = code + [
    ('assets/*.png', 'assets'), ('assets/arkysuite.ico', 'assets'),
    ('secret-shop/assets/*.png', 'secret-shop/assets'), ('secret-shop/assets/*.npz', 'secret-shop/assets'),
    ('secret-shop/assets/ui/*.png', 'secret-shop/assets/ui'),
    ('auto-repeat-battle/assets', 'auto-repeat-battle/assets'),
    ('draft-helper/assets/labels', 'draft-helper/assets/labels'), ('draft-helper/assets/turn.wav', 'draft-helper/assets'),
    ('draft-helper/assets/heroes.json', 'draft-helper/assets'), ('draft-helper/assets/items.json', 'draft-helper/assets'),
    ('draft-helper/data/model.npz', 'draft-helper/data'), ('draft-helper/data/gear.json', 'draft-helper/data'),
]

# Modules the tools import: PyInstaller cannot see them in data files
own = {os.path.splitext(os.path.basename(f))[0] for f, _ in code}
wanted = {'pywintypes', 'win32timezone'}
for path, _ in code:
    with open(path, encoding='utf-8') as f:
        for node in ast.walk(ast.parse(f.read())):
            if isinstance(node, ast.Import):
                wanted |= {a.name for a in node.names}
            elif isinstance(node, ast.ImportFrom):
                wanted |= {node.module} | ({f'{node.module}.{a.name}' for a in node.names} if node.module in ('tkinter', 'concurrent', 'urllib') else set())
wanted = sorted(n for n in wanted if n.split('.')[0] not in own)

a = Analysis(['hub.py'], pathex=['shared'], datas=datas, hiddenimports=wanted, excludes=['matplotlib', 'PIL', 'pytest', 'pyflakes'])
a.binaries = [b for b in a.binaries if 'opencv_videoio_ffmpeg' not in b[0]]      # only for playing video files
pyz = PYZ(a.pure)
from PyInstaller.utils.win32.versioninfo import (
    FixedFileInfo, StringFileInfo, StringStruct, StringTable, VarFileInfo, VarStruct, VSVersionInfo,
)

version_info = VSVersionInfo(
    ffi=FixedFileInfo(filevers=(1, 0, 1, 0), prodvers=(1, 0, 1, 0), fileType=1),
    kids=[
        StringFileInfo([StringTable('040904B0', [
            StringStruct('FileDescription', 'Arkysuite'),
            StringStruct('FileVersion', '1.0.1'),
            StringStruct('ProductName', 'Arkysuite'),
            StringStruct('ProductVersion', '1.0.1'),
        ])]),
        VarFileInfo([VarStruct('Translation', [1033, 1200])]),
    ],
)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name='Arkysuite', icon='assets/arkysuite.ico',
          console=False, upx=False, version=version_info)
coll = COLLECT(exe, a.binaries, a.datas, name='Arkysuite', upx=False)
for name in ('assets/heroes.json', 'assets/items.json', 'data/model.npz', 'data/gear.json'):      # keep the dates: the app takes the newer copy
    shutil.copystat(f'draft-helper/{name}', os.path.join(coll.name, '_internal', 'draft-helper', name))
shutil.copy2('LICENSE', coll.name)
shutil.copy2(os.path.join(sys.base_prefix, 'LICENSE.txt'), os.path.join(coll.name, 'licenses-python.txt'))
for package in ('opencv-python-headless', 'numpy', 'pywin32'):
    with open(os.path.join(coll.name, f'licenses-{package}.txt'), 'w', encoding='utf-8') as out:
        for f in importlib.metadata.files(package):
            if '.dist-info' in f.parts[0] and ('LICENSE' in f.name.upper() or 'COPYING' in f.name.upper()):
                out.write(f'===== {f}\n\n{f.locate().read_text(encoding="utf-8", errors="replace")}\n\n')
