"""Чтение схемы KiCad (.kicad_sch) без самого KiCad: иерархия, многосекционные символы, флаги DNP / «не в BOM»."""
import json
import os
import re


class SchematicError(Exception):
    """Понятная пользователю ошибка."""


_TOKEN = re.compile(r'"((?:[^"\\]|\\.)*)"|([()])|([^\s()"]+)', re.S)
_ESC = {"n": "\n", "r": "\r", "t": "\t"}
_BRACES = {"slash": "/", "backslash": "\\", "dblquote": '"', "quote": "'", "lt": "<", "gt": ">", "colon": ":",
           "bar": "|", "brace": "{", "space": " ", "tab": "\t", "return": "\n", "tilde": "~"}
MIN_VERSION = 20230121      # KiCad 7.0


def parse(text):
    """S-выражение -> вложенные списки строк."""
    stack, cur = [], []
    for m in _TOKEN.finditer(text):
        quoted, bracket, atom = m.groups()
        if bracket == "(":
            stack.append(cur)
            cur = []
        elif bracket == ")":
            if not stack:
                raise SchematicError("лишняя закрывающая скобка")
            stack[-1].append(cur)
            cur = stack.pop()
        elif quoted is not None:
            cur.append(re.sub(r"\\(.)", lambda e: _ESC.get(e.group(1), e.group(1)), quoted, flags=re.S))
        else:
            cur.append(atom)
    if stack or not cur:
        raise SchematicError("файл обрывается")
    return cur[0]


def children(node, name):
    return [c for c in node if isinstance(c, list) and c and c[0] == name]


def value(node, name, default=""):
    for c in node:
        if isinstance(c, list) and len(c) > 1 and c[0] == name and isinstance(c[1], str):
            return c[1]
    return default


def unescape(s):
    return re.sub(r"(?<!\$)\{(\w+)\}", lambda m: _BRACES.get(m.group(1), m.group(0)), s)


def properties(node):
    out = {}
    for p in children(node, "property"):
        args = [a for a in p[1:4] if isinstance(a, str)]
        if len(args) == 3 and args[0] == "private":
            args = args[1:]
        if len(args) >= 2:
            out[args[0]] = unescape(args[1]).strip()
    return out


def read_sheet(path):
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read()
    except OSError as e:
        raise SchematicError("Не открывается файл схемы: %s (%s)" % (path, e.strerror))
    except UnicodeDecodeError:
        raise SchematicError("Файл схемы повреждён (не UTF-8): %s" % path)
    if not text.lstrip().startswith("(kicad_sch"):
        raise SchematicError("Это не схема KiCad 7 или новее: %s\nОткройте проект в новом KiCad и сохраните." % path)
    try:
        tree = parse(text)
    except SchematicError as e:
        raise SchematicError("Файл схемы повреждён: %s (%s)" % (path, e))
    ver = value(tree, "version", "0")
    if ver.isdigit() and int(ver) < MIN_VERSION:
        raise SchematicError("Схема сохранена в KiCad 6 или старше: %s\n"
                             "Откройте проект в KiCad 7+ и сохраните все листы." % path)
    return tree


class Component:
    def __init__(self, ref, val, footprint, fields, dnp):
        self.ref, self.value, self.footprint, self.fields, self.dnp = ref, val, footprint, fields, dnp


class Project:
    def __init__(self, path):
        self.warnings = []
        self.dir = os.path.dirname(os.path.abspath(path))
        self.name = os.path.splitext(os.path.basename(path))[0]
        self.vars = {}
        self._cache = {}
        self._parts = {}
        roots = [path]
        pro = os.path.join(self.dir, self.name + ".kicad_pro")
        if os.path.exists(pro):
            try:
                with open(pro, encoding="utf-8") as f:
                    data = json.load(f)
            except (ValueError, OSError):
                data = {}
                self.warnings.append("Не читается %s, переменные проекта не использованы." % os.path.basename(pro))
            self.vars = data.get("text_variables") or {}
            # KiCad 10: у проекта может быть несколько листов верхнего уровня
            tops = [os.path.join(self.dir, t.get("filename") or "")
                    for t in (data.get("schematic") or {}).get("top_level_sheets") or []]
            tops = [t for t in tops if os.path.isfile(t)]
            if len(tops) > 1:
                roots = tops
        self.title = self._title_block(self._load(roots[0]))
        for r in roots:
            self._walk(r, "/" + value(self._load(r), "uuid"), True, False, ())
        self.components = [self._component(ref, units) for ref, units in self._parts.items()]

    def _load(self, path):
        key = os.path.normcase(os.path.abspath(path))
        if key not in self._cache:
            self._cache[key] = read_sheet(path)
        return self._cache[key]

    def _title_block(self, tree):
        tb = (children(tree, "title_block") or [[]])[0]
        out = {k: value(tb, k) for k in ("title", "date", "rev", "company")}
        for c in children(tb, "comment"):
            if len(c) > 2:
                out["comment" + c[1]] = c[2]
        return {k: self.expand(v) for k, v in out.items()}

    def expand(self, text, fields=None):
        """Подстановка ${ПЕРЕМЕННАЯ} из полей символа и переменных проекта."""
        low = {k.lower(): v for k, v in (fields or {}).items()}

        def sub(m):
            k = m.group(1)
            return str(self.vars[k]) if k in self.vars else low.get(k.lower(), m.group(0))
        for _ in range(3):
            new = re.sub(r"\$\{([^}]+)\}", sub, text)
            if new == text:
                break
            text = new
        return text

    def _walk(self, path, inst, in_bom, dnp, trail):
        key = os.path.normcase(os.path.abspath(path))
        if key in trail:
            raise SchematicError("Лист схемы вложен сам в себя: %s" % path)
        tree = self._load(path)
        for s in children(tree, "symbol"):
            f = properties(s)
            ref = self._reference(s, inst) or f.get("Reference", "")
            if not ref or ref.startswith("#") or value(s, "in_bom", "yes") == "no" or not in_bom:
                continue
            self._parts.setdefault(ref, []).append(
                (f, dnp or value(s, "dnp", "no") == "yes", value(s, "unit", "1"), inst))
        for s in children(tree, "sheet"):
            f = properties(s)
            name = f.get("Sheetfile") or f.get("Sheet file") or ""
            name = self.expand(name.replace("${KIPRJMOD}", self.dir)).replace("\\", "/")
            places = [os.path.join(os.path.dirname(os.path.abspath(path)), name), os.path.join(self.dir, name)]
            sub = next((p for p in places if os.path.isfile(p)), None)
            if not name or sub is None:
                raise SchematicError("Не найден файл листа «%s»: %s" % (f.get("Sheetname", "?"), name or "?"))
            self._walk(sub, inst + "/" + value(s, "uuid"), in_bom and value(s, "in_bom", "yes") != "no",
                       dnp or value(s, "dnp", "no") == "yes", trail + (key,))

    @staticmethod
    def _reference(sym, inst):
        """Обозначение для конкретного экземпляра листа."""
        tail = inst.split("/")[2:]
        loose = ""
        for block in children(sym, "instances"):
            for prj in children(block, "project"):
                for p in children(prj, "path"):
                    if len(p) > 1 and p[1] == inst:
                        return value(p, "reference")
                    if len(p) > 1 and p[1].split("/")[2:] == tail:     # проект копировали: другой uuid корня
                        loose = loose or value(p, "reference")
        return loose

    def _component(self, ref, units):
        fields = {}
        for f, _, _, _ in units:
            for k, v in f.items():
                if v and v != "~" and not fields.get(k):
                    fields[k] = v
        if ref.endswith("?"):
            self.warnings.append("%s: символы без номера (%d шт.), выполните аннотацию схемы." % (ref, len(units)))
        elif len({f.get("Value") for f, _, _, _ in units}) > 1:
            self.warnings.append("%s: у символов с этим обозначением разные номиналы." % ref)
        elif len({u for _, _, u, _ in units}) < len(units):
            self.warnings.append("%s: обозначение повторяется, посчитано один раз." % ref)
        fields = {k: self.expand(v, fields) for k, v in fields.items()}
        return Component(ref, fields.get("Value", ""), fields.get("Footprint", ""), fields, all(d for _, d, _, _ in units))
