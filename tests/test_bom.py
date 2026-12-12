"""Запуск: python tests/test_bom.py"""
import contextlib
import io
import os
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from kicad_gost_bom.__main__ import main
from kicad_gost_bom.describe import group, nominal, ranges
from kicad_gost_bom.schematic import Project


def sym(uid, value, fp, paths, extra="", props=""):
    inst = "".join('(path "%s" (reference "%s") (unit 1))' % p for p in paths)
    return ('(symbol (lib_id "x:y") (at 0 0 0) (unit 1) (in_bom yes) (on_board yes) %s (uuid "%s") '
            '(property "Reference" "%s") (property "Value" "%s") (property "Footprint" "%s") %s (instances (project "p" %s)))'
            % (extra, uid, paths[0][1], value, fp, props, inst))


R0603, C0603 = "Resistor_SMD:R_0603_1608Metric", "Capacitor_SMD:C_0603_1608Metric"
HEAD = '(kicad_sch (version 20250114) (generator "t") (uuid "%s") (title_block (title "Плата") (comment 1 "АБВГ.1"))'


def project(folder):
    """Лист ch.kicad_sch вставлен дважды, внутри резистор и DNP-конденсатор. Возвращает путь к корневой схеме."""
    child = HEAD % "c0" + sym("s1", "4k7", R0603, [("/root/a", "R1"), ("/root/b", "R2")]) \
        + sym("s2", "0.1u", C0603, [("/root/a", "C1"), ("/root/b", "C2")], "(dnp yes)", '(property "Voltage" "50V")') + ")"
    sheet = '(sheet (uuid "%s") (property "Sheetname" "%s") (property "Sheetfile" "ch.kicad_sch"))'
    root = HEAD % "root" + sheet % ("a", "A") + sheet % ("b", "B") \
        + sym("s3", "IDC-10 (датчики)", "Connector_IDC:x", [("/root", "X1")]) \
        + sym("s4", "GND", "", [("/root", "#PWR1")]) + sym("s5", "=1+1", "", [("/root", "DD1")]) + ")"
    for name, text in (("плата 1.kicad_sch", root), ("ch.kicad_sch", child), ("плата 1.kicad_pro", "{}")):
        with open(os.path.join(folder, name), "w", encoding="utf-8") as f:
            f.write(text)
    return os.path.join(folder, "плата 1.kicad_sch")


def call(*args):
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        code = main(list(args))
    return code, out.getvalue()


class Tests(unittest.TestCase):
    def test_nominal(self):
        for k, src, want in (("R", "4k7", "4,7 кОм"), ("R", "10k", "10 кОм"), ("R", "100R", "100 Ом"), ("R", "0", "0 Ом"),
                             ("R", "10k 1%", "10 кОм, 1%"), ("R", "19.1k", "19,1 кОм"), ("R", "DNP", None),
                             ("C", "100nF/50V", "100 нФ, 50 В"), ("C", "4u7", "4,7 мкФ"), ("C", "22p", "22 пФ"),
                             ("L", "6.8uH", "6,8 мкГн"), ("L", "BLM18AG151", None)):
            self.assertEqual(nominal(k, src), want, src)

    def test_ranges(self):
        self.assertEqual(ranges(["C1", "C2", "C4", "C5", "C6"]), ["C1", "C2", "C4…C6"])

    def test_hierarchy(self):
        with tempfile.TemporaryDirectory() as d:
            p = Project(project(d))
        got = {i.name: (i.refs, i.dnp) for i in group(p.components)}
        self.assertEqual(got["0603 4,7 кОм"], (["R1", "R2"], False))
        self.assertEqual(got["0603 0,1 мкФ, 50 В"], (["C1", "C2"], True))
        self.assertEqual(len(p.components), 6)

    def test_file(self):
        with tempfile.TemporaryDirectory() as d:
            project(d)
            out = os.path.join(d, "новая папка", "итог.xlsx")
            code, log = call(d, out, "-n", "3")
            self.assertEqual(code, 0, log)
            with zipfile.ZipFile(out) as z:
                text = z.read("xl/sharedStrings.xml").decode("utf-8")
                table = z.read("xl/worksheets/sheet2.xml").decode("utf-8")
        self.assertIn("АБВГ.1 ПЭ3", text)
        self.assertIn("=1+1", text)
        self.assertIn("<v>12</v>", table)       # 4 детали x 3 платы

    def test_errors(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertIn("нет проекта", call(d)[1])
            self.assertIn("Не найдена схема", call(os.path.join(d, "нет.kicad_pro"))[1])
            p = project(d)
            os.remove(os.path.join(d, "ch.kicad_sch"))
            code, log = call(p)
            self.assertEqual(code, 1)
            self.assertIn("Не найден файл листа", log)
            with open(p, "w") as f:
                f.write("(kicad_sch (version 20211123))")
            self.assertIn("KiCad 6", call(p)[1])


if __name__ == "__main__":
    unittest.main()
