# PyInstaller: packages the tool into dist\E7SecretShop\ (run E7SecretShop.exe). Used by build_exe.bat.
a = Analysis(
    ['app.py'],
    pathex=['../shared'],
    datas=[('assets/*.png', 'assets'), ('assets/digits.npz', 'assets'), ('assets/glyphs.npz', 'assets'), ('assets/ui/*.png', 'assets/ui')],
    excludes=['matplotlib', 'PIL', 'pytest', 'pyflakes'],
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='E7SecretShop',
    console=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name='E7SecretShop')
