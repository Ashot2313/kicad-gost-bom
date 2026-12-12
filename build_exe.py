"""Сборка dist/kicad-gost-bom.exe. Запускать 32-битным Python 3.8: это последняя версия с поддержкой Windows 7.

    py -3.8-32 -m pip install -r requirements-exe.txt
    py -3.8-32 build_exe.py
"""
import glob
import os
import struct
import sys
import tempfile

import PyInstaller.__main__

HERE = os.path.dirname(os.path.abspath(__file__))
if sys.version_info[:2] != (3, 8) or struct.calcsize("P") != 4:
    print("ВНИМАНИЕ: не 32-битный Python 3.8, на Windows 7 такой exe не запустится.", file=sys.stderr)

args = []
# Windows 7 без обновлений не имеет Universal CRT; кладём его рядом, если на машине сборки есть Windows SDK
kits = os.environ.get("ProgramFiles(x86)") or os.environ.get("ProgramFiles") or ""
arch = "x86" if struct.calcsize("P") == 4 else "x64"
ucrt = sorted(glob.glob(os.path.join(kits, "Windows Kits", "10", "Redist", "*", "ucrt", "DLLs", arch))
              + glob.glob(os.path.join(kits, "Windows Kits", "10", "Redist", "ucrt", "DLLs", arch)))
if ucrt:
    for dll in glob.glob(os.path.join(ucrt[-1], "*.dll")):
        args += ["--add-binary", dll + os.pathsep + "."]
print("Universal CRT:", ucrt[-1] if ucrt else "нет Windows SDK, не вложен")

with tempfile.TemporaryDirectory() as tmp:
    PyInstaller.__main__.run([
        "--noconfirm", "--clean", "--onefile", "--windowed", "--name", "kicad-gost-bom", "--copy-metadata", "XlsxWriter",
        "--distpath", os.path.join(HERE, "dist"), "--workpath", tmp, "--specpath", tmp] + args + [os.path.join(HERE, "exe.py")])
