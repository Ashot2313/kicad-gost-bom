"""Командная строка и запуск двойным щелчком."""
import argparse
import glob
import os
import sys

if sys.version_info < (3, 8):
    sys.exit("Python 3.8+ required / Нужен Python 3.8 или новее")

from kicad_gost_bom import __version__
from kicad_gost_bom.describe import group
from kicad_gost_bom.schematic import Project, SchematicError

# графа основной надписи: (переменная проекта, поле штампа KiCad — как в шаблонах gost_*.kicad_wks)
STAMP = {"number": ("Обозначение", "comment1"), "title": ("Изделие", "title"), "company": ("Организация", "company"),
         "author": ("Разраб", "comment2"), "checked": ("Пров", "comment3"), "approved": ("Утв", "comment4"),
         "tech": ("Тконтр", "comment5"), "norm": ("Нконтр", "comment6"), "letter": ("Литера", "")}


def schematic_in(folder):
    """Корневая схема проекта в папке или None."""
    roots = [os.path.splitext(p)[0] + ".kicad_sch" for p in sorted(glob.glob(os.path.join(glob.escape(folder), "*.kicad_pro")))]
    roots = [p for p in roots if os.path.isfile(p)]
    if len(roots) > 1:
        raise SchematicError("В папке несколько проектов, укажите нужный:\n  " + "\n  ".join(roots))
    return roots[0] if roots else None


def find_schematic(arg):
    if arg and os.path.isdir(arg):
        found = schematic_in(arg)
        if not found:
            raise SchematicError("В папке нет проекта KiCad (.kicad_pro): %s" % arg)
        return found
    if arg:
        path = os.path.splitext(arg)[0] + ".kicad_sch"      # .kicad_pro, .kicad_sch или .xml от генератора BOM в KiCad
        if not os.path.isfile(path):
            raise SchematicError("Не найдена схема: %s" % path)
        return path
    here = os.path.dirname(os.path.abspath(sys.argv[0]))
    for folder in (os.getcwd(), here):
        found = schematic_in(folder)
        if found:
            return found
    raise SchematicError("Проект KiCad не найден. Положите этот файл в папку проекта (рядом с .kicad_pro)\n"
                         "или укажите путь: python kicad-gost-bom.pyz путь/к/проекту.kicad_pro")


def default_project():
    """Проект рядом с программой — чтобы сразу подставить его в окно."""
    try:
        return find_schematic("")
    except SchematicError:
        return ""


def output_path(project):
    return os.path.splitext(os.path.abspath(project))[0] + "_ПЭ3.xlsx"


def generate(sch, out="", boards=1, extras=()):
    """Схема -> книга Excel. Возвращает (путь, строки отчёта)."""
    if boards < 1:
        raise SchematicError("Число плат должно быть целым числом не меньше 1.")
    try:
        from xlsxwriter.exceptions import FileCreateError
        from kicad_gost_bom.report import Report
    except ImportError:
        raise SchematicError("Нет библиотеки XlsxWriter. Возьмите готовую программу из релиза\n"
                             "или установите: python -m pip install XlsxWriter")
    prj = Project(sch)
    items = group(prj.components)
    if not items:
        raise SchematicError("В схеме нет компонентов для перечня: %s" % sch)
    stamp = {k: str(prj.vars.get(v) or prj.title.get(c, "")) for k, (v, c) in STAMP.items()}
    stamp["title"] = stamp["title"] or prj.name
    out = os.path.abspath(out or output_path(sch))
    if not out.lower().endswith(".xlsx"):
        out += ".xlsx"
    try:
        os.makedirs(os.path.dirname(out), exist_ok=True)
        rep = Report(out, stamp)
        pages = rep.element_list(items)
        total, lines = rep.purchase(items, boards)
        for name, path in extras:
            rep.extra(name, path)
        rep.close()
    except (FileCreateError, OSError) as e:
        raise SchematicError("Не записывается файл (если он открыт в Excel, закройте его):\n  %s\n  %s" % (out, e))
    return out, ["Внимание: " + w for w in prj.warnings] + [
        "Готово: " + out,
        "К установке: %d шт., позиций закупки: %d. Не устанавливается: %d шт. Листов перечня: %d."
        % (total, lines, sum(len(i.refs) for i in items if i.dnp), pages)]


def explain(error):
    """Исключение -> (текст для пользователя, код возврата)"""
    if isinstance(error, SchematicError):
        return "Ошибка: %s" % error, 1
    import traceback
    text = "".join(traceback.format_exception(type(error), error, error.__traceback__))
    return ("%s\nНепредвиденная ошибка (версия %s, Python %s, %s). Приложите этот текст к сообщению об ошибке."
            % (text, __version__, sys.version.split()[0], sys.platform)), 2


def run(argv):
    ap = argparse.ArgumentParser(prog="kicad-gost-bom",
                                 description="Перечень элементов (ПЭ3) и ведомость закупки из схемы KiCad 7+ в Excel.")
    ap.add_argument("project", nargs="?", help="проект или папка (.kicad_pro, .kicad_sch); по умолчанию ищется рядом")
    ap.add_argument("output", nargs="?", help="файл .xlsx; по умолчанию <проект>_ПЭ3.xlsx рядом с проектом")
    ap.add_argument("-n", "--boards", type=int, default=1, help="число плат для закупки")
    ap.add_argument("--sheet", action="append", default=[], metavar="ИМЯ=ФАЙЛ", help="добавить таблицу TSV/CSV отдельным листом")
    ap.add_argument("--gui", action="store_true", help="открыть окно программы")
    ap.add_argument("--version", action="version", version=__version__)
    a = ap.parse_args(argv)
    if a.gui:
        from kicad_gost_bom.gui import start
        return start(a.project or "")
    extras = []
    for s in a.sheet:
        name, _, path = s.partition("=")
        if not name or not os.path.isfile(path):
            raise SchematicError("--sheet: нужен вид ИМЯ=ФАЙЛ с существующим файлом, получено: %s" % s)
        extras.append((name, path))
    print("\n".join(generate(find_schematic(a.project), a.output, a.boards, extras)[1]))
    return 0


def own_console():
    """Windows: окно открыто двойным щелчком и закроется сразу после завершения."""
    if os.name != "nt":
        return False
    try:
        import ctypes
        buf = (ctypes.c_uint * 8)()
        return 0 < ctypes.windll.kernel32.GetConsoleProcessList(buf, 8) <= 2 and sys.stdin.isatty()
    except Exception:
        return False


def main(argv=None):
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            s.reconfigure(errors="replace")
    try:
        code = run(sys.argv[1:] if argv is None else argv)
    except SystemExit as e:
        code = e.code
    except Exception as e:
        text, code = explain(e)
        print(text, file=sys.stderr)
    if own_console():
        input("\nEnter — закрыть окно")
    return code


if __name__ == "__main__":
    sys.exit(main())
