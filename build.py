"""Сборка одного файла dist/kicad-gost-bom.pyz (XlsxWriter внутри). Запуск: python build.py"""
import os
import shutil
import subprocess
import sys
import tempfile
import zipapp

HERE = os.path.dirname(os.path.abspath(__file__))
with tempfile.TemporaryDirectory() as tmp:
    subprocess.check_call([sys.executable, "-m", "pip", "install", "--quiet", "--no-compile", "--disable-pip-version-check",
                           "--target", tmp, "-r", os.path.join(HERE, "requirements.txt")])
    shutil.rmtree(os.path.join(tmp, "bin"), ignore_errors=True)
    shutil.copytree(os.path.join(HERE, "kicad_gost_bom"), os.path.join(tmp, "kicad_gost_bom"),
                    ignore=shutil.ignore_patterns("__pycache__"))
    with open(os.path.join(tmp, "__main__.py"), "w", encoding="utf-8") as f:
        f.write("import sys\nfrom kicad_gost_bom.__main__ import main\nsys.exit(main())\n")
    os.makedirs(os.path.join(HERE, "dist"), exist_ok=True)
    out = os.path.join(HERE, "dist", "kicad-gost-bom.pyz")
    zipapp.create_archive(tmp, out, interpreter="/usr/bin/env python3", compressed=True)
print(out, os.path.getsize(out) // 1024, "KB")
