# Build with: pyinstaller --noconfirm trainer.spec
import re
from PyInstaller.utils.win32.versioninfo import (
    FixedFileInfo, StringFileInfo, StringStruct, StringTable, VarFileInfo, VarStruct, VSVersionInfo)

version = re.search(r"^VERSION = '(.+)'", open('trainer.py', encoding='utf-8').read(), re.M)[1]
numbers = (*map(int, version.split('.')), 0)
info = VSVersionInfo(
    ffi=FixedFileInfo(filevers=numbers, prodvers=numbers),
    kids=[StringFileInfo([StringTable('040904B0', [
              StringStruct('FileDescription', 'Backyard Football Trainer (unofficial)'),
              StringStruct('ProductName', 'Backyard Football Trainer'),
              StringStruct('FileVersion', version),
              StringStruct('ProductVersion', version),
              StringStruct('LegalCopyright', 'MIT License')])]),
          VarFileInfo([VarStruct('Translation', [0x409, 1200])])])

a = Analysis(['trainer.py'], datas=[('signatures.json', '.')],
             excludes=['ssl', '_ssl', 'socket', '_socket', 'unittest', 'pydoc'])
exe = EXE(PYZ(a.pure), a.scripts, a.binaries, a.datas, name='BackyardFootballTrainer',
          icon='football.ico', version=info, console=False, upx=False)
