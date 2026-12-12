"""Окно программы (tkinter)."""
import os
import subprocess
import sys
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from kicad_gost_bom import __version__
from kicad_gost_bom.__main__ import default_project, explain, find_schematic, generate, output_path


def sharp_text():
    """Windows: не растягивать окно на экранах с масштабом больше 100 %."""
    if os.name != "nt":
        return
    import ctypes
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)      # Windows 8.1+
    except (AttributeError, OSError):
        try:
            ctypes.windll.user32.SetProcessDPIAware()       # Windows 7
        except (AttributeError, OSError):
            pass


def open_path(path):
    if os.name == "nt":
        os.startfile(path)
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", path])


class App(ttk.Frame):
    def __init__(self, root, project=""):
        ttk.Frame.__init__(self, root, padding=14)
        self.root, self.result, self.auto_output = root, None, ""
        self.project, self.output, self.boards = tk.StringVar(), tk.StringVar(), tk.StringVar(value="1")
        root.title("Перечень элементов из KiCad — %s" % __version__)
        self.grid(sticky="nsew")
        root.columnconfigure(0, weight=1)
        root.rowconfigure(0, weight=1)
        self.columnconfigure(1, weight=1)
        self.rowconfigure(4, weight=1)

        ttk.Label(self, text="Проект KiCad").grid(row=0, column=0, sticky="w", pady=4)
        self.entries = [ttk.Entry(self, textvariable=v, width=64) for v in (self.project, self.output)]
        for i, e in enumerate(self.entries):
            e.grid(row=i, column=1, sticky="ew", padx=8)
        ttk.Button(self, text="Обзор…", command=self.pick_project).grid(row=0, column=2)
        ttk.Label(self, text="Файл Excel").grid(row=1, column=0, sticky="w", pady=4)
        ttk.Button(self, text="Обзор…", command=self.pick_output).grid(row=1, column=2)
        ttk.Label(self, text="Число плат").grid(row=2, column=0, sticky="w", pady=4)
        ttk.Spinbox(self, textvariable=self.boards, from_=1, to=100000, width=8).grid(row=2, column=1, sticky="w", padx=8)

        bar = ttk.Frame(self)
        bar.grid(row=3, column=0, columnspan=3, sticky="w", pady=(10, 8))
        self.go = ttk.Button(bar, text="Создать перечень", command=self.create, default="active")
        self.go.pack(side="left")
        self.show = ttk.Button(bar, text="Открыть файл", command=lambda: self.open(self.result), state="disabled")
        self.show.pack(side="left", padx=8)
        self.folder = ttk.Button(bar, text="Открыть папку", command=lambda: self.open(os.path.dirname(self.result)), state="disabled")
        self.folder.pack(side="left")

        self.log = tk.Text(self, height=8, wrap="word", state="disabled", font="TkDefaultFont", relief="solid", borderwidth=1, padx=6, pady=6)
        self.log.grid(row=4, column=0, columnspan=3, sticky="nsew")
        self.log.tag_configure("error", foreground="#B00020")
        self.project.trace_add("write", lambda *_: self.suggest_output())
        root.bind("<Return>", lambda _: self.create())
        self.project.set(project)
        self.say("Сохраните схему в KiCad, выберите проект и нажмите «Создать перечень».")

    def say(self, text, error=False):
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.insert("end", text, "error" if error else "")
        self.log.configure(state="disabled")

    def suggest_output(self):
        """Файл рядом с проектом, пока пользователь не выбрал свой."""
        if self.output.get() == self.auto_output:
            p = self.project.get().strip()
            self.auto_output = output_path(p) if p and not os.path.isdir(p) else ""
            self.output.set(self.auto_output)

    def show_ends(self):
        """В длинном пути важен конец — имя файла."""
        self.root.update_idletasks()
        for e in self.entries:
            e.xview_moveto(1)

    def pick_project(self):
        p = filedialog.askopenfilename(title="Проект KiCad", initialdir=os.path.dirname(self.project.get()) or None,
                                       filetypes=[("Проект KiCad", "*.kicad_pro *.kicad_sch"), ("Все файлы", "*.*")])
        if p:
            self.project.set(os.path.normpath(p))
            self.show_ends()

    def pick_output(self):
        cur = self.output.get()
        p = filedialog.asksaveasfilename(title="Файл Excel", defaultextension=".xlsx", filetypes=[("Excel", "*.xlsx")],
                                         initialdir=os.path.dirname(cur) or None, initialfile=os.path.basename(cur))
        if p:
            self.output.set(os.path.normpath(p))
            self.show_ends()

    def create(self):
        self.say("Читаю схему…")
        self.go.configure(state="disabled")
        self.root.update_idletasks()
        try:
            n = self.boards.get().strip()
            sch = find_schematic(self.project.get().strip().strip('"'))
            out, lines = generate(sch, self.output.get().strip(), int(n) if n.isdigit() else 0)
            self.result = out
            self.say("\n".join(lines))
            for b in (self.show, self.folder):
                b.configure(state="normal")
        except Exception as e:
            self.say(explain(e)[0], True)
        finally:
            self.go.configure(state="normal")

    def open(self, path):
        try:
            open_path(path)
        except OSError as e:
            messagebox.showerror("Не открывается", "%s\n%s" % (path, e.strerror), parent=self.root)


def start(project=""):
    sharp_text()
    root = tk.Tk()
    app = App(root, os.path.abspath(project) if project else default_project())
    root.update_idletasks()
    root.minsize(root.winfo_reqwidth(), root.winfo_reqheight())
    root.after(150, app.show_ends)
    root.mainloop()
    return 0
