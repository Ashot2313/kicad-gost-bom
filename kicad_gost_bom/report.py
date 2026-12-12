"""Запись книги Excel: перечень с рамкой, закупка, дополнительные таблицы."""
import csv
import re

import xlsxwriter

from .describe import GROUPS, ranges

FONT = "Arial"
BOUNDS = [0, 7, 17, 20, 40, 55, 65, 130, 135, 140, 145, 150, 165, 185]      # границы граф формы, мм
KX, KY = 0.925, 1.005       # Excel печатает столбцы шире, чем задано; подобрано по выводу Excel в PDF
ROWS_FIRST, ROWS_NEXT = 28, 31
EMPTY = ("", "", "", "", False)
MM = 1 / 25.4


def pack(parts, width):
    lines = []
    for p in parts:
        if lines and len(lines[-1]) + 1 + len(p) <= width:
            lines[-1] += " " + p
        else:
            lines.append(p)
    return lines


def list_blocks(items):
    """Неделимые при переносе блоки строк (обозначение, наименование, кол., примечание, заголовок?)."""
    blocks, order = [], []
    for it in items:
        if it.prefix not in order:
            order.append(it.prefix)
    for prefix in order:
        its = [i for i in items if i.prefix == prefix]
        many, one = GROUPS.get(prefix, ("", ""))
        head = len(its) > 1 and many
        part = []
        for it in its:
            rr = ranges(it.refs)
            left = pack([x + ("," if n < len(rr) - 1 else "") for n, x in enumerate(rr)], 9)
            names = pack((it.name if head else "%s %s" % (one, it.name)).split(), 54)
            notes = ["не устанавливать"] if it.dnp else []
            same = len({n for _, n in it.notes}) == 1 and len(it.notes) == len(it.refs)
            for ref, n in it.notes[:1] if same else it.notes:
                notes += pack((n if same else "%s: %s" % (ref, n)).split(), 23)
            rows = []
            for i in range(max(len(left), len(names), len(notes), 1)):
                a, b, c = (col[i] if i < len(col) else "" for col in (left, names, notes))
                rows.append((a, b, len(it.refs) if i == 0 else "", c, False))
            part.append(rows)
        if head:
            part[0] = [("", many, "", "", True)] + part[0]      # заголовок не отрывается от первой позиции
        blocks += part + [[EMPTY]]
    return blocks[:-1]


def paginate(blocks):
    pages, cur = [], []
    for b in blocks:
        cap = ROWS_NEXT if pages else ROWS_FIRST
        if cur and len(cur) + len(b) > cap:
            pages.append(cur)
            cur, cap = [], ROWS_NEXT
        if not cur and b == [EMPTY]:
            continue
        while len(b) > cap:
            pages.append(b[:cap])
            b, cap = b[cap:], ROWS_NEXT
        cur = cur + b
    if cur:
        pages.append(cur)
    return pages


class Report:
    def __init__(self, path, stamp):
        self.stamp = stamp
        self.wb = xlsxwriter.Workbook(path)
        self.wb.set_properties({"title": "Перечень элементов", "subject": stamp["title"]})
        self._fmt = {}

    def f(self, size=10, **k):
        key = (size, tuple(sorted(k.items())))
        if key not in self._fmt:
            d = {"font_name": FONT, "font_size": size, "valign": "vcenter"}
            d.update(k)
            self._fmt[key] = self.wb.add_format(d)
        return self._fmt[key]

    # ------------------------------------------------------------ перечень с рамкой
    def element_list(self, items):
        pages = paginate(list_blocks(items))
        ws, f, st = self.wb.add_worksheet("Перечень элементов"), self.f, self.stamp
        for i in range(len(BOUNDS) - 1):
            ws.set_column_pixels(i, i, round((BOUNDS[i + 1] - BOUNDS[i]) * KX * 96 / 25.4))
        ws.set_paper(9)
        ws.set_portrait()
        ws.hide_gridlines(2)
        ws.set_margins(left=20 * MM, right=4 * MM, top=5 * MM, bottom=4 * MM)
        ws.set_header("", {"margin": 0})
        ws.set_footer("", {"margin": 0})

        def cell(r0, c0, r1, c1, v, fmt):
            if (r0, c0) != (r1, c1):
                ws.merge_range(r0, c0, r1, c1, "", fmt)
            if isinstance(v, str) and v:
                ws.write_string(r0, c0, v, fmt)     # не write(): текст вида «=5V» — не формула
            else:
                ws.write(r0, c0, v, fmt)

        def row_h(row, mm):
            ws.set_row(row, mm * 72 / 25.4 * KY)

        big, thin = dict(align="center", border=2), dict(align="center", border=1)
        side = dict(top=1, bottom=1, left=2, right=2)
        doc = st["number"] + " ПЭ3" if st["number"] else ""
        row, breaks = 0, []
        for pi, page in enumerate(pages):
            row_h(row, 15)
            for c0, c1, t in ((0, 2, "Поз.\nобозна-\nчение"), (3, 6, "Наименование"), (7, 8, "Кол."), (9, 12, "Примечание")):
                cell(row, c0, row, c1, t, f(9 if c0 == 0 else 10, text_wrap=True, **big))
            row += 1
            for a, n, q, t, head in page + [EMPTY] * ((ROWS_NEXT if pi else ROWS_FIRST) - len(page)):
                row_h(row, 8)
                text = f(10, align="left", shrink=True, **side)
                cell(row, 0, row, 2, a, text)
                cell(row, 3, row, 6, n, f(10, align="center", underline=1, **side) if head else text)
                cell(row, 7, row, 8, q, f(10, align="center", **side))
                cell(row, 9, row, 12, t, f(9, align="left", shrink=True, **side))
                row += 1
            r, s, sl = row, f(8, **thin), f(8, align="left", border=1, shrink=True)
            rows = 3 if pi else 8
            for k in range(rows):
                row_h(r + k, 5)
            for k, vals in enumerate(([""] * 5, [""] * 5, ["Изм", "Лист", "№ докум.", "Подп.", "Дата"])):
                for (c0, c1), v in zip(((0, 0), (1, 1), (2, 3), (4, 4), (5, 5)), vals):
                    cell(r + k, c0, r + k, c1, v, s)
            if pi == 0:
                for k, (label, who) in enumerate((("Разраб.", "author"), ("Пров.", "checked"), ("Т. контр.", "tech"),
                                                  ("Н. контр.", "norm"), ("Утв.", "approved"))):
                    cell(r + 3 + k, 0, r + 3 + k, 1, label, sl)
                    cell(r + 3 + k, 2, r + 3 + k, 3, st[who], sl)
                    cell(r + 3 + k, 4, r + 3 + k, 4, "", s)
                    cell(r + 3 + k, 5, r + 3 + k, 5, "", s)
                cell(r, 6, r + 2, 12, doc, f(16, shrink=True, **big))
                cell(r + 3, 6, r + 7, 7, "%s\nПеречень элементов" % st["title"],
                     f(12 if len(st["title"]) < 50 else 9, text_wrap=True, **big))
                cell(r + 3, 8, r + 3, 10, "Лит.", s)
                for c, v in ((11, "Лист"), (12, "Листов")):
                    cell(r + 3, c, r + 3, c, v, s)
                for c, v in ((8, st["letter"]), (9, ""), (10, ""), (11, 1 if len(pages) > 1 else ""), (12, len(pages))):
                    cell(r + 4, c, r + 4, c, v, s)
                cell(r + 5, 8, r + 7, 12, st["company"], f(11, text_wrap=True, **big))
            else:
                cell(r, 6, r + 2, 11, doc, f(16, shrink=True, **big))
                cell(r, 12, r, 12, "Лист", s)
                cell(r + 1, 12, r + 2, 12, pi + 1, f(11, **thin))
            row = r + rows
            breaks.append(row)
        ws.set_h_pagebreaks(breaks[:-1])
        ws.print_area(0, 0, row - 1, len(BOUNDS) - 2)
        ws.set_page_view(2)
        return len(pages)

    # ------------------------------------------------------------ плоские таблицы
    def _table(self, name, widths):
        ws = self.wb.add_worksheet(name)
        ws.set_paper(9)
        ws.set_landscape()
        ws.set_margins(0.5, 0.3, 0.5, 0.5)
        ws.fit_to_pages(1, 0)
        ws.set_footer("&C&9Лист &P из &N")
        for i, w in enumerate(widths):
            ws.set_column(i, i, w)
        return ws

    def _head(self, ws, row, heads):
        for i, h in enumerate(heads):
            ws.write_string(row, i, h, self.f(10, bold=True, align="center", border=1, bg_color="#D9E1F2", text_wrap=True))
        ws.set_row(row, 28)
        ws.repeat_rows(row)
        ws.freeze_panes(row + 1, 0)

    def purchase(self, items, boards):
        f = self.f
        buy = [i for i in items if not i.dnp]
        widths = [5, 16, 42, 24, 8, 8, 22, 18, 11, 42]
        ws = self._table("Закупка", widths)
        ws.write_string(0, 0, "%s — ведомость для закупки" % self.stamp["title"], f(13, bold=True))
        ws.write(1, 0, "Число плат:", f(10))
        ws.write(1, 3, boards, f(11, bold=True, align="center", border=1, font_color="#0000FF", bg_color="#FFFF00"))
        ws.write(1, 4, "← вписать; «Кол. всего» пересчитается. Жёлтый «Заказной номер» — точная деталь в схеме не указана.",
                 f(9, italic=True))
        self._head(ws, 3, ["№", "Тип", "Наименование", "Корпус", "Кол. на плату", "Кол. всего", "Заказной номер",
                           "Производитель", "LCSC", "Поз. обозначения"])
        mid, txt = f(10, align="center", border=1), f(10, border=1, text_wrap=True)
        miss = f(10, border=1, text_wrap=True, bg_color="#FFFF99")
        for n, it in enumerate(buy):
            r, q, refs = 4 + n, len(it.refs), ", ".join(ranges(it.refs))
            many, one = GROUPS.get(it.prefix, ("", ""))
            cells = {1: one or many, 2: it.name, 3: it.package, 6: it.pn, 7: it.mfr, 8: it.lcsc, 9: refs}
            ws.write(r, 0, n + 1, mid)
            for c, v in cells.items():
                fmt = miss if c == 6 and it.unclear and not it.lcsc else txt
                if v:
                    ws.write_string(r, c, v, fmt)
                else:
                    ws.write_blank(r, c, None, fmt)
            ws.write(r, 4, q, mid)
            ws.write_formula(r, 5, "=E%d*$D$2" % (r + 1), mid, q * boards)
            lines = max(-(-len(v) // (widths[c] - 1)) for c, v in cells.items())
            ws.set_row(r, 13.5 * max(1, lines) + 1.5)
        last, total = 4 + len(buy), sum(len(i.refs) for i in buy)
        if buy:
            b = f(10, bold=True, align="center", border=1)
            ws.write(last, 3, "Итого", f(10, bold=True, align="right"))
            ws.write_formula(last, 4, "=SUM(E5:E%d)" % last, b, total)
            ws.write_formula(last, 5, "=SUM(F5:F%d)" % last, b, total * boards)
            ws.autofilter(3, 0, last - 1, len(widths) - 1)
        return total, len(buy)

    def extra(self, name, path):
        """Любая таблица TSV/CSV отдельным листом."""
        with open(path, encoding="utf-8-sig", newline="") as fh:
            text = fh.read()
        first = text.split("\n", 1)[0]
        delim = "\t" if "\t" in first else ";" if ";" in first else ","
        rows = [r for r in csv.reader(text.splitlines(), delimiter=delim) if any(r)]
        if not rows:
            return
        n = max(len(r) for r in rows)
        rows = [r + [""] * (n - len(r)) for r in rows]
        widths = [min(90, max(7, max(len(r[c]) for r in rows) + 2)) for c in range(n)]
        ws = self._table(re.sub(r"[\[\]:*?/\\]", " ", name)[:31], widths)
        ws.write_string(0, 0, name, self.f(13, bold=True))
        self._head(ws, 2, rows[0])
        for i, r in enumerate(rows[1:]):
            for c, v in enumerate(r):
                if re.match(r"^(0|[1-9]\d{0,8})(\.\d+)?$", v):
                    ws.write_number(3 + i, c, float(v), self.f(10, align="center", border=1))
                elif v:
                    ws.write_string(3 + i, c, v, self.f(10, border=1, text_wrap=True))
                else:
                    ws.write_blank(3 + i, c, None, self.f(10, border=1))

    def close(self):
        self.wb.close()
