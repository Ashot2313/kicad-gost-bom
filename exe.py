"""Точка входа для kicad-gost-bom.exe: без аргументов или с одним проектом — окно, иначе командная строка."""
import io
import sys

from kicad_gost_bom.__main__ import main


def run():
    args = sys.argv[1:]
    if not args or (len(args) == 1 and not args[0].startswith("-")):
        return main(["--gui"] + args)
    if sys.stdout is not None:
        return main(args)
    # у программы без консоли нет stdout: ошибку показываем окном, успех — молча
    sys.stdout = sys.stderr = log = io.StringIO()
    code = main(args)
    if code or "--help" in args or "-h" in args or "--version" in args:
        import tkinter as tk
        from tkinter import messagebox
        root = tk.Tk()
        root.withdraw()
        (messagebox.showerror if code else messagebox.showinfo)("kicad-gost-bom", log.getvalue().strip())
    return code


if __name__ == "__main__":
    sys.exit(run())
